from render import *
from PIL import Image, ImageFont, ImageDraw
import sys

ink = "#eef4ff"
dim = "#acbfd3"
cyan = "#7fdee0"
gold = "#ffc386"
cols = [72, 942, 1812]


def text(x, y, s, size=31, col=ink, weight="Regular"):
    font = ImageFont.truetype(
        "/usr/share/fonts/truetype/lato/Lato-" + weight + ".ttf", size
    )
    assert draw.textlength(s, font=font) + x < 2725, s
    draw.text((x, y), s, font=font, fill=col, anchor="lt")


def new(n, title, subtitle, height):
    global page, draw
    page = Image.new("RGB", (2724, height), "#09111c")
    draw = ImageDraw.Draw(page)
    text(
        72,
        46,
        "CARINA    /    SOUTH PILLARS                                         G287.73−0.92     +     HH 1008",
        29,
        cyan,
        "Bold",
    )
    text(2370, 46, f"CHECKPOINT    0{n}", 27, dim, "Bold")
    text(72, 111, title, 65, ink, "Bold")
    text(72, 202, subtitle, 33, dim)


def finish(n):
    y = page.height - 90
    draw.line((72, y, 2652, y), fill="#344657", width=2)
    text(
        72,
        y + 28,
        "NASA / ESA / CSA   ·   STScI   ·   Webb GO 5408   /   Hubble GO 10475, 13791     •     Spencer Nunamaker   /   Gravscope",
        25,
        dim,
    )
    text(2215, y + 28, "NORTH UP     /     EAST LEFT", 24, dim, "Bold")
    page.save(out / f"Sheet-{n}.png", compress_level=3)
    page.resize((908, page.height // 3), Image.Resampling.LANCZOS).save(
        "/tmp/sheet%d.png" % n
    )


def panel(x, y, rgb, size=None):
    im = Image.fromarray(
        (np.nan_to_num(rgb).clip(0, 1) * 255 + 0.5).astype("uint8")
    ).convert("RGB")
    if size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    page.paste(im, (x, y))


def grab(n, p=None, w=840, h=620, step=1):
    a = read(n)
    if p is None:
        return a[::-10, ::10].astype("f")
    x, y = map(round, p)
    return a[y - h // 2 : y + h // 2 : step, x - w // 2 : x + w // 2 : step][
        ::-1
    ].astype("f")


def rgb(*args):
    if args[0] is not None:
        return color(*[grab(n, *args) for n in names[:4]])[0]
    # area average the north-up display for the overview
    z = np.empty((1260, 840, 3), "f")
    a = [read(n) for n in names[:4]]
    for y in range(0, H, 300):
        z[y // 10 : y // 10 + 30] = cv2.resize(
            color(*[v[y : y + 300].astype("f") for v in a])[0],
            (840, 30),
            interpolation=cv2.INTER_AREA,
        )
    return z[::-1]


def gray(a, zero, width):
    return 0.45 + np.arcsinh((a - zero) / width) * 0.284


def dss(p):
    i = gray(grab("DSS2I", p), 10500, 4600)
    r = gray(grab("DSS2R", p), 22750, 1950)
    return np.stack([i, 0.45 * i + 0.55 * r, r], 2)


def bar(x, y, sec, step=1):
    w = round(sec / scale / step)
    draw.line((x, y, x + w, y), fill="black", width=10)
    draw.line((x, y, x + w, y), fill="white", width=5)
    draw.rectangle((x, y - 45, x + 88, y - 9), fill="#09111c")
    text(x + 6, y - 41, str(sec) + "″", 25)


def labels(y, ss):
    for x, s in zip(cols, ss):
        text(x, y, s, 32, cyan, "Bold")


def lockinfo(ran):
    v = np.concatenate(
        [np.loadtxt(out / f"lock{i}.csv", delimiter=",")[:, -1] for i in ran]
    )
    return f"{len(v):,} matches   /   {np.median(v):.2f} px   /   {np.median(v) * scale * 1000:.1f} mas"


if "1" in sys.argv:
    new(
        1,
        "The head, the filament and the bow",
        "DSS2 and Hubble share Webb’s short-wave footprint. The two lower rows show identical sky windows at 0.03123″ per pixel.",
        3260,
    )
    labels(
        286,
        [
            "DSS2    /    red + near-IR plates",
            "Hubble    /    F658N    ·    2015",
            "Webb    /    four bands    ·    2025",
        ],
    )
    for p, y in [(None, 350), (head, 1720), (bow, 2450)]:
        if p is not None:
            text(
                72,
                y - 68,
                "01     /     Tadpole head and PCYC 666"
                if p is head
                else "02     /     HH 1008 bow apex",
                37,
                gold,
                "Bold",
            )
        panel(72, y, dss(p))
        h = grab("2015", p)
        if p is None:
            h[~np.isfinite(grab("162"))] = np.nan
        panel(
            942,
            y,
            gray(
                h,
                *(
                    (0.77, 0.35)
                    if p is None
                    else (1.67, 0.52)
                    if p is head
                    else (0.87, 0.17)
                ),
            ),
        )
        panel(1812, y, rgb(p))
        for x in cols:
            bar(
                x + 30,
                y + (1220 if p is None else 585),
                30 if p is None else 5,
                10 if p is None else 1,
            )
            if p is None:
                for j, (u, v) in enumerate([head, bow]):
                    xx = x + u / 10
                    yy = y + (H - v) / 10
                    draw.rectangle(
                        (xx - 42, yy - 31, xx + 42, yy + 31), outline=gold, width=3
                    )
                    text(xx + 54, yy - 20, "0" + str(j + 1), 29, gold, "Bold")
    text(
        72,
        3101,
        "DSS2 via NASA SkyView, ROE / AAO / Caltech / STScI. Plate densities only. Hubble and DSS2 are resampled. Webb crops are shown 1:1.",
        29,
        dim,
    )
    finish(1)


def line(a, n):
    return (
        0.4 + 0.183 * np.arcsinh((a - 0.54) / 0.235)
        if n == "FeII"
        else 0.32 + 0.145 * np.arcsinh((a + 0.32) / 0.86)
    )


if "2" in sys.argv:
    new(
        2,
        "Where the narrow bands brighten",
        "Stellar continuum removed after matching the PSFs. Brighter means greater excess within each panel. Masks appear black.",
        3170,
    )
    for x, n in [(72, "FeII"), (1377, "H2")]:
        h = fits.getheader(out / (n + ".fits"))
        title = "[Fe II]    /    F164N" if n == "FeII" else "H₂    /    F470N"
        text(
            x,
            285,
            title
            + f"  −  {h['CONTSCL']:.4f} × F{h['CONT']}"
            + ("M" if n == "FeII" else "W"),
            38,
            cyan,
            "Bold",
        )
        a = grab(n, (3330, 8190), 4250, 5500)
        a = cv2.resize(a, (1275, 1650), interpolation=cv2.INTER_AREA)
        panel(x, 358, line(a, n))
        bar(x + 36, 1960, 20, 1 / 0.3)
        for p, j in [((2845, 10293), "A"), (bow, "B")]:
            u = x + 637 + (p[0] - 3330) * 0.3
            v = 1183 - (p[1] - 8190) * 0.3
            draw.line((u - 72, v, u - 40, v), fill=gold, width=3)
            text(u - 110, v - 14, j, 31, gold, "Bold")
        text(
            x,
            2042,
            "A    /    HH 1166, north of the rim          B    /    HH 1008 apex",
            30,
            dim,
        )
    text(72, 2136, "A    /    [Fe II] excess", 35, gold, "Bold")
    panel(72, 2205, line(grab("FeII", (2840, 10210), 540, 540), "FeII"))
    bar(94, 2710, 2)
    text(660, 2136, "F444W    /    compact sources along the pillar", 35, gold, "Bold")
    rows = list(csv.DictReader(open(out / "sources.csv")))
    for x, i in zip([660, 1165, 1670, 2175], [3, 6, 4, 1]):
        row = rows[i - 1]
        p = [float(row[k]) for k in ("x0", "y0")]
        for y, n in [(2205, "444"), (2480, "2015")]:
            b = grab(n, p, 470, 264)
            med = np.nanmedian(b)
            dev = np.nanmedian(abs(b - med))
            panel(x, y, 0.27 + 0.155 * np.arcsinh((b - med) / max(0.04, dev * 2)))
        text(
            x,
            2773,
            f"S{i:02d}   /   "
            + {3: "head", 6: "upper stem", 4: "lower stem", 1: "pair"}[i],
            29,
            cyan,
            "Bold",
        )
    text(72, 2773, "Curved ridge and knot", 29, cyan, "Bold")
    text(
        72,
        2857,
        "Source pairs show Webb F444W above Hubble F658N (2015). Each 14.7″ field is centered on the infrared peak. Stretches are local.",
        31,
    )
    text(
        72,
        2916,
        "Stellar rings, diagonal spikes and stripes survive subtraction. The bright rim can include UV-excited gas. No clear jet connects to HH 1008.",
        30,
        dim,
    )
    text(
        72,
        2974,
        "These are signed band differences in MJy/sr. Spectroscopy is needed to isolate lines and distinguish shocks from fluorescence.",
        30,
        dim,
    )
    finish(2)
if "3" in sys.argv:
    new(
        3,
        "Two optical epochs and an infrared view",
        "Field stars anchor the alignment to F162M. Different wavelengths trace different structures. No proper motion is inferred here.",
        2200,
    )
    labels(
        289,
        [
            "March 2006    /    ACS F658N",
            "12 March 2015    /    ACS F658N",
            "15 June 2025    /    NIRCam RGB",
        ],
    )
    for x, s in zip(
        cols,
        [
            lockinfo([4, 5, 6]),
            lockinfo([7, 8, 9]),
            "F164N, F444W, F470N relative to F162M",
        ],
    ):
        text(x, 355, s, 31, dim)
    for y, p, t in [
        (490, bow, "HH 1008    /    southern bow"),
        (1220, (2845, 10200), "HH 1166    /    north of PCYC 666"),
    ]:
        text(72, y - 67, t, 35, gold, "Bold")
        for x, n in zip(cols, ["2006", "2015", "164"]):
            b = grab(n, p)
            if n == "164":
                z = rgb(p)
            else:
                center = np.nanmedian(b)
                z = gray(b, center, 0.145 if y == 490 else 0.37)
            panel(x, y, z)
            bar(x + 30, y + 585, 5)
    text(
        72,
        1895,
        "Median stellar residuals on the common grid     /     "
        + "       ".join(
            "F" + n + s + "   %.2f px   ·   %.1f mas" % (d, d * scale * 1000)
            for n, s, d in [
                (names[i], suffix, json.load(open(out / f"fit{i}.json"))["median_px"])
                for i, suffix in [(1, "N"), (2, "W"), (3, "N")]
            ]
        ),
        29,
        cyan,
    )
    text(
        72,
        1961,
        "Each cutout spans 26.2″ × 19.4″. ACS combines 7 and 23 March 2006 tiles. Stellar scatter includes real motions over the 19.3 years.",
        30,
        dim,
    )
    text(
        72,
        2017,
        "The optical panels share a stretch width per row, with separate local medians. The Webb color view is not an Hα exposure.",
        30,
        dim,
    )
    finish(3)
