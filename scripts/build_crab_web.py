"""Package the finished Crab master for the tiled Spotlight viewer."""
import argparse
import shutil
from pathlib import Path
from PIL import Image, GifImagePlugin
from crab_camera import load
from crab_film_gif import render_gif


def gif(path, scene, frames):
    # One global palette keeps the stationary field identical on each pass.
    samples = scene.resize((1600, 1600))
    samples.paste(frames[0].resize((400, 400)), (0, 0))
    palette = samples.quantize(128)

    def indexed(image):
        return image.quantize(palette=palette, dither=Image.Dither.NONE)

    first = indexed(scene)
    with path.open("wb") as out:
        out.writelines(GifImagePlugin.getheader(first, info={"loop": 0, "optimize": False})[0])
        out.writelines(GifImagePlugin.getdata(first, duration=250, disposal=1))
        for patch in frames[1:]:
            out.writelines(GifImagePlugin.getdata(indexed(patch), (3616, 3616), duration=250, disposal=1))
        out.write(b";")
    with Image.open(path) as check:
        assert check.size == scene.size and check.n_frames == 10 and check.info["loop"] == 0


def build(folder, dest):
    dest.mkdir(exist_ok=True, parents=True)
    render_gif(folder.parent, dest / "film.gif")
    base, crops = load(folder)
    scene = Image.fromarray(base)
    frames = [Image.fromarray(c) for c in crops]
    shutil.copyfile(folder / "crab_80day_reddit.gif", dest / "closeup.gif")
    csv = (folder.parent / "crab_acs_epochs/crab_acs_epochs.csv").read_text()
    (dest / "visits.csv").write_text(csv)
    Image.open(folder / "bands_check.png").save(dest / "cleanup.webp", quality=94)
    for i, frame in enumerate(frames):
        frame.save(dest / f"visit-{i}.webp", quality=95)
    for n in (8000, 4096, 2160, 1440):
        img = scene if n == 8000 else scene.resize((n, n), Image.Resampling.LANCZOS)
        img.save(dest / f"crab-{n}.jpg", quality=94, subsampling=0, optimize=True)
    for n, name in [(1600, "portrait"), (640, "cover")]:
        scene.resize((n, n), Image.Resampling.LANCZOS).save(dest / f"{name}.webp", quality=90)
    gif(dest / "crab-8000.gif", scene, frames)
    for level in range(14):
        directory = dest / "tiles" / str(level)
        directory.mkdir(parents=True, exist_ok=True)
        scale = 2 ** (13 - level)
        n = (8000 + scale - 1) // scale
        img = scene if n == 8000 else scene.resize((n, n), Image.Resampling.LANCZOS)
        for x in range(0, n, 512):
            for y in range(0, n, 512):
                tile = img.crop((max(x-1, 0), max(y-1, 0), min(n, x+513), min(n, y+513)))
                tile.save(directory / f"{x//512}_{y//512}.webp", quality=90)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder, Path("docs/deep-dives/assets/crab"))
