"""Deep Zoom tiles for the web viewer. Run after grade.py --render.

Webb layers are tiled at the native F200W grid. DECam has ~8x coarser pixels,
so the optical layer is tiled at a reduced size; the viewer stretches every
layer to the same frame, so registration is preserved.
"""

from pathlib import Path
import shutil
import numpy as np
import cv2

cache = Path("cache")
web = Path("../../docs/deep-dives/assets/bhr-71")
TILE, OVERLAP, QUALITY, FULL_QUALITY = 512, 1, 84, 82
sizes = {"optical": 4096, "f200w": None, "f360m": None, "jwst_ir": None}


def tiles(name, width):
    img = cv2.imread(str(cache / "masters" / f"bhr71_{name}.png"), cv2.IMREAD_UNCHANGED)
    assert img is not None and img.dtype == np.uint16, name
    # Random dither to 8 bits so the dark sky does not band.
    noise = np.random.default_rng(71).random(img.shape[:2], np.float32)[:, :, None]
    full = np.clip(img.astype(np.float32) / 257 + noise - 0.5, 0, 255).astype(np.uint8)
    del noise
    # Full-resolution download, kept under the site's 25 MB asset limit.
    for q in (FULL_QUALITY, 74, 66):
        assert cv2.imwrite(str(web / f"{name}-full.webp"), full, [cv2.IMWRITE_WEBP_QUALITY, q])
        if (web / f"{name}-full.webp").stat().st_size < 24 << 20:
            break
    print(name, "full webp q", q, (web / f"{name}-full.webp").stat().st_size >> 20, "MB", flush=True)
    img = full
    if width and width < img.shape[1]:
        h = round(img.shape[0] * width / img.shape[1])
        img = cv2.resize(img, (width, h), interpolation=cv2.INTER_AREA)
    h, w = img.shape[:2]
    folder = web / f"{name}_files"
    shutil.rmtree(folder, ignore_errors=True)
    top = int(np.ceil(np.log2(max(w, h))))
    level = img
    for z in range(top, -1, -1):
        lh, lw = level.shape[:2]
        (folder / str(z)).mkdir(parents=True)
        for ty in range(0, lh, TILE):
            for tx in range(0, lw, TILE):
                y0, x0 = max(0, ty - OVERLAP), max(0, tx - OVERLAP)
                y1, x1 = min(lh, ty + TILE + OVERLAP), min(lw, tx + TILE + OVERLAP)
                assert cv2.imwrite(
                    str(folder / str(z) / f"{tx // TILE}_{ty // TILE}.webp"),
                    level[y0:y1, x0:x1],
                    [cv2.IMWRITE_WEBP_QUALITY, QUALITY],
                )
        if z:
            level = cv2.resize(
                level,
                (max(1, (lw + 1) // 2), max(1, (lh + 1) // 2)),
                interpolation=cv2.INTER_AREA,
            )
    (web / f"{name}.dzi").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<Image xmlns="http://schemas.microsoft.com/deepzoom/2008" TileSize="{TILE}" '
        f'Overlap="{OVERLAP}" Format="webp">\n  <Size Width="{w}" Height="{h}"/>\n</Image>\n'
    )
    print(name, w, h, sum(f.stat().st_size for f in folder.rglob("*")) >> 20, "MB", flush=True)


if __name__ == "__main__":
    import sys

    for name in sys.argv[1:] or sizes:
        tiles(name, sizes[name])
