"""Render a fixed 80″ field from a read-only, square, north-up Studio export.

python scripts/render_crab_animation.py --hero graded.png --epochs ~/crab/crab_acs_epochs --out ~/crab
Use --check-only to write just the verification sheet. Requires Pillow, OpenCV,
NumPy, astropy, ffmpeg, gifsicle and Inter Display Bold (override with --font).
"""

import argparse
import csv
import subprocess as sp
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from astropy.io import fits
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SIZE = 1080
AMBER = "#F5B242"
SILVER = "#C6CED8"
WHITE = "#FFFFFF"
LY = 206264.806 / 6500  # arcsec per light-year
SPAN = 80.0
TOTAL = 3 * 10 * 5
CHECKS = [0, 15, 30, 49, 50, TOTAL - 1]


def epoch_index(i):
    return (i // 5) % 10


def blue_amber(paths):
    """Optional illustrative two-band stretch. No line-flux interpretation."""
    y, x = np.mgrid[:768, :768]
    ring = np.hypot(x - 383.5, y - 383.5) / 384
    mask = (ring > 0.68) & (ring < 0.97)
    for path in paths:
        with fits.open(path) as h:
            green = h["F550M"].data[::-1].astype("f4")
            broad = h["F606W_I"].data[::-1].astype("f4")
        # Rough continuum count-rate ratio in these visits. Remove only
        # the per-visit sky pedestal measured well outside the pulsar.
        excess = broad - 4.15 * green
        excess -= np.median(excess[mask])
        blue = np.clip((green + 0.016) / 0.24, 0, 2)
        amber = np.clip((excess - 0.075) / 0.78, 0, 2)
        yield np.stack(
            [
                6 + 112 * blue**1.5 + 256 * amber**0.72,
                13 + 178 * blue + 154 * amber**0.82,
                23 + 210 * blue**0.85 + 55 * amber,
            ],
            axis=-1,
        ).clip(0, 255)


def integrate(colors, patch):
    """Match the spatially varying background once, preserving each measured visit."""
    ref = np.median(colors, axis=0)

    def low(image):
        small = cv2.resize(image, (96, 96), interpolation=cv2.INTER_AREA)
        return cv2.resize(
            cv2.GaussianBlur(small, (0, 0), 7),
            (768, 768),
            interpolation=cv2.INTER_CUBIC,
        )

    # Keep the broad illumination of the wide field. Use the same correction
    # at each date so the pulsar and moving wisps never drive the grade.
    delta = low(patch.astype("f4") - ref)
    y, x = np.mgrid[:768, :768].astype("f4") - 383.5
    radius = (abs(x) ** 4 + abs(y) ** 4) ** 0.25
    weight = (0.5 + 0.5 * np.cos(np.pi * np.clip((radius - 209) / 171, 0, 1)))[
        :, :, None
    ]
    return [
        np.clip(patch + weight * (frame + delta - patch), 0, 255) for frame in colors
    ]


def match(frames, patch):
    """Fixed black level and gains. Only the quiet annulus determines each fit."""
    y, x = np.mgrid[:768, :768]
    r = np.hypot(x - 383.5, y - 383.5) / 384
    ring = (r > 0.68) & (r < 0.97)
    ref = np.median(frames, axis=0)
    lo, hi = np.percentile(ref[ring], [5, 94])
    quiet = ring & (ref >= lo) & (ref <= hi)
    quiet &= np.std(frames, axis=0) < np.percentile(
        np.std(frames[:, quiet], axis=0), 80
    )

    # Robust regression on corresponding quantiles avoids fitting displaced
    # stars and expanding filaments pixel-for-pixel across different years.
    def fit(src, dst):
        q = np.arange(3, 98)
        u, v = [np.percentile(a[quiet], q) for a in (src, dst)]
        if np.ptp(u) < 1e-8:
            raise ValueError("No contrast in ACS ring")
        m = np.c_[u, np.ones_like(u)]
        weights = np.ones_like(u)
        for _ in range(5):
            p = np.linalg.lstsq(m * weights[:, None], v * weights, rcond=None)[0]
            err = np.abs(m @ p - v)
            weights = np.sqrt(np.minimum(1, 1.5 * np.median(err) / (err + 1e-9) + 1e-6))
        return p.astype("f4")

    rgb = np.array([fit(ref, c) for c in patch.transpose(2, 0, 1)])
    alpha = (0.5 + 0.5 * np.cos(np.pi * np.clip((r - 0.70) / 0.30, 0, 1))).astype("f4")
    result = []
    for f in frames:
        gain, offset = fit(f, ref)
        intensity = f * gain + offset
        color = intensity[:, :, None] * rgb[:, 0] + rgb[:, 1]
        result.append(np.clip(color, 0, 255) * alpha[:, :, None])
    return result, alpha


def sample(img, span, side, output, border=cv2.BORDER_REPLICATE):
    scale = span / side * len(img) / output
    offset = (len(img) - 1 - scale * (output - 1)) / 2
    return cv2.warpAffine(
        img,
        np.array([[scale, 0, offset], [0, scale, offset]]),
        (output, output),
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        borderMode=border,
    )


def hud(image, date, font):
    art = Image.new("RGBA", image.size)
    d = ImageDraw.Draw(art)

    def label(x, y, s, size, color=WHITE, track=0):
        face = ImageFont.truetype(str(font), size)
        if not track:
            d.text((x, y), s, font=face, fill=color, anchor="ls")
        else:
            for c in s:
                d.text((x, y), c, font=face, fill=color, anchor="ls")
                x += face.getlength(c) + track

    d.rectangle((60, 59, 63, 167), fill=AMBER)
    label(84, 77, "HUBBLE ACS · 80 DAYS OF MOTION", 20, WHITE, 2)
    label(82, 134, "Ripples in the Crab Nebula", 54)
    label(
        84, 166, "6,500 light-years away  ·  Static outer field, 2019–2024", 24, SILVER
    )
    length = round(SIZE * LY / SPAN)
    d.rectangle((60, 1012, 60 + length - 1, 1015), fill=WHITE)
    label(60, 997, "1 light-year", 22)
    label(858, 993, date.isoformat(), 29)
    d.line((616, 1014, 1018, 1014), fill=SILVER, width=3)
    end = 616 + round(402 * (date - date.replace(month=9, day=6)).days / 80)
    d.line((616, 1014, end, 1014), fill=AMBER, width=4)
    d.ellipse((end - 7, 1007, end + 7, 1021), fill=AMBER)
    shadow = Image.new("RGBA", image.size)
    shadow.putalpha(
        art.getchannel("A")
        .filter(ImageFilter.MaxFilter(5))
        .filter(ImageFilter.GaussianBlur(5))
    )
    image.paste(shadow, (0, 2), shadow)
    image.paste(art, (0, 0), art)
    return image


def prepare(args):
    from datetime import date

    hero = cv2.imread(str(args.hero), cv2.IMREAD_UNCHANGED)
    if hero is None or hero.ndim != 3 or hero.shape[0] != hero.shape[1]:
        raise ValueError("Expected a square full-field RGB export")
    hero = cv2.cvtColor(hero, cv2.COLOR_BGR2RGB)
    if hero.dtype == np.uint16:
        hero = np.rint(hero / 257).astype("uint8")
    with (args.epochs / "crab_acs_epochs.csv").open() as f:
        rows = list(csv.DictReader(f))
    dates = [date.fromisoformat(r["start_utc"][:10]) for r in rows]
    if (
        len(rows) != 10
        or sorted(set(dates)) != dates
        or dates[0] != date(2005, 9, 6)
        or dates[-1] != date(2005, 11, 25)
        or not all(float(r["rms_px"]) < 0.1 for r in rows)
    ):
        raise ValueError("Expected ten ordered, registered ACS visits")
    frames = np.array(
        [fits.getdata(args.epochs / (r["file"] + ".fits"), 0)[::-1] for r in rows],
        dtype="f4",
    )
    if frames.shape != (10, 768, 768) or not np.isfinite(frames).all():
        raise ValueError("Invalid ACS stack")
    patch = sample(hero, 40.32, 420, 768).astype("f4")
    if args.blue_amber:
        colors = list(blue_amber(args.epochs / (row["file"] + ".fits") for row in rows))
        core = [c - patch for c in integrate(colors, patch)]
        alpha = np.zeros((768, 768), "f4")
    else:
        core, alpha = match(frames, patch)
    # One spatial transform for the entire sequence. Only the core and date change.
    base = sample(hero, SPAN, 420, SIZE)
    a = sample(alpha, SPAN, 40.32, SIZE, cv2.BORDER_CONSTANT)[:, :, None]
    background = base * (1 - a)
    from functools import lru_cache

    @lru_cache(maxsize=10)
    def composite(k):
        rgb = sample(core[k], SPAN, 40.32, SIZE, cv2.BORDER_CONSTANT)
        frame = np.rint(background + rgb).clip(0, 255).astype("uint8")
        image = Image.fromarray(frame)
        return hud(image, dates[k], args.font) if args.hud else image

    def render(i):
        return composite(epoch_index(i))

    return render


def encode(args, render):
    movie = args.out / "crab_80day_1080.mp4"
    gif = args.out / "crab_80day_reddit.gif"
    with TemporaryDirectory(dir=args.out) as tmp:
        work = Path(tmp)
        with sp.Popen(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-s",
                "1080x1080",
                "-r",
                "20",
                "-i",
                "-",
                "-c:v",
                "libx264",
                "-crf",
                "16",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                work / movie.name,
            ],
            stdin=sp.PIPE,
        ) as proc:
            for i in range(TOTAL):
                proc.stdin.write(render(i).tobytes())
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("H.264 encoding failed")
        (work / movie.name).replace(movie)
        for colors in (256, 192, 128, 96, 64, 48, 32, 16):
            graph = (
                f"scale=720:720:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff:max_colors={colors}"
                "[p];[b][p]paletteuse=dither=none:diff_mode=rectangle"
            )
            sp.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-i",
                    movie,
                    "-filter_complex",
                    graph,
                    "-loop",
                    "0",
                    work / "raw.gif",
                ],
                check=True,
            )
            sp.run(
                ["gifsicle", "-O3", work / "raw.gif", "-o", work / gif.name], check=True
            )
            if (work / gif.name).stat().st_size < 20_000_000:
                (work / gif.name).replace(gif)
                return
        raise RuntimeError("GIF exceeds 20 MB")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--hero", type=Path, required=True)
    p.add_argument("--epochs", type=Path, required=True)
    p.add_argument("--out", type=Path, default=Path.cwd())
    p.add_argument(
        "--font", type=Path, default=Path.home() / "crab/InterDisplay-Bold.ttf"
    )
    p.add_argument(
        "--blue-amber",
        action="store_true",
        help="Keep ACS two-band color in the core and match the hero at the edge",
    )
    p.add_argument("--hud", action="store_true", help="Add title and date graphics")
    p.add_argument("--check-only", action="store_true")
    args = p.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    render = prepare(args)
    sheet = Image.new("RGB", (3 * SIZE, 2 * SIZE))
    for j, i in enumerate(CHECKS):
        sheet.paste(render(i), (j % 3 * SIZE, j // 3 * SIZE))
    sheet.save(args.out / "verify_crab_keyframes.png")
    if not args.check_only:
        encode(args, render)
