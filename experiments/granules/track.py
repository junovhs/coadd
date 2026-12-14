"""Run after fetch.py with numpy, scipy, astropy, opencv-python, scikit-image and ffmpeg."""

from pathlib import Path
import numpy as np, cv2 as cv, json, subprocess, datetime as dt
from astropy.io import fits
from astropy.coordinates import get_sun
from astropy.time import Time
from skimage.segmentation import watershed
from scipy.ndimage import find_objects

cv.setNumThreads(2)
out = Path("delivery")
out.mkdir(exist_ok=True)
files = sorted(Path("raw").glob("*.fits"))
assert len(files) == 322
km = float(
    get_sun(Time("2007-02-19T19:15:00")).distance.km * np.deg2rad(0.05448 / 3600)
)


def blur(a, s):
    return cv.GaussianBlur(a, (0, 0), s)


def segment(x):
    z = blur(x, 3.1)
    peaks = (z == cv.dilate(z, np.ones((13, 13), np.uint8))) & (z > 0.985)
    lab = watershed(-z, cv.connectedComponents(peaks.astype("uint8"))[1])

    # Suppress shallow internal ridges by joining basins at high saddles.
    def edges(l):
        for a, b, v, w in [
            (l[:-1], l[1:], z[:-1], z[1:]),
            (l[:, :-1], l[:, 1:], z[:, :-1], z[:, 1:]),
        ]:
            m = a != b
            yield np.stack([a[m], b[m], np.minimum(v[m], w[m])], 1)

    e = np.vstack(list(edges(lab)))
    parent = np.arange(lab.max() + 1)
    peak = np.r_[0, z[peaks]]
    # Use actual label indices, independent of connected component ordering.
    peak[lab[peaks]] = z[peaks]
    for i in np.argsort(-e[:, 2]):
        a, b, h = e[i]
        a, b = parent[int(a)], parent[int(b)]
        if a != b and min(peak[a], peak[b]) - h < 0.052:
            if peak[a] > peak[b]:
                a, b = b, a
            parent[parent == a] = b
    l = (
        np.unique(parent[lab], return_inverse=True)[1].reshape(z.shape).astype("int32")
        + 1
    )
    pairs, c = np.unique(
        np.sort(np.vstack(list(edges(l)))[:, :2].astype(int), axis=1),
        axis=0,
        return_counts=True,
    )
    n = np.bincount(pairs[c >= 5].flatten(), minlength=l.max() + 1)
    rows = [None]
    for i, (ys, xs) in enumerate(find_objects(l), 1):
        m = l[ys, xs] == i
        y, xp = np.where(m)
        rows.append(
            [
                xp.mean() + xs.start,
                y.mean() + ys.start,
                len(y),
                n[i],
                (z[ys, xs][m] > 1).sum(),
                z[ys, xs][m].max(),
            ]
        )
    return l, np.array([[0] * 6] + rows[1:])


if not Path("cache.npz").exists():
    images = []
    labels = []
    stats = []
    meta = []
    shift = np.zeros(2)
    for p, q in zip(files[::2], files[1::2]):
        x, h = fits.getdata(p, header=True)
        ca = fits.getheader(q)
        assert h["WAVEID"] == 3 and ca["WAVEID"] == 2 and h["CDELT1"] == 0.05448
        x = x.astype("f")
        x[:, 0] = x[:, 1]
        x[:, -1] = x[:, -2]
        mean = float(x[6:-6, 6:-6].mean())
        x /= mean
        ref = blur(x, 1.2) - blur(x, 8)
        if images:
            _, warp = cv.findTransformECC(
                prev,
                ref,
                np.eye(2, 3, dtype="f"),
                cv.MOTION_TRANSLATION,
                (3, 30, 0.001),
            )
            shift += warp[:, 2]
        prev = ref
        im = cv.warpAffine(
            x,
            np.float32([[1, 0, -shift[0]], [0, 1, -shift[1]]]),
            (512, 512),
            flags=cv.INTER_CUBIC,
            borderMode=cv.BORDER_REFLECT,
        )
        l, r = segment(im)
        images.append(im)
        labels.append(l)
        stats.append(r)
        meta.append(
            dict(
                utc=h["DATE_OBS"] + "Z",
                file=p.name,
                ca_file=q.name,
                ca_utc=ca["DATE_OBS"] + "Z",
                subtract_xy=shift.tolist(),
                mean_dn=mean,
            )
        )
    np.savez(
        "cache.npz",
        im=images,
        l=np.array(labels, "uint16"),
        r=np.array(stats, dtype=object),
        meta=meta,
    )
data = np.load("cache.npz", allow_pickle=True)
im, L, R, M = [data[k] for k in ["im", "l", "r", "meta"]]
print(km, np.ptp([m["subtract_xy"] for m in M], axis=0), len(R[0]))
O = []
for a, b, r, s in zip(L, L[1:], R, R[1:]):
    O.append(
        np.bincount(
            a.astype(int).ravel() * len(s) + b.ravel(), minlength=len(r) * len(s)
        ).reshape(len(r), -1)
    )


def follow(t, i, k):
    ids = [i]
    for j in range(t, k, 1 if k > t else -1):
        o = O[j] if k > t else O[j - 1].T
        b = o[i].argmax()
        if (
            o[:, b].argmax() != i
            or o[i, b] < 0.52 * o[i].sum()
            or o[i, b] < 0.52 * o[:, b].sum()
        ):
            break
        ids.append(b)
        i = b
    return ids


def history(t, i):
    ids = follow(t, i, max(0, t - 48))[::-1]
    return np.array([R[j][a] for j, a in enumerate(ids, t + 1 - len(ids))])


spl = []
die = []
for t in range(20, len(O) - 12):
    for i, (x, y, a, n, bright, peak) in enumerate(R[t]):
        if min(x, y, 512 - x, 512 - y) < 48:
            continue
        o = O[t][i]
        if a > 1250:
            b, c = o.argsort()[-2:]
            if (
                o[b] < 0.22 * a
                or o[b] + o[c] < 0.8 * a
                or min(o[b] / O[t][:, b].sum(), o[c] / O[t][:, c].sum()) < 0.65
            ):
                continue
            f, g = [follow(t + 1, j, t + 13) for j in (b, c)]
            if min(len(f), len(g)) < 8:
                continue
            h = history(t, i)
            if len(h) < 16:
                continue
            spl.append((t, i, h, f, g))
        if (
            a < 1350
            and (o.max() < 0.55 * a or O[t][:, o.argmax()].argmax() != i)
            and peak < 1.09
        ):
            h = history(t, i)
            if (
                len(h) < 13
                or np.median(h[:6, 2]) < a * 1.1
                or np.median(h[:6, 4]) < bright + 40
            ):
                continue
            die.append((t, i, h))
print("events", len(spl), len(die))
pairs = []
for t, i, h, f, g in spl:
    for u, j, d in die:
        dist = np.linalg.norm(h[-1, :2] - d[-1, :2])
        if dist > 155 or abs(u - t) > 26:
            continue
        for start in range(max(t - len(h) + 1, u - len(d) + 1), min(t, u) - 9):
            a = h[start - t - 1 :]
            b = d[start - u - 1 :]
            if not (7 <= a[0, 3] <= 9 and 4 <= b[0, 3] <= 5):
                continue
            gain = np.median(a[-4:, 2]) / np.median(a[:4, 2])
            loss = np.median(b[-4:, 2]) / np.median(b[:4, 2])
            if gain < 1.08 or loss > 0.88 or min(a[0, 4], b[0, 4]) < 280:
                continue
            if (
                np.max(a[1:, 2] / a[:-1, 2]) > 1.38
                or np.min(a[:, 0]) < 62
                or np.max(a[:, 0]) > 450
            ):
                continue
            if np.median(a[-5:, 4]) < 0.93 * np.median(a[:4, 4]):
                continue
            if min(R[t + 8][f[7], 4], R[t + 8][g[7], 4]) < 240:
                continue
            x, y = np.rint(d[-1, :2]).astype(int)
            fade = im[u + 1 : u + 10, y - 5 : y + 6, x - 5 : x + 6].mean()
            score = (
                (min(gain, 1.6) - loss) * 3
                + min(len(a), 30) / 25
                + min(len(b), 30) / 25
                - dist / 95
                + ((a[:, 3] >= 7) & (a[:, 3] <= 9)).mean()
                + ((b[:, 3] >= 4) & (b[:, 3] <= 5)).mean()
                + (1 - fade) * 12
                + min(len(f), len(g)) * 0.1
            )
            score += (
                min(a[-1, 4] / 1500, 1.5) + min(1.3, b[0, 4] / 800) - b[-1, 4] / 180
            )
            pairs.append((score, start, t, i, u, j, dist, gain, loss, fade))
best = []
for p in sorted(pairs, reverse=True):
    if any(p[2:4] == q[2:4] or p[4:6] == q[4:6] for q in best):
        continue
    best.append(p)
print("pairs", len(pairs), len(best))
for p in best[:10]:
    print(np.round(p, 2))


def setup(p):
    _, s, t, i, u, j, *_ = p
    _, _, h, f, g = next(e for e in spl if e[:2] == (t, i))
    ids = follow(t, i, s)[::-1]
    gone = follow(u, j, s)[::-1]
    x, y = np.clip(np.rint((R[t][i, :2] + R[u][j, :2]) / 2).astype(int), 118, 394)
    return s, t, u, ids, gone, f, g, x, y


def frame(k, p):
    s, t, u, ids, gone, f, g, x, y = setup(p)
    return [
        (v[k - o], c)
        for v, o, c in [(ids, s, 0), (gone, s, 1), (f, t + 1, 2), (g, t + 1, 3)]
        if 0 <= k - o < len(v)
    ]


def gray(k):
    return cv.cvtColor(
        np.clip((im[k] - 1) * 660 + 128, 0, 255).astype("uint8"), cv.COLOR_GRAY2BGR
    )


colors = [(0, 215, 255), (240, 150, 30), (90, 240, 160), (90, 240, 160)]


def angle(t, i, f, g, lead):
    a = follow(t, i, t - lead)[-1]
    pts = np.argwhere(L[t - lead] == a)[:, ::-1]
    val, vec = np.linalg.eigh(np.cov(pts.T))
    v = R[t + 8][g[7], :2] - R[t + 8][f[7], :2]
    return round(
        float(np.degrees(np.arccos(abs(v @ vec[:, 1]) / np.linalg.norm(v)))), 1
    ), round(float(np.sqrt(val[1] / val[0])), 2)


for n in [4, 5, 6, 7, 8, 9]:
    base = []
    delta = []
    for k in range(0, len(R) - 6, 6):
        for idx, a in enumerate(R[k]):
            if a[3] != n or min(*a[:2], *(512 - a[:2])) < 55:
                continue
            base.append(a[2])
            v = follow(k, idx, k + 6)
            if len(v) == 7:
                delta.append(R[k + 6][v[-1], 2] - a[2])
    print(
        n,
        len(base),
        round(np.mean(base)),
        len(delta),
        np.median(delta),
        round(np.mean(np.array(delta) > 0), 3),
    )
print(
    M[0],
    M[-1],
    np.min([m["subtract_xy"] for m in M], 0),
    np.max([m["subtract_xy"] for m in M], 0),
)
errors = np.array([angle(t, i, f, g, 6) for t, i, h, f, g in spl])
for subset in [errors, errors[errors[:, 1] >= 1.5]]:
    print("axis", len(subset), np.median(subset[:, 0]), sum(subset[:, 0] <= 20))
clips = []
for rank, p in enumerate([best[6], best[3], best[0]], 1):
    s, t, u, ids, gone, f, g, x, y = setup(p)
    if rank == 1:
        y = 109
    x -= 104
    y -= 104
    folder = out / f"pair{rank}"
    folder.mkdir(exist_ok=True)
    frames = []
    panels = []
    # Freeze the pre-split prediction six intervals before the last parent.
    pts = np.argwhere(L[t - 6] == ids[t - 6 - s])[:, ::-1] - [x, y]
    v = np.linalg.eigh(np.cov(pts.T))[1][:, 1]
    waist = np.rint(pts.mean(0) + np.outer([-28, 28], [-v[1], v[0]])).astype("int32")
    for k in range(s, s + 55):
        box = np.s_[y : y + 208, x : x + 208]
        png = np.rint(im[k][box] * 28000)
        assert png.min() > 0 and png.max() < 65536
        file = f"{k-s:03}.png"
        assert cv.imwrite(str(folder / file), png.astype("uint16"))
        pic = cv.resize(gray(k)[box], (416, 416), interpolation=cv.INTER_CUBIC)
        polys = []
        for a, c in frame(k, p):
            mask = (L[k][box] == a).astype("uint8")
            assert mask.sum() == R[k][a, 2], (rank, k, c)
            contour = max(
                cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0],
                key=cv.contourArea,
            )
            poly = cv.approxPolyDP(contour, 0.65, True)[:, 0, :]
            cv.polylines(pic, [2 * poly], True, colors[c], 2, cv.LINE_AA)
            cx, cy, area, n, lit, peak = R[k][a]
            if c < 2:
                cv.putText(
                    pic,
                    str(int(n)),
                    (int((cx - x) * 2) - 7, int((cy - y) * 2) + 6),
                    0,
                    0.62,
                    (0, 0, 0),
                    4,
                    16,
                )
                cv.putText(
                    pic,
                    str(int(n)),
                    (int((cx - x) * 2) - 7, int((cy - y) * 2) + 6),
                    0,
                    0.62,
                    colors[c],
                    2,
                    16,
                )
            polys.append(
                dict(
                    track=["parent", "fading", "daughter_A", "daughter_B"][c],
                    n=int(n),
                    area_px=int(area),
                    above_mean_px=int(lit),
                    peak_smoothed=float(peak),
                    centroid=[cx - x, cy - y],
                    vertices=poly.tolist(),
                )
            )
        if t - 6 <= k <= t:
            for a in np.arange(0, 1, 0.15):
                w = 2 * waist[0]
                z = 2 * (waist[1] - waist[0])
                cv.line(
                    pic,
                    tuple(np.rint(w + a * z).astype(int)),
                    tuple(np.rint(w + (a + 0.075) * z).astype(int)),
                    (255, 255, 255),
                    2,
                    16,
                )
        frames.append(dict(**M[k], png=file, polygons=polys))
        panel = cv.copyMakeBorder(
            pic, 48, 36, 4, 4, cv.BORDER_CONSTANT, value=(23, 19, 15)
        )
        cv.putText(
            panel,
            f"{rank:02}    " + M[k]["utc"][11:19] + " UTC",
            (16, 32),
            0,
            0.66,
            (245, 245, 245),
            1,
            16,
        )
        cv.putText(
            panel,
            "split +%02d    fade +%02d    frame %02d" % (t + 1 - s, u + 1 - s, k - s),
            (15, 488),
            0,
            0.51,
            (210, 210, 210),
            1,
            16,
        )
        panels.append(panel)
    clips.append(panels)
    record = dict(
        predicted_cut_xy=waist.tolist(),
        prediction_frame=t - 6 - s,
        km_per_px=km,
        arcsec_per_px=0.05448,
        source="Hinode SOT BFI G band 430.5 nm, Level 0, JAXA DARTS",
        crop_xywh=[int(x), int(y), 208, 208],
        coordinates="Aligned array, upper left pixel center (0,0), y down. Subtract subtract_xy from raw then crop origin. Polygon vertices are crop-local. PNG / 28000 = relative intensity.",
        first_split_frame=t + 1 - s,
        first_missing_frame=u + 1 - s,
        axis_error_deg=angle(t, ids[-1], f, g, 6)[0],
        frames=frames,
    )
    (folder / "tracks.json").write_text(json.dumps(record, indent=1))
    print(
        rank,
        frames[0]["utc"],
        frames[-1]["utc"],
        frames[t + 1 - s]["utc"],
        frames[u + 1 - s]["utc"],
    )
with subprocess.Popen(
    [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        "1272x560",
        "-r",
        "5",
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-crf",
        "15",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out / "preview.mp4"),
    ],
    stdin=subprocess.PIPE,
) as proc:
    for idx, panels in enumerate(zip(*clips)):
        screen = cv.copyMakeBorder(
            np.hstack(panels), 0, 60, 0, 0, cv.BORDER_CONSTANT, value=(23, 19, 15)
        )
        for j, label in enumerate(["Growing basin", "Fading basin", "Daughters"]):
            cv.putText(screen, label, (20 + 220 * j, 537), 0, 0.68, colors[j], 2, 16)
        cv.putText(
            screen,
            "White dashes: predicted cut     /     Hinode SOT",
            (665, 537),
            0,
            0.61,
            (235, 235, 235),
            1,
            16,
        )
        proc.stdin.write(screen.tobytes())
    proc.stdin.close()
    assert proc.wait() == 0
