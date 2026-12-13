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
SILVER = "#c6ced8"
BLACK = "#000000"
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


def card(d, wide):
    kicker, title, sub = (
        (
            "M1  ·  6,500 LIGHT-YEARS AWAY",
            "Inside the Crab Nebula",
            "80 days of motion in 10 Hubble images",
        )
        if wide
        else (
            "CRAB NEBULA  ·  HUBBLE ACS",
            "Wisps race away from the pulsar",
            "They travel at roughly half the speed of light.",
        )
    )
    width = max(face("Bold", 43).getlength(title), face("Medium", 25).getlength(sub))
    d.rectangle((44, 34, 86 + width, 173), fill=BLACK)
    d.rectangle((44, 34, 47, 173), fill=GOLD)
    text(d, 68, 64, kicker, 18, GOLD, "SemiBold", 2.5)
    text(d, 67, 114, title, 43)
    text(d, 68, 153, sub, 25, SILVER, "Medium")


def opening(img, t, span, core):
    # The inset comes from the same observation as the wide image.
    a = 1 - ease((t - 1.08) / 0.32)
    if a <= 0:
        return
    overlay = img.copy()
    d = ImageDraw.Draw(overlay)
    r = round(384 * S / span)
    corners(d, 540, 540, r)
    x, y = 758, 218
    d.line([(540 + r, 540 - r), (700, 380), (x, 380)], fill=WHITE, width=2)
    d.rectangle((x, y, x + 275, y + 328), fill=BLACK)
    zoom = Image.fromarray(core).resize((263, 263), Image.Resampling.LANCZOS)
    overlay.paste(zoom, (x + 6, y + 6))
    corners(d, x + 137, y + 137, 136)
    text(d, x + 18, y + 309, "PULSAR WIND", 18, GOLD, "SemiBold", 2)
    text(d, x + 210, y + 309, "40″", 23)
    img.paste(Image.blend(img, overlay, a))


def guide(img, t, loop):
    if loop == 2:
        return
    a = ease(t / 0.18) * (1 - ease((t - 1.95) / 0.36))
    if a <= 0:
        return
    overlay = img.copy()
    d = ImageDraw.Draw(overlay)
    # Let the targeting brackets settle before the next recorded date.
    slide = round(22 * (1 - a))
    if loop == 0:
        corners(d, 540, 540, 32 + slide)
        x, y = 48, 672 + slide
        d.line(
            [(508 - slide, 572 + slide), (365, y + 43), (x + 262, y + 43)],
            fill=WHITE,
            width=3,
        )
        d.rectangle((x, y, x + 262, y + 89), fill=BLACK)
        d.rectangle((x, y, x + 3, y + 89), fill=GOLD)
        text(d, x + 17, y + 37, "Pulsar", 31)
        text(d, x + 17, y + 70, "Spinning neutron star", 21, SILVER, "Medium")
    else:
        # Enclose a fixed sky region. The magnifier uses this same date.
        x, y = 762, 225 + slide
        region = (590, 395, 720, 525)
        zoom = img.crop(region).resize((260, 260), Image.Resampling.LANCZOS)
        corners(d, 655, 460, 65)
        d.line([(720, 395), (748, 367), (x, 367)], fill=WHITE, width=3)
        d.rectangle((x, y, x + 272, y + 324), fill=BLACK)
        overlay.paste(zoom, (x + 6, y + 6))
        corners(d, x + 136, y + 136, 135)
        text(d, x + 17, y + 307, "MOVING WISPS", 18, GOLD, "SemiBold", 2)
        text(d, x + 213, y + 307, "2×", 24)
    img.paste(Image.blend(img, overlay, a))


def timeline(d, k, dates, span):
    d.rectangle((0, 918, 1079, 1079), fill=BLACK)
    x = 48
    width = round(S * 206264.806 / 6500 / (span * 0.0525) / 4)
    d.line((x, 959, x + width, 959), fill=WHITE, width=3)
    for u in (x, x + width):
        d.line((u, 951, u, 966), fill=WHITE, width=3)
    text(d, x + width + 18, 966, "0.25 LIGHT-YEAR", 18, SILVER, "SemiBold", 1.5)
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

    def render(i):
        t = i / FPS
        k = i // 15 % 10
        u = ease((t - 0.52) / 1.73)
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
        d = ImageDraw.Draw(img)
        if i < 150:
            opening(img, t, span, crops[k])
            card(d, True)
            if t < 1.32:
                footer = img.copy()
                fd = ImageDraw.Draw(footer)
                fd.rectangle((44, 971, 396, 1037), fill=BLACK)
                text(
                    fd, 60, 1013, "CFHT  /  HUBBLE  /  WEBB", 20, SILVER, "SemiBold", 2
                )
                img.paste(Image.blend(img, footer, 1 - ease((t - 1.08) / 0.24)))
        else:
            guide(img, (i % 150) / FPS, i // 150 - 1)
            card(d, False)
            timeline(d, k, dates, span)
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
    for j, i in enumerate([0, 60, 104, 185, 350, 570]):
        sheet.paste(
            render(i).resize((490, 490), Image.Resampling.LANCZOS),
            (j % 3 * 490, j // 3 * 490),
        )
    sheet.save(out / "social_check.png")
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
            out / "Crab_social_60fps.mp4",
        ],
        stdin=sp.PIPE,
    ) as p:
        for i in range(600):
            p.stdin.write(render(i).tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError("Encoding failed")


if __name__ == "__main__":
    main()
