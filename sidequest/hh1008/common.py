import numpy as np, cv2, os, json, csv
from scipy.spatial import cKDTree
from astropy.wcs import WCS
from astropy.io import fits
from fetch import files, base
from pathlib import Path

cv2.setNumThreads(3)
out = Path("out")
names = "162 164 444 470 2006 2015".split()
scale = 8.67531793074749e-6 * 3600
H, W = 12600, 8400
grid = WCS(naxis=2)
grid.wcs.crpix = [W / 2 + 1, H / 2 + 1]
grid.wcs.crval = [161.16552, -59.96464]
grid.wcs.cdelt = [-scale / 3600, scale / 3600]
grid.wcs.ctype = ["RA---TAN", "DEC--TAN"]
head = np.array(grid.all_world2pix(161.18858333, -59.93211111, 0))
bow = np.array([2475.0, 7180.0])


def read(n):
    return fits.getdata(out / (n + ".fits"))


def save(n, a, unit="MJy/sr", **kw):
    h = grid.to_header()
    h.update(BUNIT=unit, **kw)
    fits.writeto(out / (n + ".fits"), a, h, overwrite=True)


def mad(a, axis=None):
    return (
        np.median(abs(a - np.median(a, axis=axis, keepdims=True)), axis=axis) * 1.4826
    )


def measure(a, k):
    # Compact local maxima, subpixel centroid, isolated aperture and local noise
    s = a[::8, ::8]
    q = np.nanpercentile(s, [0.1, 1, 10, 50, 90, 99, 99.9, 99.99])
    b = cv2.GaussianBlur(np.nan_to_num(a, nan=float(q[3])), (5, 5), 0.82)
    hi = b - cv2.GaussianBlur(b, (19, 19), 3.5)
    noise = mad(hi[::6, ::6])
    y, x = np.where(
        (hi == cv2.dilate(hi, np.ones((9, 9), "uint8")))
        & (hi > max(noise * 6, (q[4] - q[2]) * 0.03))
    )
    ok = (x > 10) & (y > 10) & (x < a.shape[1] - 11) & (y < a.shape[0] - 11)
    x, y = x[ok], y[ok]
    dy, dx = np.mgrid[-9:10, -9:10]
    r = np.hypot(dx, dy)
    stamp = a[y[:, None, None] + dy, x[:, None, None] + dx]
    stamp = stamp[np.isfinite(stamp).all((1, 2))]
    good = np.isfinite(a[y[:, None, None] + dy, x[:, None, None] + dx]).all((1, 2))
    x, y = x[good], y[good]
    bg = stamp[:, r > 7]
    t = stamp - np.median(bg, axis=1)[:, None, None]
    peak = t[:, 9, 9]
    sn = peak / np.maximum(mad(bg, 1), 1e-7)
    flux = t[:, r < 5].sum(1)
    core = t[:, r <= 2.5].clip(0)
    ratio = flux / np.maximum(peak, 1e-8)
    keep = (sn > 9) & (ratio > 3.1) & (ratio < 16) & (peak > 0)

    def moment(d):
        return (core * d[r <= 2.5]).sum(1) / np.maximum(core.sum(1), 1e-8)

    res = np.column_stack([x + moment(dx), y + moment(dy), flux, peak, sn, ratio])[keep]
    print(
        k, q.round(4), len(res), np.percentile(res[:, 3], [25, 75, 95, 100]), flush=True
    )
    return res


def transform(x, A):
    return x @ A[:, :2].T + A[:, 2]


def lock(x, ref):
    tree = cKDTree(ref)
    A = np.eye(2, 3)
    for radius in [9, 5, 3, 2, 1.6]:
        d, j = tree.query(transform(x, A))
        m = (d < radius) & (
            cKDTree(transform(x, A)).query(ref[j])[1] == np.arange(len(x))
        )
        assert m.sum() > 8, m.sum()
        A = np.linalg.lstsq(np.c_[x[m], np.ones(m.sum())], ref[j[m]], rcond=None)[0].T
    d = np.linalg.norm(transform(x[m], A) - ref[j[m]], axis=1)
    return A, np.c_[x[m], ref[j[m]], d]


def warp(a, w, A):
    # Inverse TAN transform sampled at 33x33 nodes, fit quadratic, audit errors
    y, x = np.mgrid[0:H:33j, 0:W:33j].reshape(2, -1)
    xy = (np.c_[x, y] - A[:, 2]) @ np.linalg.inv(A[:, :2]).T
    uv = w.all_world2pix(grid.all_pix2world(xy, 0), 0)

    def terms(x, y):
        return np.stack([x * 0 + 1, x, y, x * x, x * y, y * y], -1)

    T = terms(x / W, y / H)
    c = np.linalg.lstsq(T, uv, rcond=None)[0]
    assert abs(T @ c - uv).max() < 0.002
    res = np.empty((H, W), "f")
    X = np.arange(W)[None, :] / W
    for i in range(0, H, 400):
        Y = np.arange(i, min(H, i + 400))[:, None] / H

        def field(p):
            return (
                p[0] + p[1] * X + p[2] * Y + p[3] * X * X + p[4] * X * Y + p[5] * Y * Y
            ).astype("f")

        res[i : i + 400] = cv2.remap(
            a,
            *map(field, c.T),
            cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=float("nan"),
        )
    return res
