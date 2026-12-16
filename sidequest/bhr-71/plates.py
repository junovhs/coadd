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
    v = void(register(img))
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
