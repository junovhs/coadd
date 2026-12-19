from common import *


# Tie bright DSS objects to HST instead of the far denser IR catalog.
def plate(band):
    path = out / "cache" / ("DSS2" + band + ".fits")
    a = fits.getdata(path).astype("f")
    w = WCS(fits.getheader(path))
    h = cv2.GaussianBlur(a, (5, 5), 0.85) - cv2.GaussianBlur(a, (25, 25), 4)
    y, x = np.where((h == cv2.dilate(h, np.ones((7, 7), "uint8"))) & (h > 3 * mad(h)))
    keep = (y > 5) & (y < len(a) - 6) & (x > 5) & (x < len(a) - 6)
    y, x = y[keep], x[keep]
    v, u = np.mgrid[-4:5, -4:5]
    s = h[y[:, None, None] + v, x[:, None, None] + u].clip(0)

    def centroid(d):
        return (s * d).sum((1, 2)) / s.sum((1, 2))

    xy = grid.all_world2pix(
        w.all_pix2world(np.c_[x + centroid(u), y + centroid(v)], 0), 0
    )
    ref = np.concatenate([np.load(out / f"stars{k}.npy") for k in (7, 8, 9)])
    ref = ref[(ref[:, 3] > 3) & (ref[:, 3] < 80) & (ref[:, 5] > 4), :2]
    d, j = cKDTree(ref).query(xy)
    A = np.eye(2, 3)
    for r in [43, 32, 24, 19]:
        d, j = cKDTree(ref).query(transform(xy, A))
        ok = d < r
        A[:, 2] = np.median((ref[j] - xy)[ok], axis=0)
        print(band, len(xy), len(ref), ok.sum(), A[:, 2], np.median(d[ok]))
    assert ok.sum() >= 8
    residual = np.linalg.norm((ref[j] - transform(xy, A))[ok], axis=1)
    json.dump(
        dict(
            file=path.name,
            n=int(ok.sum()),
            median_px=float(np.median(residual)),
            affine=A.tolist(),
        ),
        open(out / ("fit" + band + ".json"), "w"),
    )
    z = warp(a, w, A)
    z[~np.isfinite(read("162"))] = np.nan
    save("DSS2" + band, z, "density")


for b in "RI":
    plate(b)
