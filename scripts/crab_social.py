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
RETURN = DIVE + 4 * PASS
HOLD = RETURN + 90
TOTAL = HOLD + 90
BEATS = (
    (
        "CRAB NEBULA · 6,500 LIGHT-YEARS AWAY",
        "Wreckage of a star that exploded in 1054 AD",
        "11 light-years wide · CFHT, Hubble & Webb HDR",
    ),
    (
        "80 DAYS OF REAL HUBBLE OBSERVATIONS",
        "Waves of electrons & antimatter ripple outward",
        "Moving at half the speed of light (~0.5 c)",
    ),
    (
        "THE SCALE OF EACH WAVE",
        "Every ripple dwarfs our entire Solar System",
        "20-km neutron star spinning 30× per second",
    ),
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
    # One header layer at a time, with an entirely clear frame at each cut.
    for cut, old, new in [(DIVE, 0, 1), (DIVE + 2 * PASS, 1, 2), (RETURN, 2, 0)]:
        if i < cut:
            return old, ease((cut - i) / 10)
        if i < cut + 10:
            return new, ease((i - cut) / 10)
    return 0, 1.0


def shot(i):
    if i < DIVE:
        return 0, ease((i / FPS - 0.52) / 1.73)
    if i < RETURN:
        return ((i - DIVE) // STEP) % 10, 1.0
    if i < HOLD:
        return 9, 1 - ease((i - RETURN) / 90)
    return 0, 0.0


def wrap(i):
    """Only the last-to-first transition may mix two dates."""
    for cut in (DIVE + PASS, DIVE + 2 * PASS, DIVE + 3 * PASS, HOLD - FADE // 2):
        offset = i - (cut - FADE // 2)
        if 0 <= offset < FADE:
            return (offset + 1) / (FADE + 1)
    return None


def card(d, beat):
    kicker, title, sub = BEATS[beat]
    words = title.split()
    split = (5, 4, 3)[beat]
    lines = (" ".join(words[:split]), " ".join(words[split:]))
    width = max(
        face("Medium", 39).getlength(sub),
        face("SemiBold", 31).getlength(kicker) + len(kicker) * 1.1,
        *(face("Bold", 58).getlength(line) for line in lines),
    )
    assert width + 90 < S - 30
    d.rectangle((38, 30, 90 + width, 266), fill=BLACK)
    d.rectangle((38, 30, 43, 266), fill=GOLD)
    text(d, 65, 73, kicker, 31, GOLD, "SemiBold", 1.1)
    for j, line in enumerate(lines):
        text(d, 64, 136 + 59 * j, line, 58)
    text(d, 65, 241, sub, 39, SILVER, "Medium")


def guide(d):
    corners(d, 540, 540, 32)
    path = [(508, 572), (380, 700), (296, 700)]
    d.line(path, fill=BLACK, width=7)
    d.line(path, fill=WHITE, width=3)
    d.rectangle((138, 664, 296, 736), fill=BLACK)
    d.rectangle((138, 664, 142, 736), fill=GOLD)
    text(d, 164, 712, "Pulsar", 35)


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


def timeline(d, k, dates, span):
    d.rectangle((0, 850, S - 1, S - 1), fill=BLACK)
    x = 45
    width = round(S * 206264.806 / 6500 / (span * 0.0525) / 4)
    d.line((x, 909, x + width, 909), fill=WHITE, width=4)
    for u in (x, x + width):
        d.line((u, 897, u, 921), fill=WHITE, width=4)
    text(d, x + width + 25, 901, "0.25 LIGHT-YEAR", 32, WHITE, "SemiBold")
    text(d, x + width + 25, 939, "(~250 SOLAR SYSTEMS)", 31, SILVER, "SemiBold")
    d.text(
        (1035, 924),
        dates[k].isoformat(),
        font=face("Bold", 43),
        anchor="rs",
        fill=WHITE,
    )
    pts = [x + round((S - 2 * x) * (v - dates[0]).days / 80) for v in dates]
    d.line((x, 977, S - x, 977), fill="#697688", width=4)
    d.line((x, 977, pts[k], 977), fill=GOLD, width=5)
    for j, u in enumerate(pts):
        r = 12 if j == k else 5
        d.ellipse((u - r, 977 - r, u + r, 977 + r), fill=GOLD if j <= k else SILVER)
    for xpos, anchor, label in (
        (x, "ls", "SEP 6"),
        (540, "ms", "2005 / 10 OBSERVATIONS / 80 DAYS"),
        (S - x, "rs", "NOV 25"),
    ):
        d.text(
            (xpos, 1043), label, font=face("SemiBold", 31), anchor=anchor, fill=WHITE
        )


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

    @lru_cache(10)
    def close(k):
        base[3616:4384, 3616:4384] = crops[k]
        return Image.fromarray(sample(base, 52 / 0.0525, S))

    headers = [artwork(card, b) for b in range(3)]
    labels = [artwork(timeline, k, dates, 52 / 0.0525) for k in range(10)]
    pointer = artwork(guide)

    def camera(k, u):
        span = 8000 * (52 / 420) ** u
        if u < 1:
            lod = max(0, math.log2(span / S))
            j = int(lod)
            layers = levels(k)
            frame = sample(layers[j], span, S)
            if lod > j:
                frame = cv2.addWeighted(
                    frame, 1 - (lod - j), sample(layers[j + 1], span, S), lod - j, 0
                )
            img = Image.fromarray(frame)
        else:
            img = close(k).copy()
        return img

    def render(i):
        k, u = shot(i)
        mix = wrap(i)
        if mix is None:
            img = camera(k, u)
        else:
            img = Image.blend(camera(9, u), camera(0, u), mix)

        beat, opacity = story(i)
        paint(img, headers[beat], opacity)
        if DIVE <= i < RETURN:
            paint(img, labels[k])
            paint(img, pointer, ease((i - DIVE) / 12) * ease((RETURN - i) / 12))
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
    for j, i in enumerate([0, 94, 185, 287, 382, 555]):
        sheet.paste(
            render(i).resize((393, 393), Image.Resampling.LANCZOS),
            (j % 3 * 393, j // 3 * 393),
        )
    sheet.save(out / "social_v3_check.png")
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
            out / "Crab_social_v3_60fps.mp4",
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
