from common import *


def pair(k, label):
    a, b = [read(n) for n in names[k : k + 2]]
    s, t = [np.load(out / f"stars{i}.npy") for i in (k, k + 1)]
    d, j = cKDTree(t[:, :2]).query(s[:, :2])
    use = (
        (s[:, 6] > 0)
        & (t[j, 6] > 0)
        & (d < 0.6)
        & (s[:, 4] > 40)
        & (t[j, 4] > 40)
        & (cKDTree(s[:, :2]).query(s[:, :2], k=2)[0][:, 1] > 42)
    )
    p = s[use, :2]
    q = t[j[use], :2]
    y, x = np.mgrid[-20:21, -20:21]
    r = np.hypot(y, x)

    def stamps(img, xy):
        X, Y = xy.T
        u = (X[:, None, None] + x).reshape(-1, 41).astype("f")
        v = (Y[:, None, None] + y).reshape(-1, 41).astype("f")
        z = np.concatenate(
            [
                cv2.remap(img, uu, vv, cv2.INTER_CUBIC)
                for uu, vv in zip(np.array_split(u, 10), np.array_split(v, 10))
            ]
        ).reshape(-1, 41, 41)
        z -= np.median(z[:, r > 16], axis=1)[:, None, None]
        flux = z[:, r < (7 if not k else 12)].sum(1)
        return z / flux[:, None, None], flux

    src = a.astype("f")
    za, fa = stamps(src, p)
    src = b.astype("f")
    zb, fb = stamps(src, q)
    v = fb / fa
    m = np.isfinite(za + zb).all((1, 2)) & (v > 0.4) & (v < 1.6) & (fa > 0)
    m &= abs(v - np.median(v[m])) < 3 * mad(v[m])
    factor = float(np.median(v[m]))
    print(label, factor, m.sum(), mad(v[m]))
    np.savetxt(
        out / (label + "-ratios.csv"),
        np.c_[p[m], v[m]],
        header="x,y,narrow_over_continuum",
        delimiter=",",
    )

    def kernel(z):
        h = np.median(z[m], axis=0).clip(0) * np.clip((19 - r) / 4, 0, 1)
        return (h / h.sum()).astype("f")

    ka, kb = kernel(za), kernel(zb)
    np.savez(out / (label + "-psfs"), continuum=ka, narrow=kb)

    def smooth(img, kern):
        z = img.astype("f")
        mask = np.isfinite(z).astype("f")
        w = cv2.filter2D(mask, -1, kern[::-1, ::-1])
        z = cv2.filter2D(np.nan_to_num(z), -1, kern[::-1, ::-1])
        w[w < 0.995] = np.nan
        return z / w

    sub = smooth(b, ka) - factor * smooth(a, kb)
    save(
        label,
        sub,
        CONTSCL=factor,
        SCATMAD=float(mad(v[m])),
        NSTAR=int(m.sum()),
        NARROW=names[k + 1],
        CONT=names[k],
        PSFMATCH="cross convolution",
    )
    print(np.nanpercentile(sub[::9, ::9], [0.1, 1, 10, 50, 90, 99, 99.9]))


pair(0, "FeII")
pair(2, "H2")
