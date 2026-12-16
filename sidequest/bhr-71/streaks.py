"""Subtract the two diffraction spikes of a bright star just north of the frame.

Each spike is a straight line in every NIRCam mosaic. The line is refit per band
from the data, its cross-profile is measured in a strip along the line with a
running median (field stars rejected) against the sky on both sides, and that
smooth model is subtracted. Models and masks are kept as cache/<band>streaks.npz.
Run after register.py, before grade.py. Idempotent: it reads the band's pristine
copy (cache/<band>.prestreak.npy) when one exists.
"""

from pathlib import Path
import shutil
import numpy as np
import cv2
from scipy.ndimage import median_filter, gaussian_filter1d
from astropy.wcs import WCS
from register import wcs, cache

# Approximate spike geometry in sky coordinates, measured on the F480M mosaic:
# two points per line (RA, Dec in degrees), refined per band below.
LINES = {}


def sky_lines():
    """Approximate lines from F480M pixel picks, converted to sky."""
    w = wcs("480")
    picks = {
        "vertical": [(4775, 300), (4775, 4800)],
        "diagonal": [(202, 3225), (2827, 4738)],
    }
    return {k: w.all_pix2world(np.array(v, float), 0) for k, v in picks.items()}


def strip_coords(p0, d, length, half, s0=0.0):
    n = np.array([-d[1], d[0]])
    s = np.arange(s0, s0 + length, 1.0)
    t = np.arange(-half, half + 1, 1.0)
    S, T = np.meshgrid(s, t)
    x = p0[0] + S * d[0] + T * n[0]
    y = p0[1] + S * d[1] + T * n[1]
    return x.astype("f"), y.astype("f"), s, t


def sample(data, x, y):
    return cv2.remap(
        data, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=np.nan
    )


def clip_line(p0, d, shape):
    """Return s-range where the line is inside the image."""
    h, w = shape
    lo, hi = -1e9, 1e9
    for i, size in ((0, w), (1, h)):
        if abs(d[i]) < 1e-9:
            if not (0 <= p0[i] < size):
                return None
            continue
        a, b = (0 - p0[i]) / d[i], (size - 1 - p0[i]) / d[i]
        lo, hi = max(lo, min(a, b)), min(hi, max(a, b))
    return lo, hi


def refine(data, p0, d, half, segment):
    """Fit the spike ridge offset t(s) = a + b s and return a corrected line."""
    lo, hi = clip_line(p0, d, data.shape)
    x, y, s, t = strip_coords(p0, d, hi - lo, half, lo)
    strip = sample(data, x, y)
    peaks, where = [], []
    for j in range(0, strip.shape[1] - segment, segment // 2):
        prof = np.nanmedian(strip[:, j : j + segment], axis=1)
        if not np.isfinite(prof).sum() > len(prof) * 0.8:
            continue
        prof = prof - np.nanmedian(prof[np.r_[: half // 3, -half // 3 :]])
        k = int(np.nanargmax(prof))
        if 2 <= k < len(prof) - 2 and prof[k] > 0:
            a, b, c = prof[k - 1 : k + 2]
            peaks.append(t[k] + 0.5 * (a - c) / (a - 2 * b + c))
            where.append(s[j + segment // 2])
    peaks, where = np.array(peaks), np.array(where)
    keep = np.abs(peaks - np.median(peaks)) < 3
    for _ in range(3):
        A = np.c_[np.ones(keep.sum()), where[keep]]
        coef = np.linalg.lstsq(A, peaks[keep], rcond=None)[0]
        resid = peaks - (coef[0] + coef[1] * where)
        keep = np.abs(resid) < max(0.8, 3 * 1.4826 * np.median(np.abs(resid[keep])))
    n = np.array([-d[1], d[0]])
    q0 = p0 + coef[0] * n
    q1 = p0 + d * 1000 + (coef[0] + coef[1] * 1000) * n
    nd = (q1 - q0) / np.linalg.norm(q1 - q0)
    print(f"  ridge points {keep.sum()}/{len(keep)}, rms {np.std(resid[keep]):.2f} px", flush=True)
    return q0, nd


def model(data, p0, d, half, edge, window):
    lo, hi = clip_line(p0, d, data.shape)
    x, y, s, t = strip_coords(p0, d, hi - lo, half, lo)
    strip = sample(data, x, y)
    side = np.abs(t) >= half - edge
    sky = np.nanmedian(strip[side], axis=0)
    sky = gaussian_filter1d(
        median_filter(np.nan_to_num(sky, nan=np.nanmedian(sky)), window), window / 4
    )
    resid = strip - sky
    # Running median along the spike rejects field stars; then smooth.
    filled = np.where(np.isfinite(resid), resid, 0)
    prof = median_filter(filled, size=(1, window), mode="nearest")
    prof = gaussian_filter1d(prof, window / 6, axis=1)
    taper = np.clip((half - np.abs(t)) / edge, 0, 1)[:, None]
    prof = np.where(side[:, None], 0, prof) * taper
    return prof, lo, s, t


def apply(b, data, lines, scale):
    out = {}
    for name, (p0, d) in lines.items():
        half, edge, window = int(42 * scale), int(10 * scale), int(61 * scale) | 1
        p0, d = refine(data, p0, d, half, int(160 * scale))
        prof, lo, s, t = model(data, p0, d, half, edge, window)
        # Back-project the model onto the band grid inside the strip.
        n = np.array([-d[1], d[0]])
        h, w = data.shape
        corners = np.array([p0 + d * lo + n * u for u in (-half, half)] +
                           [p0 + d * (lo + len(s)) + n * u for u in (-half, half)])
        x0, y0 = np.floor(corners.min(0)).astype(int).clip(0)
        x1, y1 = (np.ceil(corners.max(0)).astype(int) + 1).clip(max=(w, h))
        removed = np.zeros((y1 - y0, x1 - x0), "f")
        for ys in range(y0, y1, 1024):
            ye = min(y1, ys + 1024)
            Y, X = np.mgrid[ys:ye, x0:x1].astype("f")
            ss = (X - p0[0]) * d[0] + (Y - p0[1]) * d[1] - lo
            tt = (X - p0[0]) * n[0] + (Y - p0[1]) * n[1] + half
            removed[ys - y0 : ye - y0] = cv2.remap(
                prof.astype("f"), ss.astype("f"), tt.astype("f"), cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT, borderValue=0,
            )
        block = data[y0:y1, x0:x1]
        good = np.isfinite(block)
        block[good] -= removed[good]
        out[name] = dict(box=np.array([x0, y0, x1, y1]), removed=removed.astype("f2"),
                         line=np.r_[p0, d])
        print(f"  {b} {name}: peak {np.nanmax(prof):.3f}, box {x1-x0}x{y1-y0}", flush=True)
    return out


def run(b):
    src = cache / f"{b}.npy"
    pristine = cache / f"{b}.prestreak.npy"
    if not pristine.exists():
        shutil.copyfile(src, pristine)
    data = np.load(pristine).astype("f")
    w = wcs(b)
    scale = 1 if b in ("360", "480") else 2
    lines = {}
    for name, sky in sky_lines().items():
        xy = w.all_world2pix(sky, 0)
        d = (xy[1] - xy[0]) / np.linalg.norm(xy[1] - xy[0])
        lines[name] = (xy[0], d)
    print(b, flush=True)
    info = apply(b, data, lines, scale)
    np.save(src, data)
    np.savez_compressed(
        cache / f"{b}streaks.npz",
        **{f"{k}_{f}": v for k, i in info.items() for f, v in i.items()},
    )


if __name__ == "__main__":
    import sys

    for b in sys.argv[1:] or ["200", "212", "360", "480"]:
        run(b)
