"""Short square cut using the typography and SVG geometry of docs/deep-dives/3c-273.html."""

import argparse
import csv
import math
import subprocess as sp
from datetime import date
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from crab_camera import load, sample
from PIL import Image, ImageDraw, ImageFilter, ImageFont

S = 1080
FPS = 60
GOLD = "#f5b242"
WHITE = "#ffffff"
SILVER = "#c6ced8"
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


def card(d, beat):
    kicker, title, sub = BEATS[beat]
    d.rectangle((44, 34, 47, 173), fill=GOLD)
    text(d, 68, 64, kicker, 18, GOLD, "SemiBold", 2.5)
    text(d, 67, 114, title, 43)
    text(d, 68, 153, sub, 25, SILVER, "Medium")


def guide(d):
    corners(d, 540, 540, 32)
    d.line([(508, 572), (365, 715), (310, 715)], fill=WHITE, width=3)
    d.rectangle((48, 672, 51, 761), fill=GOLD)
    text(d, 65, 709, "Pulsar", 31)
    text(d, 65, 742, "Spinning neutron star", 21, SILVER, "Medium")


def credit(d):
    text(d, 60, 1013, "CFHT  /  HUBBLE  /  WEBB", 20, SILVER, "SemiBold", 2)


def shadowed(draw, *args):
    layer = Image.new("RGBA", (S, S))
    draw(ImageDraw.Draw(layer), *args)
    bounds = layer.getbbox()
    x0, y0, x1, y1 = bounds
    x0, y0 = max(0, x0 - 24), max(0, y0 - 24)
    layer = layer.crop((x0, y0, min(S, x1 + 24), min(S, y1 + 24)))
    alpha = layer.getchannel("A")
    shadow = Image.new("RGBA", layer.size)
    shadow.putalpha(
        alpha.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(4))
    )
    stack = Image.new("RGBA", layer.size)
    stack.alpha_composite(shadow, (0, 3))
    stack.alpha_composite(layer)
    return stack, (x0, y0)


def paint(img, art, opacity=1):
    if opacity <= 0:
        return
    layer, xy = art
    mask = layer.getchannel("A")
    if opacity < 1:
        mask = mask.point(lambda a: a * opacity)
    img.paste(layer, xy, mask)


def timeline(d, k, dates, span):
    x = 48
    width = round(S * 206264.806 / 6500 / (span * 0.0525) / 4)
    d.line((x, 959, x + width, 959), fill=WHITE, width=3)
    for u in (x, x + width):
        d.line((u, 951, u, 966), fill=WHITE, width=3)
    text(
        d,
        x + width + 18,
        966,
        "0.25 LIGHT-YEAR (~250 SOLAR SYSTEMS)",
        18,
        SILVER,
        "SemiBold",
        1.5,
    )
    text(d, 841, 970, dates[k].isoformat(), 34)
    d.line((48, 1001, 1032, 1001), fill="#626c79", width=3)
    pts = [48 + round(984 * (v - dates[0]).days / 80) for v in dates]
    d.line((48, 1001, pts[k], 1001), fill=GOLD, width=4)
    for i, u in enumerate(pts):
        r = 9 if i == k else 4
        d.ellipse((u - r, 1001 - r, u + r, 1001 + r), fill=GOLD if i <= k else SILVER)
    text(d, 48, 1045, "SEP 6", 19, SILVER, "SemiBold", 1.4)
    text(d, 945, 1045, "NOV 25", 19, SILVER, "SemiBold", 1.4)
    d.text(
        (540, 1045),
        "2005   /   10 OBSERVATIONS   /   80 DAYS",
        font=face("SemiBold", 19),
        anchor="ms",
        fill=SILVER,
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

    headers = [shadowed(card, b) for b in range(3)]
    labels = [shadowed(timeline, k, dates, 52 / 0.0525) for k in range(10)]
    pointer = shadowed(guide)
    instruments = shadowed(credit)
    y = np.arange(S)
    darkness = 0.53 * np.exp(-((y / 164) ** 2)) + 0.61 * np.exp(
        -(((S - 1 - y) / 151) ** 2)
    )
    vignette = Image.fromarray(
        np.repeat(np.rint(255 * darkness).astype("uint8")[:, None], S, axis=1)
    )

    def render(i):
        k, u = shot(i)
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
        img.paste((0, 0, 0), (0, 0, S, S), vignette)
        beat, opacity = story(i)
        paint(img, headers[beat], opacity)
        paint(img, instruments, 1 - ease((u - 0.12) / 0.22))
        if DIVE <= i < RETURN:
            paint(img, labels[k])
            paint(img, pointer, ease((i - DIVE) / 12) * ease((DIVE + PASS - i) / 14))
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
    sheet = Image.new("RGB", (1470, 980))
    for j, i in enumerate([0, 94, 185, 287, 382, 555]):
        sheet.paste(
            render(i).resize((490, 490), Image.Resampling.LANCZOS),
            (j % 3 * 490, j // 3 * 490),
        )
    sheet.save(out / "social_v2_check.png")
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
            out / "Crab_social_v2_60fps.mp4",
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
