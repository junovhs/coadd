"""Write the coadd Studio folder for the HH 1008 8K frame (drag it onto Studio).

Same layout as sidequest/bhr-71 (grade.py --studio):
  observation.f32  1920 x 1080 x 4 float32 (red, green, blue, luminance), top row first
  native-vis.f32   7680 x 4320 float32 luminance, the full-resolution 8K frame
  observation.json metadata; native-repair.bin empty (repairs are baked in)
  fits/<filter>.fits  each cleaned band on the 8K frame, float32 MJy/sr, with WCS

The colour planes are linear mixes of the cleaned bands (clean.py), sky-subtracted
and scaled so the 99.9th luminance percentile sits near 1.4 like the BHR 71 pack:
  red   = 0.055 F162M + 0.67 F444W + 1.00 F470N              (warm dust + H2)
  green = 0.18 F162M + 0.78 F164N + 0.54 F444W + 0.13 F470N  ([Fe II] + dust)
  blue  = 1.65 F162M + 0.80 F164N + 0.078 F444W + 0.035 F470N (stars, 1.6 um)
These are the render.py weights before its tone curve, so Studio starts from the
same color balance as 8K.png. Colour planes are smoothed by 3 native pixels.
"""

import json
from pathlib import Path

import cv2
import numpy as np
from astropy.io import fits
from astropy.wcs import WCS

from common import out
from fetch import files

DEST = Path("../.work/studio/hh-1008")
ROWS, COLS = slice(200, 4520), slice(3010, 10690)  # the 8K wallpaper frame
SKY = (1.08, 1.49, 2.05, 1.58)
MIX = np.array(
    [
        [0.055, 0.0, 0.67, 1.00],
        [0.18, 0.78, 0.54, 0.13],
        [1.65, 0.80, 0.078, 0.035],
    ],
    "f",
)
LUMA = np.array([0.27, 0.54, 0.19], "f")
CHROMA_SIGMA = 3


NAMES = ("F162M", "F164N", "F444W", "F470N")


def write_fits():
    """Native FITS orientation (row 0 = bottom), i.e. the oriented crop flipped back."""
    (DEST / "fits").mkdir(exist_ok=True)
    head = fits.getheader(out / "cache" / files[0], 1)
    H = 4732
    y0, y1 = H - ROWS.stop, H - ROWS.start
    wcs = WCS(head).slice((slice(y0, y1), COLS))
    for k, name in enumerate(NAMES):
        a = np.load(out / "clean" / f"clean{k}.npy", mmap_mode="r")[ROWS, COLS][::-1]
        h = wcs.to_header()
        h["BUNIT"] = "MJy/sr"
        h["FILTER"] = name
        h["TELESCOP"] = "JWST"
        h["INSTRUME"] = "NIRCAM"
        h["PROGRAM"] = "5408"
        h["OBSERVTN"] = "20"
        h["HISTORY"] = "Webb i2d resampled to the F162M grid; holes restacked from CRF exposures,"
        h["HISTORY"] = "remaining holes interpolated, diffraction spikes and ghosts removed (clean.py)."
        h["HISTORY"] = "Flags: results/hh1008/clean/flags.png, sibling*.npy; log clean.json."
        fits.PrimaryHDU(np.ascontiguousarray(a, ">f4"), h).writeto(DEST / "fits" / f"{name}.fits", overwrite=True)


def planes():
    bands = []
    for k in range(4):
        a = np.load(out / "clean" / f"clean{k}.npy", mmap_mode="r")[ROWS, COLS]
        bands.append(np.nan_to_num(np.asarray(a, "f") - SKY[k]))
    rgb = [sum(MIX[c, k] * bands[k] for k in range(4)) for c in range(3)]
    return rgb


if __name__ == "__main__":
    DEST.mkdir(parents=True, exist_ok=True)
    rgb = planes()
    lum = sum(LUMA[c] * rgb[c] for c in range(3))
    scale = 1.4 / float(np.percentile(lum[::4, ::4], 99.9))
    lum *= scale
    h, w = lum.shape
    lum.astype("<f4").tofile(DEST / "native-vis.f32")
    pw, ph = w // 4, h // 4
    preview = np.zeros((ph, pw, 4), "<f4")
    for c in range(3):
        soft = cv2.GaussianBlur(rgb[c] * scale, (0, 0), CHROMA_SIGMA)
        preview[..., c] = cv2.resize(soft, (pw, ph), interpolation=cv2.INTER_AREA)
    preview[..., 3] = cv2.resize(lum, (pw, ph), interpolation=cv2.INTER_AREA)
    preview.tofile(DEST / "observation.f32")
    (DEST / "native-repair.bin").write_bytes(b"")
    p = preview[..., 3]
    noise = 1.4826 * np.median(np.abs(p - np.median(p)))
    meta = {
        "slug": "hh-1008",
        "target": "HH 1008 · G287.73−0.92",
        "subtitle": "Carina South Pillars · 4.0′ × 2.2′ · Webb NIRCam 1.6–4.7 µm",
        "width": pw,
        "height": ph,
        "parent_pixels": [w, h],
        "luminanceLayer": 3,
        "skyStep": float(round(noise, 6)),
        "balancedDetail": 86,
        "note": "Webb program 5408 obs 20 · F162M grid 0.031″/px · north points right",
        "source": "https://www.stsci.edu/jwst-program-info/download/jwst/pdf/5408/",
        "reference": "https://doi.org/10.1093/mnras/stx1489",
        "referenceLabel": "Reiter et al. (2017)",
        "layers": [
            {"filter": "F470N+F444W", "label": "4.4–4.7 µm dust + H₂ · red", "color": "#ef9990"},
            {"filter": "F164N+F444W", "label": "1.64 µm [Fe II] + dust · green", "color": "#97c8a1"},
            {"filter": "F162M+F164N", "label": "1.6 µm stars · blue", "color": "#91b6ec"},
            {"filter": "Luminance", "label": "native detail", "color": "#d9dce3"},
        ],
    }
    (DEST / "observation.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    write_fits()
    (DEST / "README.txt").write_text(Path("STUDIO_PACK.txt").read_text())
    print("studio pack", DEST.resolve(), pw, ph, w, h, "scale", scale, "noise", noise, flush=True)
