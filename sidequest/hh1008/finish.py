"""Finishing pass on the HH 1008 Dusk frame, after spike_full.py (all on the cropped
7680 x 4160 frame, all four bands, applied to the Siesta FITS and Dusk planes).

1. Sky matching (skymatch.py): exposure background offsets re-matched; the mosaic's
   detector-seam pedestals levelled. Replaces spike_full's ad hoc rectangle step,
   which over-corrected (0.73-0.93 vs the 0.39 the exposures give).
2. Bright star, short-wave core: F162M and F164N saturated in the same ~6 x 6 px core;
   clean.py refilled it from single exposures and interpolation, leaving F164N 3-5x too
   bright (cyan core). Refill both with F470N's core (unsaturated), scaled so the star's
   total colour equals its colour measured in the unsaturated wings, corrected by the
   total-to-wing ratio of ordinary stars in the frame (saturated-star photometry).
3. Bright star, strip left of it: the removed vertical spike crossed the star's halo
   78 px left of its centre; the earlier fill left streaky columns there. Inside
   +-42 px of the spike line and +-430 rows of the star, the star's light is rebuilt
   from its point-symmetric side (the PSF is symmetric under a half turn), with field
   stars on that side removed first so none is copied, and the local sky kept per row.
   Before that, the star's long-wave PSF wing, which spike_full's dust removal took
   with the dust, is put back from ordinary stars' profile (lw_wing).
4. Corner glow: the stars cut off above the frame light the top-right corner (smooth,
   all four bands, up to ~2x the sky). Removed as background: a mesh background
   (96 px, stars and the bright star masked, as photutils Background2D) minus the
   normal sky level beside it, only where positive, faded in over x 5500-6100 and out
   over rows 1300-1700 (the nebula and the Head are untouched).

Commands: model (Siesta venv: writes out/clean/finish{k}.npy, the amount subtracted),
apply, revert.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as nd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import skymatch as SM  # noqa: E402

W = HERE / "out" / "clean"
PROJECT = SM.PROJECT
FITS = SM.FITS
NAMES = SM.NAMES
TAG = "finish.py"
STAR = (7392, 957)  # Dusk frame (x, y)
STRIP_HALF, STRIP_ROWS, STRIP_FEATHER = 42, 430, 8
GLOW_X, GLOW_Y, MESH = (5500, 6100), (1300, 1700), 96
REPORT = {}


def line_x(y):
    """The removed vertical spike's centre line (clean.py LINES) on the Dusk frame."""
    yl = y + 360
    return 10316 + 31 * (yl - 300) / 4100 - 3010


def lw_wing(D):
    """spike_full's dust removal took all smooth long-wave light around the bright star
    (4-280 px), the star's own PSF wing included, so its halo was short-wave only (blue).
    Put the wing back: the radial profile of ordinary stars in this frame (ring medians,
    normalised to the core, a power law beyond 50 px) scaled to the star's unsaturated
    F470N / refilled F444W core, inside the same window the removal used."""
    x, y = STAR
    s3 = np.nan_to_num(D[3][1500:4000, 500:6500])
    pk = np.argwhere((s3 == nd.maximum_filter(s3, 61)) & (s3 > 60))
    rb = np.arange(0, 61)
    for k in (2, 3):
        P = []
        for py, px in pk[:300]:
            py, px = py + 1500, px + 500
            s = D[k][py - 80 : py + 81, px - 80 : px + 81].astype("f8")
            if s.shape != (161, 161):
                continue
            Y, X = np.mgrid[-80:81, -80:81]
            rr = np.hypot(X, Y)
            sky = np.nanmedian(s[(rr > 70) & (rr < 80)])
            core = np.nanmedian(s[rr < 2]) - sky
            if core <= 0:
                continue
            P.append([np.nanmedian(s[(rr >= a) & (rr < a + 1)]) - sky for a in rb])
            P[-1] = np.array(P[-1]) / core
        prof = np.median(P, axis=0)
        sel = (rb >= 25) & (rb <= 50) & (prof > 0)
        slope, icpt = np.polyfit(np.log(rb[sel]), np.log(prof[sel]), 1)
        slope = min(slope, -2.5)
        R = 280
        win = (slice(y - R, y + R + 1), slice(x - R, min(x + R + 1, D[k].shape[1])))
        Y, X = np.mgrid[-R : R + 1, -R : win[1].stop - x]
        rr = np.hypot(X, Y)
        f = np.where(rr <= 50, np.interp(rr, rb, prof), np.exp(icpt) * np.maximum(rr, 1) ** slope)
        A = float(np.nanmedian(D[k][y - 1 : y + 2, x - 1 : x + 2]))
        w = np.clip((rr - 4) / 6, 0, 1) * np.clip((280 - rr) / 60, 0, 1)
        add = (A * np.clip(f, 0, None) * w).astype("f4")
        D[k][win] += add
        REPORT[f"wing_{NAMES[k]}"] = dict(stars=len(P), core=round(A, 1), slope_beyond_50=round(float(slope), 2),
                                          added_at_r10=round(float(A * np.interp(10, rb, prof)), 3),
                                          added_at_r100=round(float(A * np.exp(icpt) * 100 ** slope), 4))


def _phot(D, k, x, y, r_in, r_out, r_sky=(45, 60)):
    s = D[k][y - 60 : y + 61, x - 60 : x + 61].astype("f8")
    Y, X = np.mgrid[-60:61, -60:61]
    rr = np.hypot(X, Y)
    sky = np.nanmedian(s[(rr > r_sky[0]) & (rr < r_sky[1])])
    return np.nansum((s - sky)[(rr >= r_in) & (rr < r_out)])


def sw_core(D, flags):
    """Saturated-star photometry from the wings: the star's SW/F470N colour in its
    unsaturated wing (20-40 px), times the total-to-wing colour ratio of ordinary stars
    in this frame (PSF shapes differ by filter), gives its total colour; the flagged
    core is filled with F470N's core shape scaled to reach that total."""
    x, y = STAR
    r = 40
    win = (slice(y - r, y + r + 1), slice(x - r, x + r + 1))
    Y, X = np.mgrid[-r : r + 1, -r : r + 1]
    rr = np.hypot(X, Y)
    # ordinary, unsaturated stars away from the nebula
    s0 = np.nan_to_num(D[0][1500:4000, 500:6500])
    pk = np.argwhere((s0 == nd.maximum_filter(s0, 41)) & (s0 > 200) & (s0 < 3000))
    sky3 = D[3][y - 60 : y + 61, x - 60 : x + 61]
    b = D[3][win].astype("f8")
    bsky = float(np.nanmedian(sky3[(np.hypot(*np.mgrid[-60:61, -60:61]) > 45)]))
    for k in (0, 1):
        ratios = []
        for py, px in pk[:400]:
            py, px = py + 1500, px + 500
            t3, w3 = _phot(D, 3, px, py, 0, 30), _phot(D, 3, px, py, 20, 40)
            tk, wk = _phot(D, k, px, py, 0, 30), _phot(D, k, px, py, 20, 40)
            if min(t3, w3, tk, wk) > 0:
                ratios.append((tk / t3) / (wk / w3))
        typ = float(np.median(ratios))
        wing = _phot(D, k, x, y, 20, 40) / _phot(D, 3, x, y, 20, 40)
        target = typ * wing * _phot(D, 3, x, y, 0, 30)
        a = D[k][win].astype("f8")
        fl = flags[win]
        filled = ((fl >> k) & 1) | ((fl >> (k + 4)) & 1)
        hole = cv2.dilate((filled & (rr < 20)).astype("u1"), np.ones((3, 3), np.uint8)).astype(bool)
        asky = float(np.nanmedian(D[k][y - 60 : y + 61, x - 60 : x + 61][(np.hypot(*np.mgrid[-60:61, -60:61]) > 45)]))
        outside = np.nansum((a - asky)[(rr < 30) & ~hole])
        shape = np.clip(b - bsky, 0, None)  # the dust removal left a few slightly negative LW pixels
        inside3 = np.nansum(shape[hole])
        sc = (target - outside) / inside3
        edge = cv2.GaussianBlur(hole.astype("f4"), (0, 0), 1.0)
        D[k][win] = (a * (1 - edge) + (asky + sc * shape) * edge).astype("f4")
        REPORT[f"core_{NAMES[k]}"] = dict(scale=round(float(sc), 4), px=int(hole.sum()), stars=len(ratios),
                                          total_to_wing=round(typ, 3), wing_colour=round(float(wing), 3),
                                          total_colour=round(float(typ * wing), 3))


def field_stars(D, box, keep_r=70):
    """Mask of field stars in box (y0, y1, x0, x1), found in F162M+F164N, away from the
    bright star's core and spikes (its own pattern must stay)."""
    y0, y1, x0, x1 = box
    s = D[0][y0:y1, x0:x1] + D[1][y0:y1, x0:x1]
    med = nd.median_filter(s, 15)
    res = s - med
    mad = np.median(np.abs(res)) * 1.4826
    pk = (res == nd.maximum_filter(res, 9)) & (res > 6 * mad)
    Y, X = np.mgrid[y0:y1, x0:x1]
    dx, dy = X - STAR[0], Y - STAR[1]
    rr = np.hypot(dx, dy)
    ang = np.degrees(np.arctan2(dy, dx)) % 180
    on_spike = np.zeros(s.shape, bool)
    for a in (0, 28, 90, 152):  # horizontal strut, vertical, and the four diagonal spikes (measured)
        d = np.abs(((ang - a + 90) % 180) - 90)
        on_spike |= d * np.pi / 180 * rr < 12 + 0.02 * rr
    pk &= (rr > keep_r) & ~on_spike
    mask = np.zeros(s.shape, "u1")
    for py, px in np.argwhere(pk):
        rad = int(np.clip(6 + 6 * np.log1p(res[py, px] / mad), 10, 60))
        cv2.circle(mask, (int(px), int(py)), rad, 1, -1)
    # the bright star's spike lines themselves are never masked (a wide circle beside one would cut it)
    core_line = np.zeros(s.shape, bool)
    for a in (0, 28, 90, 152):
        d = np.abs(((ang - a + 90) % 180) - 90)
        core_line |= d * np.pi / 180 * rr < 5 + 0.01 * rr
    return mask.astype(bool) & ~core_line, int(pk.sum())


def strip(D):
    cx, cy = STAR
    y0, y1 = cy - STRIP_ROWS - 40, cy + STRIP_ROWS + 41
    xs0, xs1 = int(line_x(cy)) - STRIP_HALF - 40, int(line_x(cy)) + STRIP_HALF + 41
    # mirror box: (2cx - x, 2cy - y)
    my0, my1 = 2 * cy - y1 + 1, 2 * cy - y0 + 1
    mx0, mx1 = 2 * cx - xs1 + 1, 2 * cx - xs0 + 1
    stars, n = field_stars(D, (my0, my1, mx0, mx1))
    REPORT["strip_mirror_field_stars_removed"] = n
    Y, X = np.mgrid[y0:y1, xs0:xs1]
    dist = np.abs(X - line_x(Y))
    wx = np.clip((STRIP_HALF + STRIP_FEATHER - dist) / STRIP_FEATHER, 0, 1)
    wy = np.clip((STRIP_ROWS + 40 - np.abs(Y - cy)) / 40, 0, 1)
    w = wx * wy
    for k in range(4):
        m = D[k][my0:my1, mx0:mx1].astype("f4")
        # masked field stars: the bright star's own ring median at that radius
        big = D[k][cy - 640 : cy + 641, cx - 640 : min(cx + 641, D[k].shape[1])]
        Yb, Xb = np.mgrid[-640:641, -640 : big.shape[1] - 640]
        rb = np.rint(np.hypot(Xb, Yb)).astype(int).ravel()
        vb = big.ravel()
        ok = np.isfinite(vb)
        order = np.lexsort((vb[ok], rb[ok]))
        rs, vs = rb[ok][order], vb[ok][order]
        starts = np.searchsorted(rs, np.arange(641))
        ends = np.searchsorted(rs, np.arange(641), side="right")
        ring_med = np.array([vs[(a + b) // 2] if b > a else np.nan for a, b in zip(starts, ends)])
        ring_med = nd.median_filter(np.nan_to_num(ring_med, nan=np.nanmedian(ring_med)), 5)
        Ym, Xm = np.mgrid[my0:my1, mx0:mx1]
        rm = np.minimum(np.rint(np.hypot(Xm - cx, Ym - cy)).astype(int), 640)
        m = np.where(stars, ring_med[rm], m)
        mir = m[::-1, ::-1]  # now aligned with (y0:y1, xs0:xs1)
        cur = D[k][y0:y1, xs0:xs1].astype("f4")
        # per-row offset from the columns just outside the strip, both sides
        side = (dist > STRIP_HALF + STRIP_FEATHER + 4) & (dist < STRIP_HALF + STRIP_FEATHER + 30)
        diff = np.where(side, cur - mir, np.nan)
        off = np.nanmedian(diff, axis=1)
        off = nd.gaussian_filter1d(nd.median_filter(np.nan_to_num(off, nan=np.nanmedian(off)), 41, mode="nearest"), 10)
        new = mir + off[:, None]
        D[k][y0:y1, xs0:xs1] = (cur * (1 - w) + new * w).astype("f4")
    REPORT["strip"] = dict(x=[xs0, xs1], rows=[y0, y1])


def strip_weight(X, Y):
    dist = np.abs(X - line_x(Y))
    wx = np.clip((STRIP_HALF + STRIP_FEATHER - dist) / STRIP_FEATHER, 0, 1)
    wy = np.clip((STRIP_ROWS + 40 - np.abs(Y - STAR[1])) / 40, 0, 1)
    return wx * wy


def spikes_back(D):
    """The earlier spike pass (its +-220 px wing zone) also took part of the bright star's
    own left spikes beyond the rebuilt strip. Put back the missing light along each left
    spike: (opposite spike - this spike) across the spike, each side's local sky removed,
    median per 12 px along the spike and smoothed, so the correction is the spike's own
    shape and no field star is carried over. Applied outside the strip only."""
    cx, cy = STAR
    rb = np.arange(40, 330, 12)
    t = np.arange(-22, 23)
    for name, ang in (("upper-left", 208), ("lower-left", 152), ("left-strut", 180)):
        u = np.array([np.cos(np.radians(ang)), np.sin(np.radians(ang))])
        v = np.array([-u[1], u[0]])
        rr = np.arange(40, 330)
        R, T = np.meshgrid(rr, t, indexing="ij")
        px = cx + R * u[0] + T * v[0]
        py = cy + R * u[1] + T * v[1]
        ix, iy = np.rint(px).astype(int), np.rint(py).astype(int)
        mx, my = 2 * cx - ix, 2 * cy - iy
        okm = (mx >= 0) & (mx < D[0].shape[1]) & (my >= 0) & (iy >= 0)
        w = 1 - strip_weight(ix, iy)
        for k in range(4):
            here = np.where(okm, D[k][iy, ix], np.nan)
            there = np.where(okm, D[k][np.clip(my, 0, None), np.clip(mx, 0, D[0].shape[1] - 1)], np.nan)
            side = np.abs(T) >= 14
            dh = here - np.nanmedian(np.where(side, here, np.nan), axis=1, keepdims=True)
            dt = there - np.nanmedian(np.where(side, there, np.nan), axis=1, keepdims=True)
            diff = dt - dh
            prof = np.full((len(rb), len(t)), np.nan)
            for i, r0 in enumerate(rb):
                sel = (rr >= r0) & (rr < r0 + 12)
                prof[i] = np.nanmedian(diff[sel], axis=0)
            prof = nd.gaussian_filter1d(np.nan_to_num(prof), 1.0, axis=0)
            prof = np.where(np.abs(t)[None, :] < 12, prof, 0) * np.clip((14 - np.abs(t)) / 4, 0, 1)[None, :]
            corr = np.array([np.interp(rr, rb + 6, prof[:, j]) for j in range(len(t))]).T
            corr *= w * np.clip((rr[:, None] - 40) / 20, 0, 1) * np.clip((330 - rr[:, None]) / 40, 0, 1)
            D[k][iy, ix] += np.where(np.isfinite(corr), corr, 0).astype("f4")
        REPORT[f"spike_back_{name}"] = "restored outside the strip, 40-330 px"


def glow(D):
    y1, x0 = 2400, 4800
    for k in range(4):
        A = D[k][:y1, x0:].astype("f4")
        h, w = A.shape
        Y, X = np.mgrid[0:h, x0 : x0 + w]
        bad = ~np.isfinite(A) | (np.hypot(X - STAR[0], Y - STAR[1]) < 450)
        med = nd.median_filter(np.nan_to_num(A), 25)
        mad = nd.median_filter(np.abs(np.nan_to_num(A) - med), 25) * 1.4826 + 1e-3
        bad |= nd.binary_dilation(A - med > 3 * mad, iterations=4)
        nm, nn = h // MESH, w // MESH
        blk = np.where(bad, np.nan, A)[: nm * MESH, : nn * MESH].reshape(nm, MESH, nn, MESH).transpose(0, 2, 1, 3).reshape(nm, nn, -1)
        frac = np.mean(np.isfinite(blk), axis=2)
        mesh = np.nanmedian(blk, axis=2)
        mesh[frac < 0.3] = np.nan
        idx = nd.distance_transform_edt(np.isnan(mesh), return_distances=False, return_indices=True)
        mesh = mesh[idx[0], idx[1]]
        mesh = nd.gaussian_filter(nd.median_filter(mesh, 5, mode="nearest"), 1.5, mode="nearest")
        bg = cv2.resize(mesh.astype("f4"), (nn * MESH, nm * MESH), interpolation=cv2.INTER_CUBIC)
        bg = np.pad(bg, ((0, h - nm * MESH), (0, w - nn * MESH)), mode="edge")
        ref = (Y >= 700) & (Y < 1500) & (X >= 5600) & (X < 6700)
        L = float(np.median(bg[ref]))
        wx = np.clip((X - GLOW_X[0]) / (GLOW_X[1] - GLOW_X[0]), 0, 1)
        wy = np.clip((GLOW_Y[1] - Y) / (GLOW_Y[1] - GLOW_Y[0]), 0, 1)
        g = np.clip(bg - L, 0, None) * (wx * wx * (3 - 2 * wx)) * (wy * wy * (3 - 2 * wy))
        D[k][:y1, x0:] = (A - g).astype("f4")
        REPORT[f"glow_{NAMES[k]}"] = dict(sky_level=round(L, 3), max_removed=round(float(g.max()), 3))


CACHE = W / "finish_cache"


def stage_a():
    """Steps 1-2 (sky matching, long-wave wing, short-wave core): cached, they are settled."""
    if not (CACHE / "a3.npy").exists():
        CACHE.mkdir(exist_ok=True)
        D = [np.load(PROJECT / f"band{k}.npy").astype("f4") - SM.correction(k)[SM.CROP_TOP :] for k in range(4)]
        flags = cv2.imread(str(W / "flags.png"), cv2.IMREAD_UNCHANGED)[SM.ROWS, SM.COLS][SM.CROP_TOP :]
        lw_wing(D)
        sw_core(D, flags)
        for k in range(4):
            np.save(CACHE / f"a{k}.npy", D[k])
        json.dump(REPORT, open(CACHE / "a.json", "w"), indent=1)
    REPORT.update(json.load(open(CACHE / "a.json")))
    return [np.load(CACHE / f"a{k}.npy") for k in range(4)]


def spike_check(D):
    """Brightness along each of the star's spikes (F162M, 3 px wide), 40-230 px out:
    the left spikes cross the rebuilt strip and must match their opposite numbers."""
    cx, cy = STAR
    d = D[0][cy - 260 : cy + 261, cx - 260 : cx + 261]
    Y, X = np.mgrid[-260:261, -260 : d.shape[1] - 260]
    r = np.hypot(X, Y)
    a = np.degrees(np.arctan2(Y, X)) % 360
    for name, ang in (("upper-left", 208), ("lower-right", 28), ("lower-left", 152), ("upper-right", 332), ("left strut", 180), ("right strut", 0)):
        on = np.abs(((a - ang + 180) % 360) - 180) * np.pi / 180 * r < 1.5
        print(f"{name:12s}", " ".join("%6.2f" % np.nanmedian(d[on & (r >= r0) & (r < r0 + 38)]) for r0 in (40, 78, 116, 154, 192)))


def check():
    D = stage_a()
    strip(D)
    spikes_back(D)
    spike_check(D)


def model():
    D0 = [np.load(PROJECT / f"band{k}.npy", mmap_mode="r") for k in range(4)]
    D = stage_a()
    strip(D)
    spikes_back(D)
    glow(D)
    spike_check(D)
    for k in range(4):
        np.save(W / f"finish{k}.npy", (np.asarray(D0[k], "f4") - D[k]).astype("f4"))
    json.dump(REPORT, open(W / "finish.json", "w"), indent=1)
    print(json.dumps(REPORT, indent=1))


def _write(sign):
    from astropy.io import fits

    for k, name in enumerate(NAMES):
        x = np.load(W / f"finish{k}.npy")
        f = FITS / f"{name}.fits"
        with fits.open(f) as hd:
            hist = [str(h) for h in hd[0].header.get("HISTORY", [])]
            on = any(TAG in h for h in hist)
            if (sign > 0 and on) or (sign < 0 and not on):
                raise SystemExit(f"{name}: finish {'already' if on else 'not'} applied")
            a = hd[0].data.astype("f4")
            n = x.shape[0]
            a[:n] -= sign * x[::-1]  # FITS rows are the 4320-row frame upside down; Dusk = frame[160:]
            h = hd[0].header.copy()
            if sign > 0:
                h["HISTORY"] = ("finish.py: exposure skies re-matched (skymatch), bright star SW core refilled from "
                                "F470N, spike strip beside it rebuilt from its symmetric side, off-frame stars' "
                                "glow removed as background; clean/finish*.npy.")
            else:
                del h["HISTORY"]
                for s in hist:
                    if TAG not in s:
                        h["HISTORY"] = s
            fits.PrimaryHDU(np.ascontiguousarray(a, ">f4"), h).writeto(f, overwrite=True)
        band = np.load(PROJECT / f"band{k}.npy")
        tmp = PROJECT / f"band{k}.tmp.npy"
        np.save(tmp, (band - sign * x).astype("f4"))
        tmp.replace(PROJECT / f"band{k}.npy")
        print(name, "done", flush=True)
    sys.path.insert(0, str(Path.home() / "siesta-designer" / "astro"))
    import stars as starlight
    from signals import build

    (PROJECT / "stars.json").unlink(missing_ok=True)
    starlight.ensure(PROJECT, [np.load(PROJECT / f"band{k}.npy", mmap_mode="r") for k in range(4)])
    build(PROJECT)
    (PROJECT / "thumb.json").unlink(missing_ok=True)


if __name__ == "__main__":
    {"model": model, "check": check, "apply": lambda: _write(1), "revert": lambda: _write(-1)}[sys.argv[1]]()
