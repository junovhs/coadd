"""Display clean-up of the four Webb bands on the F162M lattice (render.oriented).

1. Restack: pixels the i2d mosaics left empty are refilled from the individual
   exposures (exposures.py). A sample counts when SCI is finite and the pixel was
   usable before outlier detection (DO_NOT_USE clear, or set together with OUTLIER).
   Each exposure is offset to the mosaic by its median difference on valid sky.
   3+ samples: median. 2: the lower one. 1: kept only inside the range of the
   valid pixels within 5 px (rejects cosmic rays and hot pixels).
2. Interpolate: interior holes no exposure covers (saturated star cores, some
   flagged pixels) are filled by normalized Gaussian convolution (render.fill_holes).
   Survey edges stay empty.
3. Spikes: two long diffraction spikes from stars at and beyond the top edge are
   fitted per band and a running-median profile along each is subtracted (the
   method of sidequest/bhr-71/streaks.py, with a linear sky across the strip). The
   vertical spike is kept near its bright neighbour and the top edge, where it
   reads as that star's own spike.

Writes out/clean/clean{k}.npy (float32, MJy/sr, render orientation), the spike
models, restack logs and flags.png: bits 0-3 restacked, bits 4-7 interpolated,
for F162M, F164N, F444W, F470N.
"""

import json
import sys

import numpy as np
import cv2
from astropy.io import fits
from astropy.wcs import WCS
from scipy import ndimage as nd
from scipy.ndimage import median_filter, gaussian_filter1d

from common import out, grid
from fetch import files
from render import oriented, fill_holes

W = out / "clean"
FILT = {0: ("F150W2", "F162M"), 1: ("F150W2", "F164N"), 2: ("F444W", "CLEAR"), 3: ("F444W", "F470N")}

# ---------------------------------------------------------------- restack


def sky_of(k, r, c, ref):
    """Oriented (row, col) -> sky in band k's own frame (inverse of oriented())."""
    xy = np.c_[c.astype(float), 4731 - r.astype(float)]
    if k == 0:
        return ref.all_pix2world(xy, 0)
    u = grid.all_world2pix(ref.all_pix2world(xy, 0), 0)
    A = np.array(json.load(open(out / f"fit{k}.json"))["affine"])
    return grid.all_pix2world((u - A[:, 2]) @ np.linalg.inv(A[:, :2]).T, 0)


def restack(k, a, extra=None):
    """extra: finite pixels to re-median from the exposures (3+ samples), kept
    only where the median is lower: removes a single exposure's blob halo."""
    ref = WCS(fits.getheader(out / "cache" / files[0], 1))
    v = np.isfinite(a)
    hole = nd.binary_fill_holes(nd.binary_closing(v, iterations=3)) & ~v
    if extra is not None:
        hole = hole | (extra & v)
    r, c = np.nonzero(hole)
    world = sky_of(k, r, c, ref)
    rng = np.random.default_rng(k)
    vr, vc = np.nonzero(v[::7, ::7])
    pick = rng.choice(len(vr), 40000, replace=False)
    vr, vc = vr[pick] * 7, vc[pick] * 7
    vworld, vval = sky_of(k, vr, vc, ref), a[vr, vc]
    samples = [[] for _ in r]
    log = []
    for f in sorted((out / "cache" / "exposures").glob("*.npz")):
        z = np.load(f)
        if (str(z["filt"]), str(z["pupil"])) != FILT[k]:
            continue
        w = WCS(fits.Header.fromstring(str(z["header"])))
        sci, dq = z["sci"], z["dq"]
        ok = np.isfinite(sci) & (((dq & 1) == 0) | ((dq & 16) != 0))

        def look(wd):
            # linear WCS preselects points near this detector; SIP diverges far off it
            lin = w.wcs_world2pix(wd, 0)
            near = np.all((lin > -100) & (lin < 2148), axis=1)
            p = np.full(lin.shape, -1.0)
            if near.any():
                p[near] = w.all_world2pix(wd[near], 0, quiet=True)
            ix, iy = np.rint(p[:, 0]).astype(int), np.rint(p[:, 1]).astype(int)
            ins = (ix >= 0) & (ix < 2048) & (iy >= 0) & (iy < 2048)
            val = np.full(len(wd), np.nan, "f")
            good = np.zeros(len(wd), bool)
            val[ins], good[ins] = sci[iy[ins], ix[ins]], ok[iy[ins], ix[ins]]
            return np.where(good, val, np.nan)

        d = look(vworld) - vval
        m = np.isfinite(d)
        if m.sum() < 500:
            continue
        offset = float(np.median(d[m]))
        hv = look(world) - offset
        idx = np.nonzero(np.isfinite(hv))[0]
        for i in idx:
            samples[i].append(hv[i])
        log.append((f.stem, offset, int(m.sum()), int(len(idx))))
    n = np.array([len(s) for s in samples])
    val = np.full(len(r), np.nan, "f")
    for i, s in enumerate(samples):
        if len(s) >= 3:
            val[i] = np.median(s)
        elif len(s) == 2:
            val[i] = min(s)
    hi = nd.maximum_filter(np.where(v, a, -np.inf), 11)[r, c]
    lo = -nd.maximum_filter(np.where(v, -a, -np.inf), 11)[r, c]
    isextra = v[r, c]
    val[isextra & ((n < 3) | ~(val < a[r, c] - 0.3 - 0.1 * np.abs(a[r, c])))] = np.nan  # clearly lower only
    one = np.array([s[0] if len(s) == 1 else np.nan for s in samples], "f")
    single = ~isextra & (n == 1) & np.isfinite(hi) & np.isfinite(lo) & (one <= hi * 1.1 + 0.2) & (one >= lo - 0.2)
    val[single] = one[single]
    got = np.isfinite(val)
    a = a.copy()
    a[r[got], c[got]] = val[got]
    stats = dict(
        band=k, exposures=len(log), hole_px=int((~isextra).sum()), restacked_px=int((got & ~isextra).sum()),
        halo_px=int(isextra.sum()), halo_lowered_px=int((got & isextra).sum()),
        single_sample_accepted=int(single.sum()), samples_hist=np.bincount(np.minimum(n, 6)).tolist(),
        exposure_log=log,
    )
    json.dump(stats, open(W / f"restack{k}.json", "w"), indent=1)
    print({x: stats[x] for x in list(stats)[:6]}, flush=True)
    return a


# ---------------------------------------------------------------- spikes

LINES = {"vertical": ((10316, 300), (10347, 4400)), "diagonal": ((9000, 294), (5000, 2660))}
TOP0, TOP1 = 1700, 2100  # vertical: subtraction fades in below this row
STAR_Y, STAR_R0, STAR_R1 = 1302, 350, 750  # and stays off beside this star


def strip_coords(p0, d, length, half, s0=0.0):
    n = np.array([-d[1], d[0]])
    s, t = np.arange(s0, s0 + length, 1.0), np.arange(-half, half + 1, 1.0)
    S, T = np.meshgrid(s, t)
    return (p0[0] + S * d[0] + T * n[0]).astype("f"), (p0[1] + S * d[1] + T * n[1]).astype("f"), s, t


def sample(data, x, y):
    return cv2.remap(data, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=np.nan)


def clip_line(p0, d, shape):
    h, w = shape
    lo, hi = -1e9, 1e9
    for i, size in ((0, w), (1, h)):
        if abs(d[i]) < 1e-9:
            continue
        a, b = (0 - p0[i]) / d[i], (size - 1 - p0[i]) / d[i]
        lo, hi = max(lo, min(a, b)), min(hi, max(a, b))
    return lo, hi


def refine(data, p0, d, half, segment):
    """Fit the ridge offset t(s) = a + b s; return the corrected line."""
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
        coef = np.linalg.lstsq(np.c_[np.ones(keep.sum()), where[keep]], peaks[keep], rcond=None)[0]
        resid = peaks - (coef[0] + coef[1] * where)
        keep = np.abs(resid) < max(0.8, 3 * 1.4826 * np.median(np.abs(resid[keep])))
    n = np.array([-d[1], d[0]])
    q0 = p0 + coef[0] * n
    q1 = p0 + d * 1000 + (coef[0] + coef[1] * 1000) * n
    return q0, (q1 - q0) / np.linalg.norm(q1 - q0), int(keep.sum()), float(np.std(resid[keep]))


def model(data, p0, d, half, edge, window):
    lo, hi = clip_line(p0, d, data.shape)
    x, y, s, t = strip_coords(p0, d, hi - lo, half, lo)
    strip = sample(data, x, y)
    side = np.abs(t) >= half - edge

    def smooth(v):
        return gaussian_filter1d(median_filter(np.nan_to_num(v, nan=np.nanmedian(v)), window), window / 4)

    # sky: a linear ramp between the two sides, so nebula gradients and star halos
    # across the strip are not read as spike
    L = smooth(np.nanmedian(strip[t <= -(half - edge)], axis=0))
    R = smooth(np.nanmedian(strip[t >= half - edge], axis=0))
    sky = L[None, :] + (R - L)[None, :] * ((t - t[0]) / (t[-1] - t[0]))[:, None]
    resid = np.nan_to_num(strip - sky)
    prof = median_filter(resid, size=(1, window), mode="nearest")  # rejects field stars
    prof = gaussian_filter1d(prof, window / 6, axis=1)
    prof = np.where(side[:, None], 0, prof) * np.clip((half - np.abs(t)) / edge, 0, 1)[:, None]
    if abs(d[1]) > 0.99:
        yy = p0[1] + (lo + s) * d[1]
        wy = np.clip((yy - TOP0) / (TOP1 - TOP0), 0, 1)
        wy *= np.clip((np.abs(yy - STAR_Y) - STAR_R0) / (STAR_R1 - STAR_R0), 0, 1)
        prof = prof * wy[None, :]
    return prof, lo, s, t


def spikes(k, data):
    """Return the summed spike model for band k (same shape as data)."""
    removed = np.zeros(data.shape, "f")
    lines = {}
    half, edge, window = 84, 20, 123
    for name, (pa, pb) in LINES.items():
        pa, pb = np.array(pa, float), np.array(pb, float)
        p0, d = pa, (pb - pa) / np.linalg.norm(pb - pa)
        p0, d, npts, rms = refine(data, p0, d, half, 320)
        prof, lo, s, t = model(data, p0, d, half, edge, window)
        n = np.array([-d[1], d[0]])
        h, w = data.shape
        corners = np.array([p0 + d * lo + n * u for u in (-half, half)] + [p0 + d * (lo + len(s)) + n * u for u in (-half, half)])
        x0, y0 = np.floor(corners.min(0)).astype(int).clip(0)
        x1, y1 = (np.ceil(corners.max(0)).astype(int) + 1).clip(max=(w, h))
        for ys in range(y0, y1, 1024):
            ye = min(y1, ys + 1024)
            Y, X = np.mgrid[ys:ye, x0:x1].astype("f")
            ss = (X - p0[0]) * d[0] + (Y - p0[1]) * d[1] - lo
            tt = (X - p0[0]) * n[0] + (Y - p0[1]) * n[1] + half
            removed[ys:ye, x0:x1] += cv2.remap(prof.astype("f"), ss.astype("f"), tt.astype("f"), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        lines[name] = dict(p0=p0.tolist(), d=d.tolist(), ridge_points=npts, rms_px=rms, peak=float(prof.max()))
        print(k, name, lines[name], flush=True)
    return removed, lines


# ---------------------------------------------------------------- sibling fixes

# Artifacts present in one filter only, replaced by the sibling filter taken at
# nearly the same wavelength (F162M/F164N 1.62/1.64 um, F444W/F470N 4.4/4.7 um),
# level-matched by a robust linear fit in a surrounding ring, with a soft edge.
# (band, donor, (x, y) on the F162M lattice, radius px, reason)
PATCHES = [
    (2, 3, (10215, 3385), 260, "F444W-only ring ~16 arcsec across, absent from F470N"),
]


RATIO = {(0, 1): 1 / 1.04, (1, 0): 1.04, (2, 3): 1 / 0.88, (3, 2): 0.88}  # band ~ ratio * donor


def level_match(b, donor, ring, ratio):
    """Fixed filter ratio (render/lines weights); offset = ring median."""
    r = b[ring] - ratio * donor[ring]
    return ratio, float(np.nanmedian(r))


def patch(bands, k, j, center, radius):
    taper = min(40, radius // 2)
    x0, y0 = center
    h, w = bands[k].shape
    R = radius + taper + 120
    ys, xs = slice(max(y0 - R, 0), min(y0 + R, h)), slice(max(x0 - R, 0), min(x0 + R, w))
    Y, X = np.mgrid[ys, xs]
    d = np.hypot(X - x0, Y - y0)
    b, donor = bands[k][ys, xs], bands[j][ys, xs]
    ring = (d > radius + taper) & (d < radius + taper + 100)
    a, c = level_match(b, donor, ring, RATIO[(k, j)])
    wgt = np.clip((radius + taper - d) / taper, 0, 1)
    bands[k][ys, xs] = (1 - wgt) * b + wgt * (a * donor + c)
    return dict(band=k, donor=j, center=[x0, y0], radius=radius, scale=float(a), offset=float(c), px=int((wgt > 0).sum()))


GHOST_DY = 83  # F164N ghost sits this many rows below its F162M partner


def sw_blobs(bands):
    """Bright-star ghosts in only one of F162M/F164N. They repeat in every exposure
    of a filter (so the restack cannot remove them) but sit at different sky
    positions in the two filters: each F164N ghost lies ~83 rows below an F162M
    ghost. A real source cannot be in F162M only (it is continuum), so every
    F162M-only excess is treated as artifact; an F164N-only excess is treated as
    artifact when it has an F162M partner at that offset (45 px) or peaks above 300, ; a hot spot of <= 8 px above half peak has just those pixels replaced. Unpaired F164N
    excesses could be real [Fe II] and are kept and logged.
    Detection on 3 px smoothed differences: region > 2.5 MJy/sr containing a
    peak > 8 with the sibling faint (< 10), area 20-40000 px, dilated 6 px.
    Masked pixels take the sibling (fixed ratio, ring-median offset) with a soft
    12 px edge; interpolated where both filters are masked."""
    from scipy.ndimage import gaussian_filter

    comps = {}
    for k, j in ((0, 1), (1, 0)):
        r = RATIO[(k, j)]
        donor = np.nan_to_num(r * bands[j])
        ds = gaussian_filter(np.nan_to_num(bands[k]) - donor, 3)
        dn = gaussian_filter(donor, 3)
        lab, n = nd.label((ds > 2.5) & (dn < 10))
        idx = np.arange(1, n + 1)
        area = nd.sum(np.ones_like(ds), lab, idx)
        peak = nd.maximum(ds, lab, idx)
        cen = np.array(nd.center_of_mass(ds > 2.5, lab, idx)) if n else np.zeros((0, 2))
        keep = (peak > 8) & (area >= 20) & (area <= 40000)
        comps[k] = (lab, idx[keep], cen[keep], peak[keep], area[keep])
    lab1, id1, c1, p1, a1 = comps[1]
    lab0, id0, c0, p0, a0 = comps[0]
    paired = np.array([len(c0) > 0 and np.min(np.hypot(c0[:, 0] - (y - GHOST_DY), c0[:, 1] - x)) < 45 for y, x in c1], bool)
    paired |= p1 > 300  # far brighter than any [Fe II] knot here (max ~110)
    # hot spots: unsmoothed excess with <= 8 px above half its peak (a knot is extended)
    # only those pixels are replaced, so a hot pixel inside a real knot leaves the knot
    raw = np.nan_to_num(bands[1]) - np.nan_to_num(RATIO[(1, 0)] * bands[0])
    hot = np.zeros(raw.shape, bool)
    nhot = 0
    for i, (y, x) in enumerate(c1):
        if not paired[i]:
            y0, x0 = max(int(y) - 12, 0), max(int(x) - 12, 0)
            box = raw[y0:int(y) + 13, x0:int(x) + 13]
            top = box > 0.5 * box.max()
            if top.sum() <= 8:
                hot[y0:y0 + box.shape[0], x0:x0 + box.shape[1]] |= nd.binary_dilation(top, iterations=4)
                nhot += 1
    kept = [dict(x=float(x), y=float(y), peak=float(p), area=float(a)) for (y, x), p, a, q in zip(c1, p1, a1, paired) if not q]
    masks = {
        0: nd.binary_dilation(np.isin(lab0, id0), iterations=6),
        1: nd.binary_dilation(np.isin(lab1, id1[paired]), iterations=6) | hot,
    }
    log = []
    for k, j in ((0, 1), (1, 0)):
        r = RATIO[(k, j)]
        mk, mj = masks[k], masks[j]
        ring = nd.binary_dilation(mk, iterations=20) & ~mk & ~mj
        off = float(np.nanmedian(bands[k][ring] - r * bands[j][ring])) if ring.any() else 0.0
        sub, both = mk & ~mj, mk & mj
        w = np.clip(nd.distance_transform_edt(mk) / 12.0, 0, 1)
        if k == 1:
            w[hot] = 1.0  # hot spots are too small for a soft edge
        new = r * bands[j] + off
        bands[k] = bands[k].copy()
        bands[k][sub] = ((1 - w) * bands[k] + w * new)[sub]
        bands[k][both] = np.nan
        log.append(dict(band=k, donor=j, ghosts=int(len(id0) if k == 0 else paired.sum()),
                        substituted_px=int(sub.sum()), interpolated_px=int(both.sum()), offset=off))
    for k in (0, 1):
        if np.isnan(bands[k]).any():
            bands[k] = fill_holes(bands[k])[0]
    log.append(dict(note="unpaired F164N excesses kept (possible [Fe II]); hot spots inside them replaced", hot_spots=nhot, count=len(kept), sources=kept))
    return log


def fix_siblings():
    bands = [np.load(W / f"clean{k}.npy") for k in range(4)]
    log = [patch(bands, *p[:4]) | {"reason": p[4]} for p in PATCHES] + sw_blobs(bands)
    flags = cv2.imread(str(W / "flags.png"), cv2.IMREAD_UNCHANGED)
    for k in range(4):
        before = np.load(W / f"clean{k}.npy")
        changed = ~np.isclose(before, bands[k], equal_nan=True)
        np.save(W / f"clean{k}.npy", bands[k])
        np.save(W / f"sibling{k}.npy", changed)
    meta = json.load(open(W / "clean.json"))
    meta["sibling_fixes"] = log
    json.dump(meta, open(W / "clean.json", "w"), indent=1)
    print(json.dumps(log, indent=1), flush=True)


if __name__ == "__main__" and sys.argv[1:] == ["siblings"]:
    fix_siblings()
    sys.exit()

if __name__ == "__main__":
    W.mkdir(exist_ok=True)
    flags = None
    meta = {}
    sw = {k: oriented(k) for k in (0, 1)}
    for k in map(int, sys.argv[1:] or range(4)):
        raw = sw[k] if k in sw else oriented(k)
        removed, lines = spikes(k, raw.copy())
        np.save(W / f"spike{k}.npy", removed.astype("f2"))
        extra = None
        if k in sw:
            # holes in one SW filter where the other is finite and faint: single-
            # exposure blobs; their unflagged halos are re-medianed within 30 px
            j = 1 - k
            v = np.isfinite(raw)
            hole = nd.binary_fill_holes(nd.binary_closing(v, iterations=3)) & ~v
            blob = hole & np.isfinite(sw[j]) & (np.nan_to_num(sw[j], nan=1e9) < 20)
            extra = nd.binary_dilation(blob, iterations=30)
        rs = restack(k, raw, extra)
        restacked = np.isfinite(rs) & (np.isnan(raw) | (rs != raw))
        filled, interp = fill_holes(rs)
        np.save(W / f"clean{k}.npy", (filled - removed).astype("f4"))
        if flags is None:
            flags = np.zeros(raw.shape, "u1")
        flags |= (restacked.astype("u1") << k) | (interp.astype("u1") << (k + 4))
        meta[k] = dict(restacked=int(restacked.sum()), interpolated=int(interp.sum()), spikes=lines)
        print(k, meta[k]["restacked"], meta[k]["interpolated"], flush=True)
    cv2.imwrite(str(W / "flags.png"), flags)
    json.dump(meta, open(W / "clean.json", "w"), indent=1)
    if len(meta) == 4:
        fix_siblings()
