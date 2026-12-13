"""Build text-free playback copies directly from the 8K animated PNG."""

import argparse
import subprocess as sp
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from render_crab_animation import CHECKS, encode


def sample(a, side, size):
    scale = side / 8000 * len(a) / size
    shift = (len(a) - 1 - scale * (size - 1)) / 2
    return cv2.warpAffine(
        a,
        np.array([[scale, 0, shift], [0, scale, shift]]),
        (size, size),
        flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REFLECT,
    )


def load(out):
    with Image.open(out / "Crab_8000.apng") as img:
        assert img.n_frames == 10 and img.size == (8000, 8000)
        base = np.array(img.convert("RGB"))
        crops = []
        for k in range(10):
            img.seek(k)
            assert img.info["duration"] == 250
            crops.append(np.array(img.crop((3616, 3616, 4384, 4384)).convert("RGB")))
    return base, crops


def fixed(args, base, crops):
    frames = []
    for a in crops:
        base[3616:4384, 3616:4384] = a
        frames.append(Image.fromarray(sample(base, 80 / 0.0525, 1080)))

    def render(i):
        return frames[(i // 5) % 10]

    sheet = Image.new("RGB", (3240, 2160))
    for j, i in enumerate(CHECKS):
        sheet.paste(render(i), (j % 3 * 1080, j // 3 * 1080))
    sheet.save(args.out / "verify_crab_keyframes.png")
    encode(args, render)


def camera(out, base, crops):
    size = 1440
    # Interpolate only the spatial sampling scale within a single measured date.
    with sp.Popen(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-s",
            f"{size}x{size}",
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
            "-preset",
            "fast",
            "-crf",
            "15",
            "-pix_fmt",
            "yuv420p",
            "-colorspace",
            "bt709",
            "-color_trc",
            "bt709",
            "-color_primaries",
            "bt709",
            "-movflags",
            "+faststart",
            out / "Crab_dive_60fps.mp4",
        ],
        stdin=sp.PIPE,
    ) as proc:
        for i in range(900):
            t = min(i / 600, 1)
            ease = t**3 * (10 - 15 * t + 6 * t * t)
            side = 8000 * (52 / 420) ** ease
            if i % 15 == 0:
                base[3616:4384, 3616:4384] = crops[(i // 15) % 10]
                levels = [base]
                while len(levels[-1]) > size and side > size:
                    levels.append(cv2.pyrDown(levels[-1]))
            lod = max(0, np.log2(side / size))
            j = int(lod)
            if i < 600 or i % 15 == 0:
                frame = sample(levels[j], side, size)
                if lod > j:
                    frame = cv2.addWeighted(
                        frame,
                        1 - (lod - j),
                        sample(levels[j + 1], side, size),
                        lod - j,
                        0,
                    )
            proc.stdin.write(memoryview(frame).cast("B"))
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Camera encode failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path.home() / "crab/graded")
    args = parser.parse_args()
    cv2.setNumThreads(4)
    field, patches = load(args.out)
    fixed(args, field, patches)
    camera(args.out, field, patches)
