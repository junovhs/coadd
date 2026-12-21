"""Subtract the rest of the vertical diffraction spike, along its full length, and refill the
bright star's saturated F444W core from F470N (see f444w_core).

clean.py fitted and subtracted the long vertical spike (from a bright star at and beyond the
top edge) but deliberately kept it near the top edge and within 350-750 px of the bright
star it passes. In the 8K frame those two zones join, so nearly the whole visible spike
stayed. This step models what is left with the same method (running median along the
fitted line, linear sky across the strip, field stars rejected by the median) and
subtracts it along the full length. Only the bright star's own core is protected: there
the spike profile is interpolated along the line from both sides, so none of the star's
light is read as spike.

Inputs:  results/hh1008/clean/clean{k}.npy and clean.json (line fit), from clean.py.
Outputs: results/hh1008/clean/spike_full{k}.npy (the extra model, float32, cropped to the
         strip; its box is in spike_full.json) and spike_full.json. `spike_full.py model` (HH 1008 venv) writes those; `spike_full.py apply` (Siesta venv) then:
         - sidequest/.work/studio/hh-1008/fits/{F162M,...}.fits (Siesta source FITS) and
         - ~/Siesta/Astro/HH 1008 · Dusk/band{k}.npy (its display planes)
         have the extra model subtracted, and that project's star separation and signal
         planes are rebuilt. clean{k}.npy itself is left as clean.py wrote it.
"""

import json
import sys
from pathlib import Path

import numpy as np
import cv2
from astropy.io import fits

HERE = Path(__file__).resolve().parent
W = HERE / "out" / "clean"
ROWS, COLS = slice(200, 4520), slice(3010, 10690)  # studio.py's 8K frame
SKY = (1.08, 1.49, 2.05, 1.58)
NAMES = ("F162M", "F164N", "F444W", "F470N")
STAR = (10402, 1317)  # the bright star the spike passes (clean-lattice x, y)
PROTECT = 70  # px along the line either side of the star's core
END_Y = (2300, 2600)
WING = (220, 40)  # wing pass: strip half-width and sky-edge width (px)
STAR_HALO = 450  # px along the line either side of the star bridged in the wing pass  # clean-lattice rows over which the subtraction fades out
DOTS, CORE = 5, 36
X_FROM = 9800  # clean.py's spike models right of this column are the vertical spike alone
CORE_BRIDGE = 300  # core pass: rows either side of the star bridged
# unusable spike core: half-width (px) at lattice rows, short- and long-wave (the long-wave
# spike's beads spread wider near the top), edge feather (px), last row
FILL_W = {False: ((200, 500, 900, 1100), (48, 32, 32, 14)), True: ((200, 700, 900, 1100), (72, 60, 32, 14))}
FILL_FEATHER, FILL_END = 8, 1750
DUST_R = (220, 280)  # dust removal radius: full to 220 px, fading out by 280 px
SYM_DX, SYM_ROWS = 0.25, 450  # star centre x offset found by symmetry (px); rows either side corrected
TILE_X, TILE_ROWS = 10565, (200, 1400)  # short-wave sky pedestal edge (lattice x) and row span
BOX = (9800, 0, 11437, 4732)  # stored model region (lattice x0, y0, x1, y1)  # narrow median window (px) and core half-width (px) for the spike's dots
FITS = HERE.parent / ".work" / "studio" / "hh-1008" / "fits"
PROJECT = Path.home() / "Siesta" / "Astro" / "HH 1008 · Dusk"


def profile(clean, data, p0, d, half, edge, window):
    """clean.model's spike profile along the full length (no keep zones), plus, in the core,
    a narrow-window profile where the spike's row of dots is strong: the 123 px median only
    removes the dots' average and leaves them as a checker of light and dark."""
    from scipy.ndimage import median_filter, gaussian_filter1d

    lo, hi = clean.clip_line(p0, d, data.shape)
    x, y, s, t = clean.strip_coords(p0, d, hi - lo, half, lo)
    strip = clean.sample(data, x, y)
    side = np.abs(t) >= half - edge

    def smooth(v):
        return gaussian_filter1d(median_filter(np.nan_to_num(v, nan=np.nanmedian(v)), window), window / 4)

    L = smooth(np.nanmedian(strip[t <= -(half - edge)], axis=0))
    R = smooth(np.nanmedian(strip[t >= half - edge], axis=0))
    sky = L[None, :] + (R - L)[None, :] * ((t - t[0]) / (t[-1] - t[0]))[:, None]
    resid = np.nan_to_num(strip - sky)
    taper = np.clip((half - np.abs(t)) / edge, 0, 1)[:, None]
    big = gaussian_filter1d(median_filter(resid, size=(1, window), mode="nearest"), window / 6, axis=1)
    big = np.where(side[:, None], 0, big) * taper
    fine = gaussian_filter1d(median_filter(resid, size=(1, DOTS), mode="nearest"), 1.0, axis=1)
    # Where are the dots? Their ripple about the smooth profile, in the core, per 150 px.
    core_t = np.abs(t) <= CORE
    # median over 301 px first: a single star on the line must not switch the narrow model on
    ripple = gaussian_filter1d(median_filter(np.abs(fine - big)[core_t].mean(0), 301, mode="nearest"), 75)
    floor = np.median(ripple)
    along = np.clip((ripple - 2 * floor) / (2 * floor), 0, 1)
    across = np.clip((CORE + 8 - np.abs(t)) / 8, 0, 1)[:, None]
    w = across * along[None, :]
    prof = big * (1 - w) + fine * w
    # The spike fades out by END_Y; beyond it (and its bright stars) nothing is subtracted.
    yy = p0[1] + s * d[1]
    prof = prof * np.clip((END_Y[1] - yy) / (END_Y[1] - END_Y[0]), 0, 1)[None, :]
    # Never remove more than the light standing above the local sky.
    prof = np.minimum(prof, np.clip(resid, 0, None))
    return prof, lo, s, t, resid


def extra_model(k):
    """Model the whole vertical spike afresh on the data as it was before clean.py's spike
    step (clean + clean.py's own spike model, which near this line is the vertical spike
    alone), with no keep zones, so the result has no edges where clean.py's zones began.
    Returns what to subtract from clean{k} (this model minus clean.py's)."""
    sys.path.insert(0, str(HERE))
    import clean  # clean.py's own spike model; its main is guarded

    c = np.load(W / f"clean{k}.npy")
    old = np.load(W / f"spike{k}.npy").astype("f4")
    old[:, :X_FROM] = 0  # the diagonal spike lies left of this; leave it as clean.py did
    base = c + old
    line = json.loads((W / "clean.json").read_text())[str(k)]["spikes"]["vertical"]
    p0, d = np.array(line["p0"]), np.array(line["d"])
    half, edge, window = 84, 20, 123
    prof, lo, s, t, resid = profile(clean, base, p0, d, half, edge, window)
    # Beside the bright star, interpolate the spike profile along the line from both sides,
    # so none of the star's own light or halo is read as spike.
    yy = p0[1] + s * d[1]  # s already starts at lo
    bridge(prof, np.abs(yy - STAR[1]) < CORE_BRIDGE)
    prof = np.clip(np.minimum(prof, resid), 0, None)  # only light above the local sky; never add
    total = paint(prof, p0, d, lo, s, half, base.shape)
    total += wings(clean, base - total, p0, d)
    rows = np.arange(base.shape[0], dtype="f4")[:, None]
    fade = np.clip((END_Y[1] - rows) / (END_Y[1] - END_Y[0]), 0, 1)  # below, clean.py's model stands
    removed = (total - old) * fade
    after = c - removed
    fill, nfill = unusable_core(clean, after, p0, d, k)
    removed += np.nan_to_num(after - FILLED[0])
    if k in (0, 1):
        removed += tile_step(FILLED[0])
        removed += beside_star(c - removed, p0, d, k)
    if k == 2:
        removed -= f444w_core(c - removed)
    if k in (2, 3):
        removed += star_only(c - removed, k)
    return removed, dict(core_bridge=CORE_BRIDGE, star=STAR, filled_px=nfill, tile=TILE.get(k), beside_star=SYM.get(k), dust=DUST.get(k),
                         box=list(BOX))


def bridge(prof, zone):
    if zone.any():
        i0, i1 = np.nonzero(zone)[0][[0, -1]]
        a, b = max(i0 - 1, 0), min(i1 + 1, prof.shape[1] - 1)
        w = np.linspace(0, 1, i1 - i0 + 1)[None, :]
        prof[:, i0 : i1 + 1] = prof[:, [a]] * (1 - w) + prof[:, [b]] * w


def paint(prof, p0, d, lo, s, half, shape):
    n = np.array([-d[1], d[0]])
    h, wd = shape
    out = np.zeros(shape, "f")
    corners = np.array([p0 + d * lo + n * u for u in (-half, half)] + [p0 + d * (lo + len(s)) + n * u for u in (-half, half)])
    x0, y0 = np.floor(corners.min(0)).astype(int).clip(0)
    x1, y1 = (np.ceil(corners.max(0)).astype(int) + 1).clip(max=(wd, h))
    Y, X = np.mgrid[y0:y1, x0:x1].astype("f")
    ss = (X - p0[0]) * d[0] + (Y - p0[1]) * d[1] - lo
    tt = (X - p0[0]) * n[0] + (Y - p0[1]) * n[1] + half
    out[y0:y1, x0:x1] = cv2.remap(prof.astype("f"), ss.astype("f"), tt.astype("f"), cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return out


FILLED = [None]


def unusable_core(clean, after, p0, d, k):
    """Above and beside the bright star the spike's core was 20-170 times the sky's pixel
    scatter (measured on the high-passed strip, before any subtraction), beaded at the pixel
    scale; no smooth model follows it, and subtracting one leaves a barcode. Those pixels,
    |t| <= FILL_HALF from the fitted line down to lattice row FILL_END (below, the beading is
    within 4x the sky), are treated like a saturated core: flagged unusable and filled from
    their neighbours by the pipeline's own normalized Gaussian fill (render.fill_holes), the
    step clean.py applies to saturated stars. No other image or texture is copied in."""
    h, w = after.shape
    Y, X = np.mgrid[0:FILL_END, 0:w].astype("f4")
    n = np.array([-d[1], d[0]])
    tt = (X - p0[0]) * n[0] + (Y - p0[1]) * n[1]
    # half-width: FILL_HALF at the top, narrowing to FILL_NEAR beside the star (rows FILL_Y),
    # then fading out above FILL_END; edges feathered over FILL_FEATHER px
    rows = Y[:, :1]
    FILL_Y, FILL_HW = FILL_W[k >= 2]
    hw = np.interp(rows, FILL_Y, FILL_HW)
    wgt = np.clip((hw + FILL_FEATHER - np.abs(tt)) / (2 * FILL_FEATHER), 0, 1)
    wgt *= np.clip((FILL_END - rows) / 150, 0, 1)
    weight = np.zeros(after.shape, "f4")
    weight[:FILL_END] = wgt
    mask = weight > 0
    # Fill across the strip as one would a bad column: per row along the line, a straight
    # line between the sky just outside each side (median of 8 px, then a 31-row running
    # median along the line so field stars on the edge do not leak in).
    from scipy.ndimage import median_filter

    half = int(max(FILL_HW) + FILL_FEATHER + 10)
    lo, hi = clean.clip_line(p0, d, after.shape)
    hi = min(hi, (FILL_END + 10 - p0[1]) / d[1])
    xg, yg, s, t = clean.strip_coords(p0, d, hi - lo, half, lo)
    strip = clean.sample(after, xg, yg)
    yy = p0[1] + s * d[1]
    edge = np.interp(yy, FILL_Y, FILL_HW) + FILL_FEATHER
    T = t[:, None]
    left = (T <= -edge[None, :]) & (T > -edge[None, :] - 8)
    right = (T >= edge[None, :]) & (T < edge[None, :] + 8)
    L = np.nanmedian(np.where(left, strip, np.nan), axis=0)
    R = np.nanmedian(np.where(right, strip, np.nan), axis=0)
    L = median_filter(np.nan_to_num(L, nan=np.nanmedian(L)), 31, mode="nearest")
    R = median_filter(np.nan_to_num(R, nan=np.nanmedian(R)), 31, mode="nearest")
    frac = np.clip((T + edge[None, :]) / (2 * edge[None, :]), 0, 1)
    across = (L[None, :] + (R - L)[None, :] * frac).astype("f4")
    # paint() maps strip columns s and rows t back onto the lattice (outside the strip: 0)
    fillimg = paint(across, p0, d, lo, s, half, after.shape)
    full = after.copy()
    blend = after * (1 - weight) + fillimg * weight
    full = np.where(weight > 0, blend, after)
    FILLED[0] = full
    return mask, int(mask.sum())


DUST = {}


def star_only(a, k):
    """Owner's artistic choice, not a data correction: remove the lopsided dust glow around
    the bright star in the long-wave filters (F444W, F470N), so only the star remains. The
    glow is real (it is in the raw exposures and on no other star). Webb's star pattern is
    no other bright star in these filters shows a smooth glow, only a core and narrow
    spikes; so the dust is the smoothed image (15 px median then 3 px Gaussian, which
    passes over the core, the spikes and field stars) above the sky of the ring just
    outside. That excess is subtracted within DUST_R px, faded in from 4 to 10 px and out from DUST_R[0] to
    DUST_R[1]. Returns the amount removed."""
    from scipy.ndimage import median_filter, gaussian_filter

    cx, cy = STAR[0] + SYM_DX, STAR[1]
    R0, R1 = DUST_R
    y0, y1, x0, x1 = cy - R1, cy + R1 + 1, int(cx) - R1, int(cx) + R1 + 1
    win = np.nan_to_num(a[y0:y1, x0:x1].astype("f4"))
    Y, X = np.mgrid[y0:y1, x0:x1].astype("f4")
    sm = lambda v: gaussian_filter(median_filter(v, 15, mode="nearest"), 3)
    r = np.hypot(X - cx, Y - cy)
    ring = (r >= R1) & (r < R1 + 60)
    sky = np.median(win[ring])
    excess = np.clip(sm(win) - sky, 0, None)
    w = np.clip((r - 4) / 6, 0, 1) * np.clip((R1 - r) / (R1 - R0), 0, 1)
    first = excess * w
    # finer pass for the narrow dust arcs near the core (inside 90 px, nearly no field stars)
    fine = np.clip(gaussian_filter(median_filter(win - first, 7, mode="nearest"), 1.5) - sky, 0, None)
    first += fine * np.clip((r - 4) / 6, 0, 1) * np.clip((90 - r) / 20, 0, 1)
    out = np.zeros(a.shape, "f4")
    out[y0:y1, x0:x1] = first
    DUST[k] = dict(removed_max=round(float(out.max()), 2), radius=list(DUST_R))
    return out


SYM = {}


def beside_star(a, p0, d, k):
    """Short-wave filters only. Beside the bright star the spike profile was bridged from
    outside the star's halo, which under-subtracts its broad wing there (a pale curtain left
    of the star with a straight edge). At 1.6 um this star shows no dust (the lopsided dust
    glow appears only at 4.4-4.7 um), and Webb's PSF is symmetric under a half turn, so the
    star's own light left of it equals its light the same distance right of it, where the
    spike does not reach. Measure the spike that is left as (data - data turned 180 degrees
    about the star's centre), median-filtered along the line (61 rows) so field stars on
    either side cancel out, and subtract it. Only between the strip's outer edge and 30 px
    from the star's centre, tapered at every edge."""
    from scipy.ndimage import median_filter, gaussian_filter

    cx, cy = STAR[0] + SYM_DX, STAR[1]
    Z, out_w = SYM_ROWS, 110
    y0, y1 = cy - Z, cy + Z + 1
    xl = int(p0[0] + d[0] * (cy - p0[1]) / d[1])  # the line's column at the star's row
    x0, x1 = xl - out_w - 10, int(cx) - 25
    win = a[y0:y1, x0:x1].astype("f4")
    Y, X = np.mgrid[y0:y1, x0:x1].astype("f4")
    rot = cv2.remap(a.astype("f4"), 2 * cx - X, 2 * cy - Y, cv2.INTER_LINEAR, borderValue=np.nan)
    # The sky is not symmetric about the star (brighter to the upper right); a half turn
    # would read that as spike. Per row, take the sky from clear strips on both sides
    # (200-300 px left of the line, 250-350 px right of the star: outside the strip and
    # nearly all of the halo), median-smoothed over 61 rows, interpolate it straight across,
    # and remove its half-turn difference.
    from scipy.ndimage import gaussian_filter1d

    ys = np.arange(cy - Z - 40, cy + Z + 41)
    def side(c0, c1):
        v = np.nanmedian(a[ys[0] : ys[-1] + 1, c0:c1], axis=1)
        return gaussian_filter1d(median_filter(v, 61, mode="nearest"), 20)
    cl, cr = xl - 250.0, cx + 300.0
    sl, sr = side(int(cl) - 50, int(cl) + 50), side(int(cr) - 50, int(cr) + 50)
    def skyat(xx, yy):
        lv = np.interp(yy, ys, sl)
        rv = np.interp(yy, ys, sr)
        return lv + (rv - lv) * (xx - cl) / (cr - cl)
    tilt = skyat(X, Y) - skyat(2 * cx - X, 2 * cy - Y)
    r = np.nan_to_num(win - rot - tilt)
    r = gaussian_filter(median_filter(r, size=(61, 7), mode="nearest"), (15, 2))
    xline = p0[0] + d[0] * (Y - p0[1]) / d[1]
    wx = np.clip((X - (xline - out_w - 10)) / 20, 0, 1) * np.clip((cx - 30 - X) / 15, 0, 1)
    wy = np.clip((Z - np.abs(Y - cy)) / 120, 0, 1)
    corr = np.zeros(a.shape, "f4")
    corr[y0:y1, x0:x1] = r * wx * wy
    SYM[k] = dict(centre=[cx, cy],  max=round(float(corr.max()), 2), min=round(float(corr.min()), 2))
    return corr


TILE = {}


def tile_step(a):
    """In F162M and F164N the sky right of lattice x ~10565, from the top to ~row 1200, is
    covered by two dithers only (nrcb1, exposures 1 and 2) and sits ~0.6-1.0 MJy/sr above
    the sky beside it, where four dithers overlap: the i2d's sky matching left a pedestal,
    seen as a straight-edged pale rectangle. Level it: per row, subtract the step measured
    across the edge (median of 40 px each side, smoothed over 121 rows), right of the edge."""
    from scipy.ndimage import median_filter, gaussian_filter1d

    x0 = TILE_X
    blk = a[:, x0 - 60 : x0 + 60]
    colprof = np.nanmedian(blk[TILE_ROWS[0] + 100 : TILE_ROWS[0] + 900], axis=0)
    dd = np.diff(median_filter(colprof, 5))
    e = x0 - 60 + int(np.argmax(dd[5:-5])) + 5 + 1  # first column of the brighter side
    L = np.nanmedian(a[:, e - 44 : e - 4], axis=1)
    R = np.nanmedian(a[:, e + 4 : e + 44], axis=1)
    step = gaussian_filter1d(median_filter(np.nan_to_num(R - L), 121, mode="nearest"), 30)
    rows = np.arange(a.shape[0])
    step = np.where((rows >= TILE_ROWS[0]) & (rows < TILE_ROWS[1]), np.clip(step, 0, None), 0)
    out = np.zeros(a.shape, "f4")
    out[:, e:] = step[:, None]
    TILE[len(TILE)] = dict(edge_x=int(e), max_step=round(float(step.max()), 3),
                           rows=[int(rows[step > 0.05].min()), int(rows[step > 0.05].max())])
    return out


def f444w_core(f444w):
    """The bright star's F444W core saturated; clean.py filled it from the ring around it,
    leaving a flat plateau about 60 times too dim, so the star's centre lacks F444W's yellow
    and reads cyan. Fill those pixels from F470N (same long-wave camera, 4.7 vs 4.4 um,
    unsaturated there), scaled by a straight-line fit on the unflagged ring 18-40 px out,
    the method clean.py uses for one-filter ghosts. Returns new - old (added light)."""
    flags = cv2.imread(str(W / "flags.png"), cv2.IMREAD_UNCHANGED)
    donor = np.load(W / "clean3.npy", mmap_mode="r")
    x, y = STAR
    r = 60
    win = (slice(y - r, y + r + 1), slice(x - r, x + r + 1))
    a, b = np.asarray(f444w[win], "f8"), np.asarray(donor[win], "f8")
    fl = flags[win]
    filled = ((fl >> 2) & 1) | ((fl >> 6) & 1)  # F444W restacked or interpolated
    Y, X = np.mgrid[-r : r + 1, -r : r + 1]
    rr = np.hypot(X, Y)
    hole = cv2.dilate((filled & (rr < 30)).astype("u1"), np.ones((5, 5), np.uint8)).astype(bool)
    ring = (rr >= 18) & (rr <= 40) & ~hole & np.isfinite(a) & np.isfinite(b)
    coef = np.polyfit(b[ring], a[ring], 1)
    edge = cv2.GaussianBlur(hole.astype("f4"), (0, 0), 1.5)
    new = a * (1 - edge) + (coef[0] * b + coef[1]) * edge
    out = np.zeros(f444w.shape, "f4")
    out[win] = np.nan_to_num(new - a)
    F444W_CORE.update(scale=round(float(coef[0]), 4), offset=round(float(coef[1]), 3), px=int(hole.sum()),
                      ring_px=int(ring.sum()))
    return out


F444W_CORE = {}


def wings(clean, data, p0, d):
    """Second pass on what the core pass left: the spike's broad wings, out to +-WING px,
    with a wider median. Across the bright star's halo the wing profile is bridged along the
    line from both sides, so none of the star's own light is read as spike."""
    from scipy.ndimage import median_filter, gaussian_filter1d

    half, edge = WING
    window = 301
    lo, hi = clean.clip_line(p0, d, data.shape)
    x, y, s, t = clean.strip_coords(p0, d, hi - lo, half, lo)
    strip = clean.sample(data, x, y)
    side = np.abs(t) >= half - edge

    def smooth(v):
        return gaussian_filter1d(median_filter(np.nan_to_num(v, nan=np.nanmedian(v)), window), window / 4)

    L = smooth(np.nanmedian(strip[t <= -(half - edge)], axis=0))
    R = smooth(np.nanmedian(strip[t >= half - edge], axis=0))
    sky = L[None, :] + (R - L)[None, :] * ((t - t[0]) / (t[-1] - t[0]))[:, None]
    resid = np.nan_to_num(strip - sky)
    prof = gaussian_filter1d(median_filter(resid, size=(1, window), mode="nearest"), window / 6, axis=1)
    prof = np.where(side[:, None], 0, prof) * np.clip((half - np.abs(t)) / edge, 0, 1)[:, None]
    yy = p0[1] + s * d[1]
    halo = np.abs(yy - STAR[1]) < STAR_HALO
    if halo.any():
        i0, i1 = np.nonzero(halo)[0][[0, -1]]
        a, b = max(i0 - 1, 0), min(i1 + 1, len(s) - 1)
        w = np.linspace(0, 1, i1 - i0 + 1)[None, :]
        prof[:, i0 : i1 + 1] = prof[:, [a]] * (1 - w) + prof[:, [b]] * w
    prof = prof * np.clip((END_Y[1] - yy) / (END_Y[1] - END_Y[0]), 0, 1)[None, :]
    prof = np.clip(np.minimum(prof, resid), 0, None)
    n = np.array([-d[1], d[0]])
    h, wd = data.shape
    out = np.zeros(data.shape, "f")
    corners = np.array([p0 + d * lo + n * u for u in (-half, half)] + [p0 + d * (lo + len(s)) + n * u for u in (-half, half)])
    x0, y0 = np.floor(corners.min(0)).astype(int).clip(0)
    x1, y1 = (np.ceil(corners.max(0)).astype(int) + 1).clip(max=(wd, h))
    Y, X = np.mgrid[y0:y1, x0:x1].astype("f")
    ss = (X - p0[0]) * d[0] + (Y - p0[1]) * d[1] - lo
    tt = (X - p0[0]) * n[0] + (Y - p0[1]) * n[1] + half
    out[y0:y1, x0:x1] = cv2.remap(prof.astype("f"), ss.astype("f"), tt.astype("f"), cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return out


def model():
    """Step 1 (HH 1008 environment): fit and save the extra spike model per band."""
    log = {}
    for k in range(4):
        removed, info = extra_model(k)
        x0, y0, x1, y1 = BOX
        np.save(W / f"spike_full{k}.npy", removed[y0:y1, x0:x1])  # exact, so it can be added back
        log[NAMES[k]] = info | ({"f444w_core": F444W_CORE} if k == 2 else {})
        print(NAMES[k], info, flush=True)
    (W / "spike_full.json").write_text(json.dumps(log, indent=1))


def extras():
    """The saved models, placed on the 8K frame (render orientation)."""
    log = json.loads((W / "spike_full.json").read_text())
    out = []
    for k, name in enumerate(NAMES):
        x0, y0, x1, y1 = log[name]["box"]
        full = np.zeros((4732, 11437), "f4")
        full[y0:y1, x0:x1] = np.load(W / f"spike_full{k}.npy")
        out.append(full[ROWS, COLS])
    return out


def apply():
    """Step 2 (Siesta environment): subtract from the Siesta source FITS and the Dusk planes."""
    ex = extras()
    for k, name in enumerate(NAMES):
        f = FITS / f"{name}.fits"
        with fits.open(f) as hd:
            if any("spike_full.py" in str(x) for x in hd[0].header.get("HISTORY", [])):
                raise SystemExit(f"{name}: spike_full already applied")
            a = hd[0].data.astype("f4") - ex[k][::-1]
            hd[0].header["HISTORY"] = "spike_full.py: vertical spike removed, sky step levelled, bright star dust removed (owner choice); clean/spike_full*.npy."
            fits.PrimaryHDU(np.ascontiguousarray(a, ">f4"), hd[0].header).writeto(f, overwrite=True)
        band = np.load(PROJECT / f"band{k}.npy")
        tmp = PROJECT / f"band{k}.tmp.npy"
        np.save(tmp, (band - ex[k]).astype("f4"))
        tmp.replace(PROJECT / f"band{k}.npy")
    sys.path.insert(0, str(Path.home() / "siesta-designer" / "astro"))
    import stars as starlight
    from signals import build

    (PROJECT / "stars.json").unlink(missing_ok=True)
    starlight.ensure(PROJECT, [np.load(PROJECT / f"band{k}.npy", mmap_mode="r") for k in range(4)])
    build(PROJECT)
    (PROJECT / "thumb.json").unlink(missing_ok=True)


def revert():
    """Add the applied model back (exact): Dusk planes and FITS return to clean.py's output."""
    ex = extras()
    for k, name in enumerate(NAMES):
        f = FITS / f"{name}.fits"
        with fits.open(f) as hd:
            hist = [str(x) for x in hd[0].header.get("HISTORY", [])]
            if not any("spike_full.py" in x for x in hist):
                raise SystemExit(f"{name}: spike_full not applied")
            a = hd[0].data.astype("f4") + ex[k][::-1]
            h = hd[0].header.copy()
            del h["HISTORY"]
            for x in hist:
                if "spike_full.py" not in x:
                    h["HISTORY"] = x
            fits.PrimaryHDU(np.ascontiguousarray(a, ">f4"), h).writeto(f, overwrite=True)
        band = np.load(PROJECT / f"band{k}.npy")
        tmp = PROJECT / f"band{k}.tmp.npy"
        np.save(tmp, (band + ex[k]).astype("f4"))
        tmp.replace(PROJECT / f"band{k}.npy")


CROP_TOP = 160  # rows trimmed off the top of Dusk: the frame edge cut two bright stars just above it


def crop():
    """Trim CROP_TOP rows off the top of the Dusk project (width unchanged), keeping every
    mask on the same sky: normalized y and heights are rescaled to the new frame. Backs up
    session.json, source.json and the Siesta spike planes to backup-before-crop/ first."""
    import shutil

    sys.path.insert(0, str(Path.home() / "siesta-designer" / "astro"))
    import session
    import stars as starlight
    from signals import build

    meta = json.loads((PROJECT / "source.json").read_text())
    H0 = meta["height"]
    if H0 != 4320:
        raise SystemExit(f"Dusk is {H0} rows tall, already cropped?")
    T, H1 = CROP_TOP, H0 - CROP_TOP
    bak = PROJECT / "backup-before-crop"
    bak.mkdir(exist_ok=True)
    for f in ["session.json", "source.json"] + [f"spike{k}.npy" for k in range(4)]:
        shutil.copy2(PROJECT / f, bak / f)
    doc = session.read(PROJECT)
    ny = lambda y: (y * H0 - T) / H1
    sh = lambda v: v * H0 / H1

    def shape(m):
        if not isinstance(m, dict):
            return
        if m.get("type") == "ellipse":
            m["y"], m["ry"] = ny(m["y"]), sh(m["ry"])
        elif m.get("type") == "brush":
            for st in m.get("strokes", []):
                st["points"] = [[x, ny(y)] for x, y in st["points"]]
                st["radius"] = sh(st["radius"])
        elif m.get("type") == "ramp":
            m["y"], m["y2"] = ny(m["y"]), ny(m["y2"])
        elif m.get("type") not in (None, "target"):
            raise SystemExit(f"unhandled mask type {m.get('type')}")
        if m.get("paint"):
            for st in m["paint"]:
                st["points"] = [[x, ny(y)] for x, y in st["points"]]
                st["radius"] = sh(st["radius"])

    def walk(layers):
        for l in layers:
            shape(l.get("mask"))
            if l.get("kind") == "fill" and "y2" in l:
                l["y"], l["y2"] = ny(l["y"]), ny(l["y2"])
            if l.get("look"):
                walk(l["look"])
    walk(doc["layers"])
    for t in doc.get("targets", []):
        for r in t.get("rules", []):
            shape(r.get("shape"))
    for k in range(4):
        b = np.load(PROJECT / f"band{k}.npy")
        tmp = PROJECT / f"band{k}.tmp.npy"
        np.save(tmp, np.ascontiguousarray(b[T:]))
        tmp.replace(PROJECT / f"band{k}.npy")
        sp = np.load(PROJECT / f"spike{k}.npy")
        np.save(PROJECT / f"spike{k}.npy", np.vstack([sp[T:], np.zeros((T, sp.shape[1]), sp.dtype)]))
    meta["height"] = H1
    (PROJECT / "source.json").write_text(json.dumps(meta, indent=2))
    session.save(PROJECT, doc, "Agent")
    (PROJECT / "stars.json").unlink(missing_ok=True)
    for k in range(4):
        (PROJECT / f"star{k}.npy").unlink(missing_ok=True)
    starlight.ensure(PROJECT, [np.load(PROJECT / f"band{k}.npy", mmap_mode="r") for k in range(4)])
    build(PROJECT)
    (PROJECT / "thumb.json").unlink(missing_ok=True)


if __name__ == "__main__":
    {"model": model, "apply": apply, "revert": revert, "crop": crop}[sys.argv[1]]()
