"""Social cut, 30 fps. Run after grade.py --render."""

from pathlib import Path
import subprocess
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

cache = Path("cache")
names = ["optical", "f200w", "f360m", "jwst_ir"]
beats = [
    ("A hole in the sky?", "DECam  ·  griz  ·  0.48–0.92 µm"),
    ("Stars behind the dust", "Webb  ·  F200W  ·  2.0 µm"),
    ("Two buried stars", "Webb  ·  F360M  ·  3.6 µm"),
    ("Twin outflows", "Webb  ·  F480M + 3  ·  4.8 µm"),
]
W, H = 2160, 1856
fps = 30
end = 300
cv2.setNumThreads(4)


def font(names, size):
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    raise OSError("No caption font found: " + ", ".join(names))


def hud():
    title = font(["C:/Windows/Fonts/segoeuib.ttf",
                  "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"], 86)
    meta = font(["C:/Windows/Fonts/segoeui.ttf",
                 "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"], 57)
    width = (
        max(
            int(font.getlength(line))
            for beat in beats
            for line, font in zip(beat, [title, meta])
        )
        + 84
    )
    cards = []
    for headline, readout in beats:
        card = Image.new("RGB", (width, 226), "#0c0e12")
        draw = ImageDraw.Draw(card)
        draw.rectangle((0, 140, width, 226), fill="#1a1c21")
        draw.text((39, 96), headline, font=title, anchor="ls", fill="#fafafa")
        draw.text((41, 201), readout, font=meta, anchor="ls", fill="#bfc2c8")
        cards.append(np.asarray(card))
    return cards


def render():
    imgs = [
        cv2.resize(
            np.load(cache / (n + "-video.npy")), (W, H), interpolation=cv2.INTER_AREA
        )
        for n in names
    ]
    # Fade broad optical profiles slightly faster than the underlying scene.
    detail = [
        cv2.subtract(a, cv2.GaussianBlur(a, (13, 13), 2.6), dtype=cv2.CV_16S)
        for a in imgs[:2]
    ]
    diff = cv2.subtract(detail[1], detail[0])
    cards = hud()
    path = cache / "masters" / "bhr71_wavelengths.mp4"
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-vf",
        "scale=out_color_matrix=bt709,format=yuv420p",
        "-c:v",
        "libx264",
        "-threads",
        "6",
        "-preset",
        "medium",
        "-crf",
        "15",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_primaries",
        "bt709",
        "-movflags",
        "+faststart",
        "-an",
        str(path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(end):
        if i < 78:
            u = i / 78
            frame = cv2.addWeighted(imgs[0], 1 - u, imgs[1], u, 0)
            frame = cv2.addWeighted(
                frame, 1, diff, 0.14 * 4 * u * (1 - u), 0, dtype=cv2.CV_8U
            )
        elif i < 228:
            k = 1 + (i - 78) // 75
            u = ((i - 78) % 75) / 75
            u = u * u * (3 - 2 * u)
            frame = cv2.addWeighted(imgs[k], 1 - u, imgs[k + 1], u, 0)
        elif i <= 295:
            frame = imgs[3].copy()
        else:
            u = (i - 295) / 5
            frame = cv2.addWeighted(imgs[3], 1 - u, imgs[0], u, 0)
        beat = sum(i >= j for j in (43, 116, 191))
        card = cards[beat]
        if i >= 298:
            card = cards[0]
        frame[: card.shape[0], : card.shape[1]] = card
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("Encoding failed")


if __name__ == "__main__":
    render()
