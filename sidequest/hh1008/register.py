from common import *


def align(k):
    f = files[k]
    path = out / "cache" / f
    with fits.open(path) as h:
        a = h[1].data.astype("f")
        assert h[1].header["BITPIX"] == -32
        a[h["WHT"].data <= 0] = np.nan
        w = WCS(h[1].header).celestial
        print(f, np.isfinite(a).mean())
        s = measure(a, k)
        xy = grid.all_world2pix(w.all_pix2world(s[:, :2], 0), 0)
        m = (
            (s[:, 4] > 22)
            & (s[:, 3] < [700, 1000, 140, 450, 24, 24, 24, 24, 24, 24][k])
            & (s[:, 5] < 12)
        )
        if k >= 4:
            m = (s[:, 4] > 13) & (s[:, 3] < 25) & (s[:, 5] > 4.3) & (s[:, 5] < 10)
        if k == 0:
            A = np.eye(2, 3)
            matches = np.zeros((0, 5))
        else:
            ref = np.load(out / "stars0.npy")
            if k >= 4:
                ref[:, 6] = (ref[:, 3] < 3500) & (ref[:, 4] > 18)
            A, matches = lock(xy[m], ref[ref[:, 6] > 0, :2])
        tab = np.c_[transform(xy, A), s[:, 2:], m]
        np.save(out / f"stars{k}", tab)
        np.savetxt(
            out / f"lock{k}.csv",
            matches,
            delimiter=",",
            header="x,y,reference_x,reference_y,residual_px",
            fmt="%.6f",
        )
        print(k, A, len(matches), np.median(matches[:, -1]))
        with open(out / f"fit{k}.json", "w") as fp:
            json.dump(
                dict(
                    file=f,
                    affine=A.tolist(),
                    native_fraction=float(np.isfinite(a).mean()),
                    n=len(matches),
                    median_px=float(np.median(matches[:, -1])) if k else 0,
                ),
                fp,
            )
        return warp(a, w, A)


for k in range(4):
    save(names[k], align(k), FILTER=names[k], PID=5408)
for k, n in [(4, "2006"), (7, "2015")]:
    a = np.zeros((H, W), "f")
    cnt = np.zeros_like(a)
    for i in range(k, k + 3):
        b = align(i)
        valid = np.isfinite(b)
        cnt += valid
        a += np.nan_to_num(b)
    save(n, a / cnt, "electron/s", FILTER="F658N", PID=10475 if k == 4 else 13791)
