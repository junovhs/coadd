"""Render review images and registered masters. All layer sampling uses the F200W grid."""

from register import cache, bands, plane, transform, warp, cv2, np, json, Path, wcs
from scipy.spatial import cKDTree

out = Path("proofs")
out.mkdir(exist_ok=True)


def readgrid():
    grid = json.loads((cache / "grid.json").read_text())
    return grid["crop"], {b: np.array(h) for b, h in grid["matrices"].items()}


def layer(b):
    """Cleaned plane when denoise() has run, else the registered input."""
    path = cache / (b + ".clean.npy")
    return np.load(path, mmap_mode="r") if path.exists() else plane(b)


def denoise():
    """SNR-adaptive smoothing of faint signal in each Webb band.

    The i2d mosaics keep short, row-correlated 1/f readout noise: row offsets
    coherent over ~50-300 pixels, finer than destripe() can follow. First,
    estimate them as a running median along each row of a vertical high-pass,
    with stars and nebula masked, and subtract. Then blend faint pixels toward
    a lightly smoothed copy. The blend depends on local signal over pixel
    noise, so stars and bright nebula keep native detail.
    """
    from scipy.ndimage import median_filter

    for b in bands[4:]:
        data = np.array(plane(b), dtype="f")
        finite = np.isfinite(data)
        filled = np.where(finite, data, 0).astype("f")
        hp = filled - cv2.GaussianBlur(filled, (0, 0), 2)
        noise = 1.4826 * np.median(np.abs(hp[finite][::23])) * 1.25
        del hp
        s = 1 if b in ("360", "480") else 2
        level = cv2.GaussianBlur(filled, (0, 0), 3 * s)
        bright = (level - np.median(level[finite][::23])) > 1.5 * noise
        bright = cv2.dilate(bright.astype("uint8"), np.ones((7 * s, 7 * s), np.uint8)) > 0
        bright |= ~finite
        vert = filled - cv2.GaussianBlur(filled, (1, 0), sigmaX=0.3, sigmaY=4 * s)
        vert[bright | (np.abs(vert) > 3 * noise)] = 0
        stripe = np.empty_like(vert)
        for j in range(0, len(vert), 1024):
            stripe[j : j + 1024] = median_filter(vert[j : j + 1024], size=(1, 80 * s + 1), mode="nearest")
        del vert
        stripe = cv2.GaussianBlur(stripe, (0, 0), sigmaX=8 * s, sigmaY=0.3)
        filled -= stripe
        print(b, "row pattern rms", float(stripe[finite].std()), "masked", float(bright.mean()), flush=True)
        del stripe, bright
        smooth = cv2.GaussianBlur(filled, (0, 0), sigmaX=0.8 * s, sigmaY=1.2 * s)
        level = cv2.GaussianBlur(filled, (0, 0), 1.6 * s)
        z = np.clip(level / (8 * noise), 0, 1) ** 1.5
        out = z * filled + (1 - z) * smooth
        out[~finite] = np.nan
        np.save(cache / (b + ".clean.npy"), out)
        print(b, "denoise noise", noise, "kept fraction", float(z.mean()), flush=True)


def despike():
    """Fill single-filter spikes: cosmic rays and hot pixels the isolated-pixel
    filter missed. A candidate is a local maximum above 40 sigma in one of
    F200W/F360M/F480M whose signal-to-noise is under 2% of that in both other
    bands within 3 pixels. Real sources appear in all three. Each is mapped to
    its band's native grid; pixels above the local sky + 5 sigma, connected to
    it, are filled with the surrounding median. Logged to cache/lone.json.
    """
    (x, y, r, t), H = readgrid()
    w, h = r - x, t - y
    trio = ["200", "360", "480"]
    S = {b: sample(b, H, x, y, w, h) for b in trio}
    k = np.ones((7, 7), np.uint8)
    nz = {b: 1.4826 * np.median(np.abs(S[b][::31, ::31] - np.median(S[b][::31, ::31]))) for b in trio}
    found = []
    for b in trio:
        a = S[b]
        peak = (a == cv2.dilate(a, k)) & (a > 40 * nz[b])
        rel = np.maximum(*[cv2.dilate(S[o], k) / nz[o] for o in trio if o != b])
        for yy, xx in zip(*np.nonzero(peak & (rel < 0.02 * a / nz[b]))):
            found.append([b, int(xx), int(yy), float(a[yy, xx])])
    del S
    for b in trio:
        data = np.load(cache / (b + ".clean.npy"))
        inv = np.linalg.inv(np.array(H[b]))
        R = 8 if b in ("360", "480") else 12
        noise = nz[b]
        filled = 0
        for band, xx, yy, _ in found:
            if band != b:
                continue
            u, v = transform([[xx + x, yy + y]], inv)[0]
            cx, cy = int(round(u)), int(round(v))
            y0, x0 = max(0, cy - R), max(0, cx - R)
            win = data[y0 : cy + R + 1, x0 : cx + R + 1]
            yy_, xx_ = np.mgrid[y0 : y0 + win.shape[0], x0 : x0 + win.shape[1]]
            ring = (np.hypot(yy_ - cy, xx_ - cx) > R - 3) & np.isfinite(win)
            sky = np.median(win[ring])
            hot = (np.nan_to_num(win, nan=sky) > sky + 5 * noise).astype(np.uint8)
            n, lab = cv2.connectedComponents(hot)
            core = lab[min(cy - y0, win.shape[0] - 1), min(cx - x0, win.shape[1] - 1)]
            if core == 0:
                continue
            mask = cv2.dilate((lab == core).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
            win[mask] = sky
            filled += int(mask.sum())
        np.save(cache / (b + ".clean.npy"), data)
        print(b, "despiked", sum(f[0] == b for f in found), "spikes,", filled, "pixels", flush=True)
    (cache / "lone.json").write_text(json.dumps(found))


def sample(b, H, x, y, width, height):
    if b == "200":
        a = layer(b)[y : y + height, x : x + width]
    else:
        a = warp(
            layer(b),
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


def color(rgb, knee, white, saturation, soft=None):
    """Tone from rgb. Chroma from `soft` (a blurred copy) when given, so
    per-filter PSF differences do not turn into colored speckle."""
    rgb = np.stack(rgb, axis=-1)
    weights = np.array([0.27, 0.54, 0.19], dtype="f")
    lum = rgb @ weights
    tone = np.arcsinh(
        (lum + np.sqrt(lum**2 + (0.32 * knee) ** 2)) * 0.5 / knee
    ) / np.arcsinh(white / knee)
    ref = rgb if soft is None else np.stack(soft, axis=-1)
    rlum = lum if soft is None else ref @ weights
    chroma = (ref - rlum[:, :, None]) / (rlum.clip(0)[:, :, None] + knee * 0.85)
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


def mix(a, b, c, d):
    """Linear red, green, blue planes of the Webb composite."""
    shock = np.maximum(b - 2.55, 0)
    shock = shock**2 / (shock + 3)
    red = 1.24 * (d - 0.058) + 0.14 * c + 0.21 * shock
    green = 0.99 * (c - 0.033) + 0.18 * d + 0.14 * shock
    blue = 0.78 * (a - 0.049) + 0.19 * c + 0.025 * shock
    return [red, green, blue]


CHROMA_SIGMA = 14  # native F200W pixels, ~0.44 arcsec


def infrared(a, b, c, d, chroma_sigma=0):
    rgb = mix(a, b, c, d)
    soft = None
    if chroma_sigma:
        soft = [cv2.GaussianBlur(v, (0, 0), chroma_sigma) for v in rgb]
    return color(rgb, 0.27, 55, 0.94, soft)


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
                a = max(0, j - 48)
                end = min(h, j + n + 48)
                data = [sample(b, H, x, t - end, w, end - a)[::-1] for b in keys]
                if name == "optical":
                    # Match the 0.7 preview-pixel smoothing on the native grid.
                    img = optical(*[cv2.GaussianBlur(v, (35, 35), 5.55) for v in data])
                elif name == "jwst_ir":
                    # Suppress read noise in the line-sensitive channel before
                    # applying its threshold. Keep F200W at native sampling.
                    data[1] = cv2.GaussianBlur(data[1], (15, 15), 2.2)
                    img = infrared(*data, chroma_sigma=CHROMA_SIGMA)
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


STUDIO = Path("../.work/studio/bhr-71")
STUDIO_SCALE = 1 / 55  # grade.py white point -> Studio level 1


def studio():
    """Write a coadd Studio folder: drag it onto Studio to grade.

    observation.f32 holds a 1/4-scale preview with four float32 channels per
    pixel (red, green, blue, luminance), top row first. The color channels are
    the Webb composite mixes, lightly blurred so color varies at ~0.4 arcsec.
    native-vis.f32 holds full-resolution luminance on the F200W grid; Studio
    takes brightness from it and color from the preview for native export.
    """
    STUDIO.mkdir(parents=True, exist_ok=True)
    (x, y, r, t), H = readgrid()
    w, h = r - x, t - y
    pw, ph = w // 4, h // 4
    preview = np.zeros((ph, pw, 4), "<f4")
    weights = np.array([0.27, 0.54, 0.19], dtype="f")
    with (STUDIO / "native-vis.f32").open("wb") as fp:
        for j in range(0, h, 128):
            n = min(h - j, 128)
            a = max(0, j - 48)
            end = min(h, j + n + 48)
            data = [sample(b, H, x, t - end, w, end - a)[::-1] for b in bands[4:]]
            data[1] = cv2.GaussianBlur(data[1], (15, 15), 2.2)
            rgb = [v * STUDIO_SCALE for v in mix(*data)]
            soft = [cv2.GaussianBlur(v, (0, 0), CHROMA_SIGMA) for v in rgb]
            lum = np.stack(rgb, -1) @ weights
            lum[j - a : j - a + n].astype("<f4").tofile(fp)
            rows = slice(j // 4, (j + n) // 4)
            for c, v in enumerate(soft + [lum]):
                v = v[j - a : j - a + (n // 4) * 4]
                preview[rows, :, c] = cv2.resize(v, (pw, n // 4), interpolation=cv2.INTER_AREA)
            print("studio", j, flush=True)
    preview.tofile(STUDIO / "observation.f32")
    # Defects were repaired before registration, so the native repair list
    # Studio reads in cleanup mode is empty.
    (STUDIO / "native-repair.bin").write_bytes(b"")
    noise = 1.4826 * np.median(np.abs(preview[..., 3] - np.median(preview[..., 3])))
    meta = {
        "slug": "bhr-71",
        "target": "BHR 71",
        "subtitle": "Musca · 5.82′ × 5.00′ · Webb NIRCam 2.0–4.8 µm",
        "width": pw,
        "height": ph,
        "parent_pixels": [w, h],
        "luminanceLayer": 3,
        "skyStep": float(round(noise, 6)),
        "balancedDetail": 86,
        "note": "Webb program 5552 obs 6 · F200W grid 0.031″/px",
        "source": "https://www.stsci.edu/jwst-program-info/download/jwst/pdf/5552/",
        "reference": "https://doi.org/10.3847/1538-4357/aaef87",
        "referenceLabel": "Tobin et al. (2019)",
        "layers": [
            {"filter": "F480M", "label": "4.8 µm + H₂ knots · red", "color": "#ef9990"},
            {"filter": "F360M", "label": "3.6 µm · green", "color": "#97c8a1"},
            {"filter": "F200W", "label": "2.0 µm · blue", "color": "#91b6ec"},
            {"filter": "Luminance", "label": "native detail", "color": "#d9dce3"},
        ],
    }
    (STUDIO / "observation.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    (STUDIO / "README.txt").write_text(Path("STUDIO_PACK.txt").read_text())
    for grade in Path("grades").glob("*.grade.json"):
        (STUDIO / grade.name).write_text(grade.read_text())
    print("studio pack", STUDIO.resolve(), pw, ph, w, h, flush=True)


if __name__ == "__main__":
    import sys

    if "--denoise" in sys.argv:
        denoise()
        sys.exit()
    if "--despike" in sys.argv:
        despike()
        sys.exit()
    if "--studio" in sys.argv:
        studio()
        sys.exit()
    if "--render" in sys.argv:
        render()
        sys.exit()
    audit()
    previews()
    grade()
    qa()
