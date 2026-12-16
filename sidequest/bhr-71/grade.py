"""Render review images and registered masters. All layer sampling uses the F200W grid."""

from register import cache, bands, plane, transform, warp, cv2, np, json, Path, wcs
from scipy.spatial import cKDTree

out = Path("proofs")
out.mkdir(exist_ok=True)


def readgrid():
    grid = json.loads((cache / "grid.json").read_text())
    return grid["crop"], {b: np.array(h) for b, h in grid["matrices"].items()}


def sample(b, H, x, y, width, height):
    if b == "200":
        a = plane(b)[y : y + height, x : x + width]
    else:
        a = warp(
            plane(b),
            np.array([[1, 0, -x], [0, 1, -y], [0, 0, 1]]) @ H[b],
            (width, height),
        )
    assert a.shape == (height, width) and np.isfinite(a).all(), (b, x, y)
    return a


def previews():
    (x, y, r, t), H = readgrid()
    for b in bands:
        target = cache / (b + "proof.npy")
        strips = []
        for j in range(y, t, 512):
            a = sample(b, H, x, j, r - x, min(512, t - j))
            strips.append(
                cv2.resize(
                    a, (a.shape[1] // 8, a.shape[0] // 8), interpolation=cv2.INTER_AREA
                )
            )
        img = np.vstack(strips)[::-1]
        np.save(target, img)
        print(b, np.percentile(img, [1, 10, 25, 50, 95, 99, 99.9, 99.99]), flush=True)


def save(name, a):
    assert cv2.imwrite(
        str(out / (name + ".png")),
        np.round(np.clip(a, 0, 1) * 255).astype("uint8")[:, :, ::-1],
    )


def color(rgb, knee, white, saturation):
    rgb = np.stack(rgb, axis=-1)
    lum = rgb @ np.array([0.27, 0.54, 0.19], dtype="f")
    tone = np.arcsinh(
        (lum + np.sqrt(lum**2 + (0.32 * knee) ** 2)) * 0.5 / knee
    ) / np.arcsinh(white / knee)
    chroma = (rgb - lum[:, :, None]) / (lum.clip(0)[:, :, None] + knee * 0.85)
    return 0.016 + tone[:, :, None] * (
        1
        + np.clip(chroma, -0.8, 1.4)
        * saturation
        * (1 - 0.86 * tone.clip(0, 1)[:, :, None] ** 2)
    )


def optical(g, r, i, z):
    g, r, i, z = [cv2.GaussianBlur(a, (5, 5), 0.7) for a in (g, r, i, z)]
    blue = (g - 0.003) * 6.4
    green = (r - 0.008) * 1.86
    red = 0.76 * (i - 0.020) + 0.24 * (z - 0.036) * 0.68
    return color([red, green, blue], 0.055, 2.9, 0.58)


def infrared(a, b, c, d):
    shock = np.maximum(b - 2.55, 0)
    shock = shock**2 / (shock + 3)
    red = 1.24 * (d - 0.058) + 0.14 * c + 0.21 * shock
    green = 0.99 * (c - 0.033) + 0.18 * d + 0.14 * shock
    blue = 0.78 * (a - 0.049) + 0.19 * c + 0.025 * shock
    return color([red, green, blue], 0.27, 55, 0.94)


def grade():
    data = [np.load(cache / (b + "proof.npy")) for b in bands]
    opt = optical(*data[:4])
    ir = infrared(*data[4:])
    save("optical", opt)
    save("webb", ir)
    pair = np.hstack([opt, np.zeros((len(opt), 8, 3)), ir])
    save("comparison", pair)
    save(
        "small",
        cv2.resize(
            pair,
            (1400, round(len(pair) * 1400 / pair.shape[1])),
            interpolation=cv2.INTER_AREA,
        ),
    )


def qa():
    (x, y, r, t), H = readgrid()
    pts = np.load(cache / "200stars.npy")
    good = (
        (pts[:, 0] > x + 150)
        & (pts[:, 0] < r - 150)
        & (pts[:, 1] > y + 150)
        & (pts[:, 1] < t - 150)
    )
    for b in bands:
        matches = np.load(cache / (b + "matched.npy"))
        good &= cKDTree(matches).query(pts[:, :2])[0] < 4
    candidates = pts[good, :2]
    print(len(candidates), "common stars")
    rows = []
    for u, v in [(0.1, 0.9), (0.9, 0.9), (0.1, 0.1), (0.9, 0.1), (0.5, 0.5), (-1, -1)]:
        if u < 0:
            center = wcs("200").all_world2pix([[180.402, -65.147]], 0)[0]
            size = 1152
        else:
            aim = np.array([x + (r - x) * u, y + (t - y) * v])
            center = candidates[np.argmin(np.linalg.norm(candidates - aim, axis=1))]
            size = 256
        print(center)
        tiles = []
        for b in bands:
            a = sample(b, H, *np.rint(center - size / 2).astype(int), size, size)[::-1]
            lo, hi = np.percentile(a, [8, 99.98])
            if u < 0:
                lo, hi = np.percentile(a, [20, 99.85])
            a = np.arcsinh(18 * (a - lo) / (hi - lo)) / np.arcsinh(18)
            tiles.append(
                cv2.resize(
                    a,
                    (384, 384),
                    interpolation=cv2.INTER_AREA if size > 384 else cv2.INTER_CUBIC,
                )
            )
        rows.append(np.hstack(tiles))
    sheet = np.vstack(rows)
    for name, img in [
        ("alignment", sheet),
        ("review", cv2.resize(sheet, (1280, 960), interpolation=cv2.INTER_AREA)),
    ]:
        cv2.imwrite(
            str(out / (name + ".png")), np.clip(img * 242 + 6, 0, 255).astype("uint8")
        )


def audit():
    (x, y, r, t), H = readgrid()
    counts = np.zeros((t - y, r - x), np.uint8)
    for b in bands[4:]:
        holes = np.load(cache / (b + "defects.npz"))
        mask = np.zeros(plane(b).shape, np.uint8)
        mask[holes["y"], holes["x"]] = 1
        shift = np.array([[1, 0, -x], [0, 1, -y], [0, 0, 1]])
        mapped = warp(mask, shift @ H[b], (r - x, t - y), cv2.INTER_NEAREST)
        counts += mapped
        print(b, "repaired nearest sample", int(mapped.sum()), mapped.mean())
    print(
        "number of filters repaired per sky pixel",
        np.bincount(counts.ravel(), minlength=5),
    )
    print("grid arcsec", wcs("200").proj_plane_pixel_scales()[0].to_value("arcsec"))


def render():
    """Write native 16-bit RGB masters in bounded-memory strips."""
    import zlib, struct

    folder = cache / "masters"
    folder.mkdir(exist_ok=True)
    web = Path("../../docs/deep-dives/assets/bhr-71")
    web.mkdir(parents=True, exist_ok=True)
    (x, y, r, t), H = readgrid()
    w, h = r - x, t - y

    def chunk(fp, tag, payload):
        fp.write(
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload))
        )

    for name, keys in [
        ("optical", "griz"),
        ("f200w", ["200"]),
        ("f360m", ["360"]),
        ("jwst_ir", bands[4:]),
    ]:
        path = folder / f"bhr71_{name}.png"
        thumb = np.empty((h // 4, w // 4, 3), np.uint8)
        with path.open("wb") as fp:
            fp.write(b"\x89PNG\r\n\x1a\n")
            chunk(fp, b"IHDR", struct.pack(">IIBBBBB", w, h, 16, 2, 0, 0, 0))
            chunk(fp, b"sRGB", b"\x00")
            enc = zlib.compressobj(3)
            for j in range(0, h, 128):
                n = min(h - j, 128)
                a = max(0, j - 24)
                end = min(h, j + n + 24)
                data = [sample(b, H, x, t - end, w, end - a)[::-1] for b in keys]
                if name == "optical":
                    # Match the 0.7 preview-pixel smoothing on the native grid.
                    img = optical(*[cv2.GaussianBlur(v, (35, 35), 5.55) for v in data])
                elif name == "jwst_ir":
                    # Suppress read noise in the line-sensitive channel before
                    # applying its threshold. Keep F200W at native sampling.
                    data[1] = cv2.GaussianBlur(data[1], (15, 15), 2.2)
                    img = infrared(*data)
                else:
                    cool = name == "f200w"
                    v = data[0] - (0.049 if cool else 0.033)
                    img = color(
                        [v * 0.85, v, v * 1.19] if cool else [v * 1.11, v, v * 0.87],
                        0.31 if cool else 0.205,
                        65,
                        0.88,
                    )
                img = img[j - a : j - a + n].clip(0, 1)
                thumb[j // 4 : (j + n) // 4] = np.rint(
                    cv2.resize(img, (w // 4, n // 4), interpolation=cv2.INTER_AREA)
                    * 255
                ).astype("uint8")
                raw = np.rint(img * 65535).astype(">u2").view("u1").reshape(n, -1)
                raw[:, 6:] = raw[:, 6:] - raw[:, :-6]
                payload = enc.compress(
                    np.column_stack([np.ones(n, np.uint8), raw]).tobytes()
                )
                if payload:
                    chunk(fp, b"IDAT", payload)
            chunk(fp, b"IDAT", enc.flush())
            chunk(fp, b"IEND", b"")
        np.save(cache / (name + "-video.npy"), thumb)
        for width in [768, 1536, w // 4]:
            image = cv2.resize(
                thumb, (width, round(h * width / w)), interpolation=cv2.INTER_AREA
            )
            assert cv2.imwrite(
                str(web / f"{name}-{width}.webp"),
                image[:, :, ::-1],
                [cv2.IMWRITE_WEBP_QUALITY, 94],
            )
        print(path, path.stat().st_size, flush=True)


if __name__ == "__main__":
    import sys

    if "--render" in sys.argv:
        render()
        sys.exit()
    audit()
    previews()
    grade()
    qa()
