"""Render the motion graphics straight from the Crab master, before video compression."""
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

import cv2
from PIL import Image

from crab_social import prepare, TOTAL, S, FPS


def render_gif(root, dest, size=760, loss=35):
    cv2.setNumThreads(4)
    render = prepare(root)
    filters = (
        f"scale={size}:{size}:flags=lanczos,split[a][b];"
        "[a]palettegen=stats_mode=diff[p];"
        "[b][p]paletteuse=dither=none:diff_mode=rectangle"
    )
    with TemporaryDirectory() as tmp:
        raw = Path(tmp) / "film.gif"
        cmd = [
            "ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{S}x{S}", "-r", "20", "-i", "-", "-vf", filters,
            "-loop", "0", raw,
        ]
        with sp.Popen(cmd, stdin=sp.PIPE) as proc:
            for i in range(0, TOTAL, FPS // 20):
                proc.stdin.write(render(i).tobytes())
        if proc.returncode:
            raise RuntimeError("GIF encoding failed")
        sp.run(["gifsicle", "-O3", f"--lossy={loss}", raw, "-o", dest], check=True)
        with Image.open(dest) as gif:
            assert gif.info["loop"] == 0 and gif.size == (size, size)
            # Gifsicle merges adjacent identical frames into longer holds.
            elapsed = 0
            for i in range(gif.n_frames):
                gif.seek(i)
                assert gif.info["duration"] % 50 == 0
                elapsed += gif.info["duration"]
            assert elapsed == TOTAL * 1000 // FPS
        if dest.stat().st_size > 25 * 1024 * 1024:
            raise ValueError("Film exceeds the Pages per-file limit")


if __name__ == "__main__":
    render_gif(Path.home() / "crab", Path("docs/deep-dives/assets/crab/film.gif"))
