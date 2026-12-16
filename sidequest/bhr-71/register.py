"""Register calibrated mosaics. Pixel coordinates are zero based, FITS y upward."""

from fetch import files, fits, Path
import numpy as np, cv2
from astropy.wcs import WCS
from scipy.spatial import cKDTree
import json

cv2.setNumThreads(4)
cache = Path("cache")
bands = ["g", "r", "i", "z", "200", "212", "360", "480"]


def source(b):
    if b in bands[:4]:
        return cache / "decaps2.fits", 0
    return cache / files[bands.index(b) - 4], 1


def wcs(b):
    p, i = source(b)
    return WCS(fits.getheader(p, i), naxis=2)


def plane(b):
    return np.load(cache / (b + ".npy"), mmap_mode="r")


def destripe(data, b):
    from scipy.ndimage import median_filter
    import warnings

    # Sample each readout row in short cells. Reject bright compact sources
    # by taking the median across several cells before estimating the bias.
    ny, nx = data.shape
    step = 96 if b == "212" else 128
    cols = nx // step
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        sky = np.vstack(
            [
                np.nanmedian(
                    data[j : j + 256, : cols * step].reshape(-1, cols, step), axis=2
                )
                for j in range(0, ny, 256)
            ]
        )
        base = np.nanmedian(sky)
    sky = np.nan_to_num(sky, nan=base)
    row = median_filter(sky, size=(1, 7), mode="nearest")
    low = cv2.GaussianBlur(row, (1, 101), 0, sigmaY=15)
    corr = row - low
    if b == "212":
        # Narrowband contributes compact line structure only.
        corr += median_filter(low, size=(1, 5)) - base
        corr = np.clip(corr, -1.8, 1.8)
    if b != "212":
        corr = np.clip(corr, -0.035, 0.035)
    for j in range(0, ny, 256):
        data[j : j + 256] -= cv2.resize(
            corr[j : j + 256],
            (cols * step, len(corr[j : j + 256])),
            interpolation=cv2.INTER_LINEAR,
        )[:, np.minimum(np.arange(nx), cols * step - 1)]

    if b == "212":
        # Remove column pedestals in vertical sections. A broad median along
        # each column prevents individual stars from driving the subtraction.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            offsets = np.vstack(
                [np.nanmedian(data[j : j + 384 : 3], axis=0) for j in range(0, ny, 384)]
            )
        offsets = median_filter(np.nan_to_num(offsets, nan=base), size=(1, 17)) - base
        for j in range(0, ny, 384):
            data[j : j + 384] -= np.clip(offsets[j // 384], -0.45, 0.45)


def repair(data, good, b):
    # Enclosed bad pixels only. Preserve external margins and the exact mask.
    holes = np.pad((~good).astype("uint8"), 1, constant_values=1)
    cv2.floodFill(holes, None, (0, 0), 2, flags=8)
    holes = holes[1:-1, 1:-1] == 1
    y, x = np.nonzero(holes)
    np.savez_compressed(cache / (b + "defects.npz"), x=x, y=y)
    values = np.zeros(len(y))
    total = np.zeros(len(y))
    for u, v in [(0, 1), (1, 0)]:
        sides = []
        for sign in [-1, 1]:
            step = np.ones(len(y), int)
            while True:
                yy, xx = y + sign * u * step, x + sign * v * step
                missing = holes[yy, xx]
                if not missing.any():
                    break
                step[missing] += 1
            sides.append((step, data[yy, xx]))
        (l, a), (r, c) = sides
        weight = 1 / (l + r)
        values += (a * r + c * l) * weight**2
        total += weight
    data[y, x] = values / total
    print(b, "enclosed defects", len(x), flush=True)


def prepare(b):
    path, index = source(b)
    with fits.open(path) as hd:
        sci = hd[index].data if index else hd[0].data[bands.index(b)]
        data = np.array(sci, dtype="f")
        good = np.isfinite(data)
        if index:
            good &= hd["WHT"].data > 0
        print(
            b,
            good.mean(),
            np.nanpercentile(data[::8, ::8], [0.1, 5, 25, 50, 90, 99, 99.9, 99.99]),
            flush=True,
        )
        data[~good] = np.nan
        if index:
            destripe(data, b)
        sample = data[::5, ::5]
        sky = np.nanpercentile(sample, 10)
        data -= sky
        # Replace only isolated single-pixel outliers beyond the local PSF.
        noise = np.nanpercentile(sample, 25) - np.nanpercentile(sample, 10)
        kernel = np.ones((3, 3), np.uint8)
        kernel[1, 1] = 0
        count = 0
        for y in range(0, len(data), 512):
            tile = data[max(0, y - 1) : y + 513]
            idx = slice(int(y > 0), int(y > 0) + 512)
            v = tile[idx]
            mask = (v > 10 * np.maximum(cv2.dilate(tile, kernel)[idx], 5 * noise)) | (
                v < cv2.erode(tile, kernel)[idx] - 30 * noise
            )
            v[mask] = cv2.medianBlur(tile, 3)[idx][mask]
            count += mask.sum()
        print(b, "isolated", count, flush=True)
        if index:
            repair(data, good, b)
        np.save(cache / (b + ".npy"), data)
        small = cv2.resize(
            np.nan_to_num(data, copy=False), (800, 700), interpolation=cv2.INTER_AREA
        )
        cv2.imwrite(
            str(cache / (b + ".png")),
            np.clip(42 * np.arcsinh(small / (noise * 3))[::-1] + 10, 0, 255).astype(
                "uint8"
            ),
        )
        np.save(cache / (b + "stars.npy"), stars(plane(b), b))


def stars(data, b):
    optical = b in bands[:4]
    sigma = 1.55 if optical else 1.15
    threshold = np.nanpercentile(data[::4, ::4], 98.5)
    yy, xx = np.mgrid[-5:6, -5:6]
    result = []
    for y in range(10, len(data) - 10, 600):
        a = np.nan_to_num(data[y - 10 : min(y + 600, len(data) - 10) + 10])
        smooth = cv2.GaussianBlur(a, (9, 9), sigma)
        iy, ix = np.nonzero(
            (
                (smooth == cv2.dilate(smooth, np.ones((13, 13), np.uint8)))
                & (smooth > threshold)
            )[10:-10, 10:-10]
        )
        for x, j in zip(ix + 10, iy + 10):
            patch = a[j - 5 : j + 6, x - 5 : x + 6].astype(float)
            patch -= np.median(patch[xx**2 + yy**2 >= 20])
            if patch[5, 5] < threshold or patch[5, 5] < patch.max() * 0.6:
                continue
            weight = patch.clip(0) * np.exp(-(xx**2 + yy**2) / 12)
            dx, dy = [(weight * u).sum() / weight.sum() * 1.35 for u in (xx, yy)]
            if max(abs(dx), abs(dy)) < 1.6:
                result.append((x + dx, y + j - 10 + dy, patch[5, 5]))
    print(b, len(result), "stars", flush=True)
    return np.array(result)


def projection(b):
    ref = wcs("200")
    src = wcs(b)
    xy = np.array([[0, 0], [0, 10000], [11500, 0], [11500, 10000]], np.float32)
    uv = src.all_world2pix(ref.all_pix2world(xy, 0), 0)
    return cv2.getPerspectiveTransform(uv.astype("f"), xy)


def transform(points, H):
    return cv2.perspectiveTransform(np.array(points, dtype=float).reshape(-1, 1, 2), H)[
        :, 0
    ]


def fit(b, refpoints):
    H = projection(b)
    stars = np.load(cache / (b + "stars.npy"))
    xy = transform(stars[:, :2], H)
    dist, ind = cKDTree(refpoints).query(xy)
    offset = refpoints[ind] - xy
    take = dist < (16 if b in bands[:4] else 5)
    delta = np.median(offset[take], axis=0)
    for radius in ([8, 5, 3] if b in bands[:4] else [2, 1, 0.65]):
        take = np.linalg.norm(offset - delta, axis=1) < radius
        assert take.sum() >= 8, (b, take.sum(), delta)
        model = np.linalg.lstsq(
            np.c_[xy[take], np.ones(take.sum())], offset[take], rcond=None
        )[0]
        delta = np.c_[xy, np.ones(len(xy))] @ model
    residual = np.linalg.norm((offset - delta)[take], axis=1)
    print(b, take.sum(), model[-1], np.percentile(residual, [50, 90]), flush=True)
    M = np.eye(3)
    M[:2] += model.T
    return M @ H, xy[take] + delta[take]


def warp(a, H, shape, mode=cv2.INTER_CUBIC):
    return cv2.warpPerspective(
        a,
        H,
        shape,
        flags=mode,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=float("nan") if a.dtype.kind == "f" else 0,
    )


def rectangle(good):
    # All pixels of each 8x8 block must pass, including the resampling kernel.
    ny, nx = np.array(good.shape) // 8
    cells = good[: ny * 8, : nx * 8].reshape(ny, 8, nx, 8).all((1, 3))
    height = np.zeros(nx + 1, int)
    best = (0, None)
    for y, row in enumerate(cells):
        height[:-1] = (height[:-1] + 1) * row
        stack = []
        for x, h in enumerate(height):
            left = x
            while stack and stack[-1][1] > h:
                left, k = stack.pop()
                area = k * (x - left)
                if area > best[0] and left < nx // 2 < x and y - k < ny // 2 <= y:
                    best = (area, [int(u * 8) for u in (left, y - k + 1, x, y + 1)])
            if h and (not stack or stack[-1][1] < h):
                stack.append((left, h))
    return best[1]


def register():
    pts = np.load(cache / "200stars.npy")[:, :2]
    good = np.ones(plane("200").shape, np.uint8)
    matrices = {}
    for b in bands:
        H, matched = fit(b, pts) if b != "200" else (np.eye(3), pts)
        matrices[b] = H.tolist()
        np.save(cache / (b + "matched.npy"), matched)
        mask = np.isfinite(plane(b)).astype("uint8")
        if b != "200":
            mask = cv2.erode(
                mask,
                np.ones((5, 5), np.uint8),
                borderType=cv2.BORDER_CONSTANT,
                borderValue=0,
            )
        good &= warp(mask, H, good.shape[::-1], cv2.INTER_NEAREST)
        print("coverage", b, good.mean(), flush=True)
    cv2.imwrite(
        "cache/valid.png",
        cv2.resize(good * 255, (920, 808), interpolation=cv2.INTER_AREA)[::-1],
    )
    crop = rectangle(good)
    print("crop", crop, flush=True)
    if crop is None:
        return
    x, y, r, t = crop
    assert good[y:t, x:r].all()
    ref = wcs("200")
    sky = ref.all_pix2world(
        [
            [x - 0.5, y - 0.5],
            [r - 0.5, y - 0.5],
            [r - 0.5, t - 0.5],
            [x - 0.5, t - 0.5],
            [(x + r - 1) / 2, (y + t - 1) / 2],
        ],
        0,
    )
    print(r - x, t - y, sky, flush=True)
    (cache / "grid.json").write_text(
        json.dumps(dict(crop=crop, sky=sky.tolist(), matrices=matrices), indent=2)
    )


if __name__ == "__main__":
    import time

    todo = bands.copy()
    while todo:
        for b in todo.copy():
            if (cache / (b + "stars.npy")).exists() and (
                b in bands[:4] or (cache / (b + "defects.npz")).exists()
            ):
                todo.remove(b)
            elif source(b)[0].exists():
                prepare(b)
                todo.remove(b)
        if todo:
            time.sleep(5)
    register()
