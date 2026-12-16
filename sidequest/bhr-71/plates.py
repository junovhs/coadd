"""BHR 71 production. All display views use the approved F200W footprint."""

from pathlib import Path
import numpy as np, cv2, json, shutil, math
from PIL import Image
from astropy.io import fits

Image.MAX_IMAGE_PIXELS = None
root = Path.home() / "Pictures/BHR-71"
cache = root / "cache"
master = Path.home() / "Downloads/bhr-71-native-master.png"
web = Path("../../docs/deep-dives/assets/bhr-71")
proof = Path("proofs")
proof.mkdir(exist_ok=True)
grid = json.loads((cache / "grid.json").read_text())
x, y, r, t = grid["crop"]
W, H = r - x, t - y
cv2.setNumThreads(4)


def optical(g, r, weight=0):
    # Weights in sky-noise units. A soft toe preserves shadow variation.
    a = (g - 0.0041) * 160
    b = (r - 0.011) * 63
    lum = a * (1 - weight) + b * weight
    lum = 0.5 * (lum + np.sqrt(lum**2 + 0.24))
    light = 0.009 + 0.991 * np.arcsinh(lum * 0.56) / np.arcsinh(72)
    tint = np.clip((b - a) / (lum + 3), -1, 1) * weight
    return np.uint8(
        np.clip(
            np.stack([light * (1 - 0.45 * tint), light, light * (1 + 0.5 * tint)], -1)
            * 255
            + 0.5,
            0,
            255,
        )
    )


def audit():
    data = fits.getdata(cache / "decaps2.fits")
    assert data.shape == (4, 1800, 1800) and np.isfinite(data).all()
    g, r, i, z = [
        cv2.GaussianBlur(np.load(cache / (b + "proof.npy")), (7, 7), 1) for b in "griz"
    ]
    for a in (g, r, i, z):
        print(
            np.percentile(a[656:718, 630:682], [25, 50, 90]),
            np.percentile(a[518:550, 636:674], [25, 50, 90]),
        )
    cv2.imwrite(
        "proofs/options.png",
        np.hstack(
            [
                cv2.resize(optical(g, r, k), (490, 421), interpolation=cv2.INTER_AREA)
                for k in [0, 0.17, 0.45]
            ]
        ),
    )


def register(img):
    # Independent check against actual master star cores. Hold out every fourth star.
    matrix = np.array([[1, 0, -x], [0, -1, t - 1], [0, 0, 1.0]]) @ grid["matrices"]["g"]
    stars = np.load(cache / "gstars.npy")
    coords = cv2.perspectiveTransform(stars[None, :, :2].copy(), matrix)[0]
    src = np.load(cache / "g.npy")
    rows = []
    for (u, v, peak), (cx, cy) in zip(stars, coords):
        if not (40 < cx < W - 40 and 40 < cy < H - 40 and peak > 0.075):
            continue
        px, py = round(cx), round(cy)
        core = img[py - 12 : py + 13, px - 12 : px + 13].mean(2)
        a, b = np.unravel_index(core.argmax(), core.shape)
        if max(abs(a - 12), abs(b - 12)) > 6 or core.max() < 110:
            continue
        yy, xx = np.mgrid[-12:13, -12:13]
        wt = np.maximum(core - 70, 0) * np.exp(
            -((xx + 12 - b) ** 2 + (yy + 12 - a) ** 2) / 18
        )
        pos = (
            np.array([px, py]) + np.array([(wt * xx).sum(), (wt * yy).sum()]) / wt.sum()
        )
        # Subpixel PSF centroid in the ground-based band.
        from scipy.optimize import least_squares

        i, j = round(u), round(v)
        z = src[j - 5 : j + 6, i - 5 : i + 6]
        Y, X = np.mgrid[-5:6, -5:6]

        def residual(q):
            h, k, s, f, bg = q
            return (
                bg + f * np.exp(-((X - h) ** 2 + (Y - k) ** 2) / (2 * s * s)) - z
            ).ravel()

        q = least_squares(
            residual, [u - i, v - j, 1.6, peak, 0.001], loss="soft_l1", f_scale=0.02
        ).x
        if not 1 < q[2] < 3 or np.std(residual(q)) > peak * 0.15:
            continue
        pred = cv2.perspectiveTransform(np.array([[[i + q[0], j + q[1]]]]), matrix)[
            0, 0
        ]
        if np.linalg.norm(pos - pred) < 6:
            rows.append([*pred, *(pos - pred)])
    rows = np.array(rows)
    train = np.arange(len(rows)) % 4 != 0
    offset = np.median(rows[train, 2:], axis=0)
    delta = rows[~train, 2:] - offset
    print(
        "stars, correction, holdout, median residual, systematic",
        len(rows),
        offset,
        len(delta),
        np.median(np.linalg.norm(delta, axis=1)),
        np.median(delta, axis=0),
        flush=True,
    )
    np.save("cache/centroids.npy", rows)
    return np.array([[1, 0, offset[0]], [0, 1, offset[1]], [0, 0, 1]]) @ matrix


def void(matrix):
    g = cv2.GaussianBlur(np.load(cache / "g.npy"), (7, 7), 0.86)
    # Global soft black point only. No spatial masking.
    u = (g - 0.006) * 90
    level = 0.5 * (u + np.sqrt(u * u + 0.085))
    tone = 0.009 + 0.99 * np.arcsinh(level * 0.56) / np.arcsinh(40)
    a = cv2.warpPerspective(
        tone, matrix, (W, H), flags=cv2.INTER_CUBIC, borderValue=float("nan")
    )
    assert np.isfinite(a).all()
    return np.clip(a * 255 + 0.5, 0, 255).astype("uint8")


def blur(a, s):
    return cv2.GaussianBlur(a, (0, 0), s)


def color_field(matrix):
    # Project directly onto an eighth-scale Webb grid near DECam sampling.
    # Include the final translation measured on shared stars.
    origin = np.array([[1, 0, -x], [0, -1, t - 1], [0, 0, 1.0]])
    correction = matrix @ np.linalg.inv(origin @ grid["matrices"]["g"])
    scale = np.array([[1 / 8, 0, -3.5 / 8], [0, 1 / 8, -3.5 / 8], [0, 0, 1.0]])

    def project(b):
        m = scale @ correction @ origin @ grid["matrices"][b]
        a = cv2.warpPerspective(
            np.load(cache / (b + ".npy")),
            m,
            (W // 8, H // 8),
            flags=cv2.INTER_CUBIC,
            borderValue=float("nan"),
        )
        assert np.isfinite(a).all()
        return a

    g, r, i = [project(b) / k for b, k in zip("gri", [0.003, 0.006, 0.012])]
    bands = np.stack([g, r, i], 2)
    bg = blur(np.minimum(bands, 6), 4)
    signal = blur(bands, 0.65)
    lum = signal @ np.float32([0.17, 0.37, 0.46])
    sky = bg @ np.float32([0.17, 0.37, 0.46])
    obs = np.maximum(lum - sky, 0)
    # Damped Richardson-Lucy restoration on luminance, with a Gaussian
    # seeing model. Estimate colour on a wider scale to avoid fringes.
    p = obs.copy()
    for _ in range(14):
        p *= blur((obs + 0.45) / (blur(p, 1.65) + 0.45), 1.65)
    tone = (
        10 + np.maximum(sky, 0) * 1.65 + np.arcsinh(np.maximum(p - 1.12, 0) / 2.8) * 30
    )
    color = blur(np.maximum(signal - bg, 0), 1.65)
    ratio = np.log(color + 2)
    hue = np.clip((ratio[:, :, 2] - ratio[:, :, 0] - 0.7) * 0.115, -0.27, 0.29)
    bgr = np.stack([1 - hue, 1 - 0.22 * abs(hue), 1 + hue], 2)
    return np.clip(bgr * tone[:, :, None], 0, 255).astype("uint8")


def comparison(img, matrix):
    a = color_field(matrix)
    out = cv2.resize(a, (W // 4, H // 4), interpolation=cv2.INTER_LANCZOS4)
    assert cv2.imwrite(str(web / "gri-2794.webp"), out, [cv2.IMWRITE_WEBP_QUALITY, 98])
    b = cv2.resize(img, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
    assert cv2.imwrite(
        str(web / "gri-webb.webp"), np.hstack([a, b]), [cv2.IMWRITE_WEBP_QUALITY, 97]
    )
    # Check the rightmost fifth on the final optical export, including
    # colour weighting, restoration, resampling and WebP encoding.
    rows = np.load("cache/centroids.npy")
    frame = cv2.imread(str(web / "gri-2794.webp"), 0).astype(float)
    offsets = []
    for cx, cy, dx, dy in rows:
        if cx < W * 0.8:
            continue
        px, py = np.rint((np.array([cx, cy]) + 0.5) / 4 - 0.5).astype(int)
        patch = frame[py - 8 : py + 9, px - 8 : px + 9]
        yy, xx = np.mgrid[-8:9, -8:9]
        wt = np.maximum(patch - np.median(patch) - 12, 0) ** 2
        if wt.sum():
            offsets.append(
                [
                    4 * (px + (wt * xx).sum() / wt.sum()) + 1.5 - cx - dx,
                    4 * (py + (wt * yy).sum() / wt.sum()) + 1.5 - cy - dy,
                ]
            )
    print(
        "Right edge count, median offset and median separation (Webb pixels)",
        len(offsets),
        np.median(offsets, axis=0),
        np.median(np.linalg.norm(offsets, axis=1)),
    )


def pyramid(img, name):
    for width in [768, 1536, 2794, W]:
        label = "full" if width == W else width
        a = (
            img
            if width == W
            else cv2.resize(
                img, (width, round(H * width / W)), interpolation=cv2.INTER_AREA
            )
        )
        assert cv2.imwrite(
            str(web / f"{name}-{label}.webp"),
            a,
            [cv2.IMWRITE_WEBP_QUALITY, 90 if width == W else 95],
        )
    level = math.ceil(math.log2(W))
    for z in range(level, -1, -1):
        factor = 2 ** (level - z)
        w, h = math.ceil(W / factor), math.ceil(H / factor)
        a = img if z == level else cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
        folder = web / (name + "_files") / str(z)
        folder.mkdir(parents=True, exist_ok=True)
        for j in range(0, h, 512):
            for i in range(0, w, 512):
                tile = a[max(j - 1, 0) : j + 513, max(i - 1, 0) : i + 513]
                assert cv2.imwrite(
                    str(folder / f"{i//512}_{j//512}.webp"),
                    tile,
                    [cv2.IMWRITE_WEBP_QUALITY, 92],
                )
    (web / (name + ".dzi")).write_text(
        f'<Image xmlns="http://schemas.microsoft.com/deepzoom/2008" TileSize="512" Overlap="1" Format="webp"><Size Width="{W}" Height="{H}"/></Image>'
    )


def evidence():
    # Display stretches of registered single-filter science data, before color mixing.
    for band, knee, sky in [("200", 0.24, 0.065), ("360", 0.19, 0.04)]:
        a = np.load(cache / (band + "proof.npy"))
        light = np.arcsinh(np.maximum(a - sky, 0) / knee)
        assert cv2.imwrite(
            str(web / f"f{band}.webp"),
            np.clip(5 + light * 46, 0, 255).astype("uint8"),
            [cv2.IMWRITE_WEBP_QUALITY, 95],
        )
    assert cv2.imwrite(
        str(web / "comparison.webp"),
        cv2.imread(str(proof / "comparison.png")),
        [cv2.IMWRITE_WEBP_QUALITY, 96],
    )
    img = cv2.imread(str(master))
    poses = json.loads((web / "story.json").read_text(encoding="utf8"))["poses"]
    for i, idx in enumerate((2, 4, 6)):
        _, cx, cy, zoom = poses[idx]
        dx = round(W / zoom / 2)
        dy = round(dx * 0.56)
        tile = cv2.resize(
            img[cy - dy : cy + dy, cx - dx : cx + dx],
            (660, 370),
            interpolation=cv2.INTER_AREA,
        )
        assert cv2.imwrite(
            str(web / f"chapter-{i}.webp"), tile, [cv2.IMWRITE_WEBP_QUALITY, 94]
        )


def build():
    img = cv2.imread(str(master))
    assert img.shape == (H, W, 3)
    shutil.copyfile(master, web / master.name)
    for width in (7680, 1920):
        Image.open(master).resize(
            (width, round(H * width / W)), Image.Resampling.LANCZOS
        ).save(web / f"bhr-71-{width}.jpg", quality=96, subsampling=0, optimize=True)
    matrix = register(img)
    comparison(img, matrix)
    v = void(matrix)
    np.save("cache/void.npy", v)
    cv2.imwrite("proofs/void.png", v)
    for w, name in [(1397, "comparison"), (620, "pair")]:
        a, b = [
            cv2.resize(z, (w, round(w * H / W)), interpolation=cv2.INTER_AREA)
            for z in (v, img)
        ]
        cv2.imwrite(
            f"proofs/{name}.png", np.hstack([cv2.cvtColor(a, cv2.COLOR_GRAY2BGR), b])
        )
    for b in ["212", "480"]:
        a = np.load(cache / (b + "proof.npy"))
        lum = np.arcsinh(
            np.maximum(a - (1.52 if b == "212" else 0.04), 0)
            / (0.95 if b == "212" else 0.28)
        )
        cv2.imwrite(
            str(web / f"f{b}.webp"),
            np.clip(5 + lum * 46, 0, 255).astype("uint8"),
            [cv2.IMWRITE_WEBP_QUALITY, 95],
        )
    cv2.imwrite(
        str(web / "story-detail.webp"),
        img[800:6800, 3800:7800],
        [cv2.IMWRITE_WEBP_QUALITY, 96],
    )
    evidence()
    pyramid(v, "optical")
    pyramid(img, "jwst_ir")


if __name__ == "__main__":
    audit()
    build()
