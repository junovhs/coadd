"""Short square cut using the typography and SVG geometry of docs/deep-dives/3c-273.html."""

import argparse
import csv
import math
import subprocess as sp
from datetime import date
from functools import lru_cache
from pathlib import Path

import cv2
from crab_camera import load, sample
from PIL import Image, ImageDraw, ImageFont

S = 1080
FPS = 60
GOLD = "#f5b242"
WHITE = "#ffffff"
SILVER = "#e0e5ec"
BLACK = "#000000"
FADE = 10  # 167 ms at 60 fps
DIVE = 150
STEP = 9  # 60/9 = 6.67 visits/s, exactly 1.5 seconds per pass
PASS = STEP * 10
RETURN = DIVE + 5 * PASS
DISSOLVE = 24
TOTAL = 8 * PASS  # whole passes keep the cadence continuous across the file boundary
CLOSE = 52 / 0.0525
DRIFT = 0.03
MUTED = "#949BA6"
DATE_COLOR = "#CFD4DC"
BEATS = (
    (
        "CRAB NEBULA · 6,500 LY",
        "Exploded in 1054 AD",
        "11 ly wide · CFHT, Hubble & Webb",
    ),
    ("HUBBLE · 80 DAYS", "Antimatter shockwaves", "Half the speed of light (~0.5 c)"),
    ("RIPPLE SCALE", "Dwarfs our Solar System", "20-km star spinning 30×/sec"),
)
FONT = Path("/usr/share/fonts/opentype/inter")
DISPLAY = Path.home() / "crab/InterDisplay-Bold.ttf"


def ease(t):
    t = max(0, min(t, 1))
    return t * t * (3 - 2 * t)


@lru_cache(None)
def face(style, size):
    return ImageFont.truetype(
        str(DISPLAY if style == "Bold" else FONT / f"Inter-{style}.otf"), size
    )


def text(d, x, y, s, size, fill=WHITE, style="Bold", track=0):
    f = face(style, size)
    if not track:
        d.text((x, y), s, font=f, anchor="ls", fill=fill)
    else:
        for c in s:
            d.text((round(x), y), c, font=f, anchor="ls", fill=fill)
            x += f.getlength(c) + track


def corners(d, x, y, r):
    for a in [-1, 1]:
        for b in [-1, 1]:
            u, v = x + a * r, y + b * r
            d.line([(u - 16 * a, v), (u, v), (u, v - 16 * b)], fill=GOLD, width=3)


def story(i):
    if i < DIVE or i >= RETURN:
        return 0
    return 1 if i < DIVE + 2 * PASS else 2


def shot(i):
    """The observation clock runs independently of the camera, including the dive."""
    k = ((i - DIVE) % PASS) // STEP
    if i < DIVE:
        span = 8000 * (52 / 420) ** ease((i / FPS - 0.52) / 1.73)
    else:
        span = CLOSE * (1 + DRIFT * ease((i - DIVE) / (RETURN - DIVE)))
    return k, span


def wrap(i):
    offset = (i - DIVE + FADE // 2) % PASS
    return (offset + 1) / (FADE + 1) if offset < FADE else None


def card(d, beat):
    kicker, title, sub = BEATS[beat]
    text(d, 26, 40, kicker, 31, GOLD, "SemiBold", 1.1)
    text(d, 24, 101, title, 58)
    text(d, 25, 150, sub, 39, SILVER, "Medium")


def guide(d, star):
    if star:
        corners(d, 540, 540, 32)
        path = [(508, 572), (380, 700), (338, 700)]
        x, y, w, label = 65, 664, 273, "Neutron star"
    else:
        # Bracket the area swept by the wisps across all ten visits.
        corners(d, 654, 453, 63)
        path = [(717, 390), (780, 327), (804, 327)]
        x, y, w, label = 804, 291, 238, "Wind wisps"
    d.line(path, fill=BLACK, width=7)
    d.line(path, fill=WHITE, width=3)
    d.rectangle((x, y, x + w, y + 72), fill=BLACK)
    d.rectangle((x, y, x + 4, y + 72), fill=GOLD)
    text(d, x + 22, y + 48, label, 35)


def artwork(draw, *args):
    layer = Image.new("RGBA", (S, S))
    draw(ImageDraw.Draw(layer), *args)
    bounds = layer.getbbox()
    return layer.crop(bounds), bounds[:2]


def paint(img, art, opacity=1):
    if opacity <= 0:
        return
    layer, xy = art
    mask = layer.getchannel("A")
    if opacity < 1:
        mask = mask.point(lambda a: a * opacity)
    img.paste(layer, xy, mask)


def timeline(d, k, dates, width):
    d.rectangle((0, 917, S - 1, S - 1), fill=BLACK)
    x = 40
    d.line((x, 961, x + width, 961), fill=MUTED, width=3)
    for u in (x, x + width):
        d.line((u, 951, u, 971), fill=MUTED, width=3)
    text(d, 225, 972, "0.25 LY / ~250 SOLAR SYSTEMS", 31, MUTED, "Medium")
    d.text(
        (S - x, 975),
        dates[k].isoformat(),
        font=face("Medium", 41),
        anchor="rs",
        fill=DATE_COLOR,
    )
    pts = [x + round((S - 2 * x) * (v - dates[0]).days / 80) for v in dates]
    d.line((x, 1002, S - x, 1002), fill="#404750", width=2)
    d.line((x, 1002, pts[k], 1002), fill="#BD8F48", width=2)
    for j, u in enumerate(pts):
        r = 7 if j == k else 3
        d.ellipse((u - r, 1002 - r, u + r, 1002 + r), fill=GOLD if j == k else MUTED)
    for xpos, anchor, label in (
        (x, "ls", "SEP 6"),
        (540, "ms", "10 FRAMES · 80 DAYS"),
        (S - x, "rs", "NOV 25"),
    ):
        d.text((xpos, 1053), label, font=face("Medium", 31), anchor=anchor, fill=MUTED)


def prepare(root):
    base, crops = load(root / "graded")
    with (root / "crab_acs_epochs/crab_acs_epochs.csv").open() as f:
        dates = [date.fromisoformat(row["file"]) for row in csv.DictReader(f)]
    assert len(dates) == 10 and (dates[-1] - dates[0]).days == 80

    @lru_cache(2)
    def levels(k):
        base[3616:4384, 3616:4384] = crops[k]
        layers = [base.copy()]
        while len(layers[-1]) > S:
            layers.append(cv2.pyrDown(layers[-1]))
        return layers

    headers = [artwork(card, b) for b in range(3)]
    # A single opaque backing stays put while the type swaps at beat boundaries.
    width = max(x + layer.width for layer, (x, _) in headers) + 22
    backing = Image.new("RGB", (width, 172), BLACK)
    backing.paste(GOLD, (0, 0, 6, backing.height))

    @lru_cache(60)
    def label(k, width):
        return artwork(timeline, k, dates, width)

    wisps = artwork(guide, False)
    star = artwork(guide, True)

    def camera(k, span):
        if span <= S:
            base[3616:4384, 3616:4384] = crops[k]
            return Image.fromarray(sample(base, span, S))
        lod = math.log2(span / S)
        j = int(lod)
        layers = levels(k)
        frame = sample(layers[j], span, S)
        if lod > j:
            frame = cv2.addWeighted(
                frame, 1 - (lod - j), sample(layers[j + 1], span, S), lod - j, 0
            )
        return Image.fromarray(frame)

    @lru_cache(10)
    def wide(k):
        return camera(k, 8000)

    def render(i):
        k, span = shot(i)
        mix = wrap(i)
        dissolve = ease((i - RETURN + 1) / DISSOLVE)

        def view(index):
            if dissolve >= 1 or span == 8000:
                return wide(index).copy()
            frame = camera(index, span)
            if dissolve > 0:
                return Image.blend(frame, wide(index), dissolve)
            return frame

        img = view(k) if mix is None else Image.blend(view(9), view(0), mix)
        img.paste(backing, (0, 0))
        paint(img, headers[story(i)])
        if DIVE <= i < RETURN:
            width = round(S * 206264.806 / 6500 / (span * 0.0525) / 4)
            paint(img, label(k, width))
            t = i - DIVE
            paint(img, wisps, ease(t / 12) * ease((2 * PASS - t) / 18))
            paint(img, star, ease((t - 2 * PASS) / 12) * ease((4 * PASS - t) / 18))
        return img

    return render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.home() / "crab")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(4)
    out = args.root / "graded"
    render = prepare(args.root)
    sheet = Image.new("RGB", (1179, 786))
    for j, i in enumerate([0, 110, 185, 382, 555, 650]):
        sheet.paste(
            render(i).resize((393, 393), Image.Resampling.LANCZOS),
            (j % 3 * 393, j // 3 * 393),
        )
    sheet.save(out / "social_v5_check.png")
    if args.check_only:
        return
    with sp.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-s",
            "1080x1080",
            "-pix_fmt",
            "rgb24",
            "-r",
            "60",
            "-i",
            "-",
            "-vf",
            "scale=out_color_matrix=bt709",
            "-c:v",
            "libx264",
            "-threads",
            "6",
            "-crf",
            "15",
            "-pix_fmt",
            "yuv420p",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-movflags",
            "+faststart",
            out / "Crab_social_v5_60fps.mp4",
        ],
        stdin=sp.PIPE,
    ) as p:
        for i in range(TOTAL):
            p.stdin.write(render(i).tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError("Encoding failed")


if __name__ == "__main__":
    main()
