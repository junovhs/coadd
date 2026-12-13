"""Regrade cached bands with a continuous CFHT base and tapered space detail."""

import argparse
import json
import shutil
from pathlib import Path

import numpy as np
from astropy.io import fits
from build_crab_backdrop import N, grid, save, write_json
from PIL import Image
from scipy import ndimage as nd

# Display coefficients only, in RGB order. Preserve linear mosaics separately.
MIX = {
    "u": (0.018, 0.085, 0.23),
    "g": (0.025, 0.106, 0.16),
    "r": (0.17, 0.07, 0.02),
    "f502n": (0.03, 0.41, 0.54),
    "f631n": (0.4, 0.20, 0.025),
    "f673n": (0.97, 0.40, 0.07),
    "f162m": (0.14, 0.41, 0.66),
    "f480m": (0.19, 0.16, 0.12),
    "f560w": (0.09, 0.065, 0.04),
    "f1130w": (0.14, 0.075, 0.03),
    "f1800w": (0.21, 0.10, 0.035),
    "f2100w": (0.19, 0.08, 0.025),
}


def grade(root, step):
    n = N // step
    scale = 16 // step
    canvas = np.zeros((3, n, n), "f4")
    limits = {}
    for band, weights in MIX.items():
        a = fits.getdata(root / "bands" / f"{band}.fits")[::step, ::step].astype("f4")
        small = a[::scale, ::scale]
        lo, hi = np.nanpercentile(small, [3, 99.8])
        limits[band] = [float(lo), float(hi)]
        if len(band) == 1:
            assert np.isfinite(a).all()
            signal = np.arcsinh(4 * np.maximum((a - lo) / (hi - lo), 0)) / np.arcsinh(
                4.0
            )
        else:
            # Normalized convolution estimates the local pedestal independently
            # of irregular exposure boundaries. Smoothly taper inside the footprint.
            valid = np.isfinite(small)

            def smooth(values):
                return nd.gaussian_filter(values.astype("f4"), 24, mode="nearest")

            pedestal = smooth(np.nan_to_num(small)) / np.maximum(smooth(valid), 1e-6)
            support = nd.binary_closing(valid, iterations=3, border_value=1)
            support &= nd.maximum_filter(valid, 7)
            dist = nd.distance_transform_edt(support)
            mask = nd.gaussian_filter(
                np.sin(np.minimum((dist - 4).clip(0) / 42, 1) * np.pi / 2) ** 2, 3
            )

            def grow(field):
                return nd.affine_transform(
                    field,
                    np.eye(2) / scale,
                    output_shape=(n, n),
                    output="f4",
                    mode="nearest",
                    order=1,
                )

            delta = (a - grow(pedestal)) / (hi - lo)
            signal = np.nan_to_num(delta) * grow(mask)
            signal = np.maximum(signal, 0) + 0.23 * np.minimum(signal, 0)
        for c, w in zip(canvas, weights):
            c += np.float32(w) * signal
        print(band, flush=True)
    np.maximum(canvas, 0, out=canvas)
    canvas[:] = np.tanh(canvas * 1.28)
    if step > 1:
        Image.fromarray(
            np.rint(canvas[:, ::-1].transpose(1, 2, 0) * 255).astype("uint8")
        ).save(root / "blend_test.png")
        return
    out = root / "coadd_crab_backdrop"
    original = root / "original_builder"
    if not original.exists():
        original.mkdir()
        shutil.copytree(out, original / out.name)
        shutil.copyfile(root / "provenance.json", original / "provenance.json")
    out.mkdir(exist_ok=True)
    for b, a in zip("rgb", canvas):
        save(out / f"base_{b}.fits", a, grid(N), b, "relative")
    shutil.copyfile(
        original / out.name / "lightfield-project.json", out / "lightfield-project.json"
    )
    info = json.loads((original / "provenance.json").read_text())
    info.update(rgb_weights=MIX, display_limits=limits, grade="grade_crab_backdrop.py")
    write_json(root / "provenance.json", info)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path.home() / "crab")
    p.add_argument("--preview", action="store_true")
    args = p.parse_args()
    grade(args.out, 8 if args.preview else 1)
