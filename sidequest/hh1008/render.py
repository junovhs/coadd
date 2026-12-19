from common import *
import sys


def color(a, b, c, d):
    # Global four-band display mapping in MJy/sr. Missing samples contribute zero.
    valid = np.stack([np.isfinite(i) for i in (a, b, c, d)])
    a, b, c, d = [np.nan_to_num(i) for i in (a, b, c, d)]
    sw = (a - 1.08).clip(0)
    fe = (b - 1.49).clip(0)
    lw = (c - 2.05).clip(0)
    mol = (d - 1.58).clip(0)

    # suppress diffuse noise at constant angular scale but preserve stellar peaks
    def blend(x):
        g = cv2.GaussianBlur(x, (7, 7), 1.12)
        return g + (x - g) * np.minimum(g * 0.21 + 0.14, 1)

    sw, fe, lw, mol = [blend(z) * m for z, m in zip([sw, fe, lw, mol], valid)]
    red = 0.055 * sw + 0.67 * lw + 1.00 * mol
    green = 0.18 * sw + 0.78 * fe + 0.54 * lw + 0.13 * mol
    blue = 1.65 * sw + 0.80 * fe + 0.078 * lw + 0.035 * mol
    rgb = np.stack([red, green, blue], -1)
    peak = rgb.max(2)
    # Smooth shoulder and increasing desaturation in bright cores
    t = np.arcsinh(peak / 4.7)
    v = 1 - np.exp(-0.63 * t)
    white = 1 - np.exp(-0.043 * t**2)
    rgb = rgb / np.maximum(peak[:, :, None], 0.0001)
    rgb += (1 - rgb) * white[:, :, None]
    return rgb * v[:, :, None], valid


def oriented(k):
    # Resample from SCI only once onto the native F162M pixel lattice.
    with fits.open(out / "cache" / files[k]) as h:
        a = h[1].data.astype("f")
        a[h["WHT"].data <= 0] = np.nan
        if k == 0:
            return a[::-1]
        w = WCS(h[1].header)
    ref = WCS(fits.getheader(out / "cache" / files[0], 1))
    y, x = np.mgrid[0:4732:17j, 0:11437:33j].reshape(2, -1)
    u = grid.all_world2pix(ref.all_pix2world(np.c_[x, y], 0), 0)
    A = np.array(json.load(open(out / f"fit{k}.json"))["affine"])
    xy = (u - A[:, 2]) @ np.linalg.inv(A[:, :2]).T
    uv = w.all_world2pix(grid.all_pix2world(xy, 0), 0)
    T = np.c_[x, y, x * 0 + 1]
    c = np.linalg.lstsq(T, uv, rcond=None)[0]
    assert abs(T @ c - uv).max() < 0.01
    return cv2.warpAffine(
        a,
        c.T,
        (11437, 4732),
        flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=float("nan"),
    )[::-1]


if __name__ == "__main__":
    small = False
    imgs = [oriented(k) for k in range(4)]
    h, w = imgs[0].shape
    master = np.empty((h, w, 3), "uint16")
    mask = np.zeros((h, w), "uint8")
    for j in range(0, h, 200):
        i = max(0, j - 5)
        rgb, good = color(*[a[i : j + 205] for a in imgs])
        master[j : j + 200] = np.rint(rgb[j - i : j - i + 200, :, ::-1] * 65535).astype(
            "uint16"
        )
        mask[j : j + 200] = sum(
            2**k * g[j - i : j - i + 200] for k, g in enumerate(good)
        )
    if small:
        cv2.imwrite("/tmp/color.png", (master[::2, ::2] // 256).astype("uint8"))
    else:
        print(np.bincount(mask.ravel()), master.max())
        cv2.imwrite("out/master.png", master, [cv2.IMWRITE_PNG_COMPRESSION, 2])
        cv2.imwrite("out/coverage.png", mask)
        crop = master[200:4520, 3010:10690]
        print("crop", np.bincount(mask[200:4520, 3010:10690].ravel()))
        for label, img in [
            ("8K", crop),
            ("4K", cv2.resize(crop, (3840, 2160), interpolation=cv2.INTER_AREA)),
        ]:
            cv2.imwrite("out/" + label + ".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 2])
            cv2.imwrite(
                "out/" + label + ".jpg",
                (img // 256).astype("uint8"),
                [cv2.IMWRITE_JPEG_QUALITY, 97],
            )
