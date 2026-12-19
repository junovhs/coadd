from common import *

# independent F444W detections in a polyline corridor, then optical veto
s = np.load(out / "stars2.npy")
p = np.array(
    [
        [2868, 10050],
        [2875, 9800],
        [3030, 9570],
        [3060, 9300],
        [2990, 8940],
        [3100, 8570],
        [3300, 8120],
        [3490, 7800],
        [3630, 7390],
        [3910, 7020],
        [4150, 6550],
        [4270, 6260],
        [4560, 5800],
        [4700, 5420],
    ]
)
x, y = s[:, :2].T
dist = abs(x - np.interp(y, *p[::-1].T[::-1]))
keep = (
    (y > 5420)
    & (y < 10155)
    & (
        dist
        < np.interp(
            y, [5420, 7900, 8660, 9360, 9650, 10155], [490, 335, 160, 65, 235, 213]
        )
    )
    & (s[:, 4] > 16)
    & (s[:, 5] > 7)
    & (s[:, 5] < 12)
)
opt = [read(n) for n in ("2006", "2015")]


def test(a, x, y):
    u, v = int(round(x)), int(round(y))
    b = a[v - 16 : v + 17, u - 16 : u + 17].astype("f")
    if not np.isfinite(b).all():
        return np.inf
    h = cv2.GaussianBlur(b, (5, 5), 0.9) - cv2.GaussianBlur(b, (15, 15), 3.2)
    yy, xx = np.mgrid[-16:17, -16:17]
    r = np.hypot(xx + u - x, yy + v - y)
    bg = h[(r > 7) & (r < 13)]
    return (h[r < 5].max() - np.median(bg)) / max(mad(bg), 1e-6)


t = np.load(out / "stars3.npy")
d, j = cKDTree(t[:, :2]).query(s[:, :2])
rows = []
for i in np.where(keep)[0]:
    xx, yy = x[i], y[i]
    scores = [test(a, xx, yy) for a in opt]
    if max(scores) >= 5 or d[i] > 0.95:
        continue
    ra, dec = grid.all_pix2world(xx, yy, 0)
    rows.append([xx, yy, float(ra), float(dec), *s[i, 2:6], d[i], *scores])
rows = sorted(rows, key=lambda z: -z[4])
with open(out / "sources.csv", "w") as f:
    writer = csv.writer(f)
    writer.writerow(
        "id x0 y0 ra_deg dec_deg F444_sum_native F444_peak peak_over_MAD area_px offset470_px contrast06 contrast15".split()
    )
    for i, row in enumerate(rows):
        writer.writerow([f"S{i + 1:02d}"] + list(np.round(row, 7)))
print(len(rows), np.round(rows[:8], 2))
