"""Reject isolated single-filter spikes in the three display-only WFC3 mosaics."""

import json
from pathlib import Path

import cv2
import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from build_crab_backdrop import grid, save
from grade_crab_backdrop import grade
from scipy.ndimage import map_coordinates


def clean(root):
    out = root / "graded" / "support"
    bands = out / "bands"
    bands.mkdir(exist_ok=True, parents=True)
    names = ["f502n", "f631n", "f673n"]
    for f in (root / "bands").glob("*.fits"):
        if f.stem not in names and not (bands / f.name).exists():
            (bands / f.name).symlink_to(f)
    signals = []
    maps = []
    for name in names:
        plane = fits.getdata(root / "bands" / f"{name}.fits")
        maps.append(plane)
        data = np.nan_to_num(plane.astype("f4"))
        diff = data - cv2.medianBlur(data, 5)
        signals.append(diff)
    report = {}
    kernel = np.ones((3, 3), "uint8")
    for k, (name, a, diff) in enumerate(zip(names, maps, signals)):
        # Star cores have compact positive flux in at least two aligned filters.
        other = np.maximum(signals[k - 1], signals[k - 2])
        corroborated = cv2.dilate(other, kernel) > np.maximum(0.025, 0.15 * diff)
        threshold = [0.014, 0.01, 0.018][k]
        suspect = cv2.dilate((diff > threshold).astype("uint8"), kernel) > 0
        y, x = np.where(suspect)
        world = grid(8000).all_pix2world(np.c_[x, y], 0)
        single = np.zeros(len(x), bool)
        best = np.zeros(len(x), "f4")
        measured = np.zeros(len(x), "f4")
        offsets = json.loads((root / "provenance.json").read_text())["bands"][name][
            "sky_offsets"
        ]
        for sky, f in zip(
            offsets, sorted((root / "cache").glob(f"hst_*_{name}_*.fits")), strict=True
        ):
            with fits.open(f) as h:
                ctx = h["CTX"].data
                points = WCS(h["SCI"].header).all_world2pix(world, 0)
                u, v = np.rint(points).astype(int).T
                ok = (u >= 0) & (v >= 0) & (u < ctx.shape[1]) & (v < ctx.shape[0])
                one = cv2.dilate(
                    (np.bitwise_count(ctx) == 1).astype("uint8"),
                    np.ones((5, 5), "uint8"),
                )
                single[ok] |= one[v[ok], u[ok]] > 0
                # Require independent support throughout the bilinear footprint.
                valid = (np.bitwise_count(ctx) >= 2) & (h["WHT"].data > 0)
                coords = points.T[::-1]
                weight = map_coordinates(
                    np.where(valid, h["WHT"].data, 0), coords, order=1
                )
                supported = (
                    map_coordinates(valid.astype("f4"), coords, order=1) > 0.99999
                )
                sample = map_coordinates(h["SCI"].data, coords, order=1) - sky
                use = supported & (weight > best) & np.isfinite(sample)
                best[use] = weight[use]
                measured[use] = sample[use]
        print(name, len(y), int(single.sum()), flush=True)
        bad = np.zeros(a.shape, "uint8")
        isolated = single & ~corroborated[y, x] & (diff[y, x] > threshold)
        bad[y[isolated], x[isolated]] = 1
        bad = cv2.dilate(bad, kernel).astype(bool) & np.isfinite(a)
        data = a.astype("f4")
        overlap = single & (best > 0) & (bad[y, x] | (a[y, x] - measured > threshold))
        data[y[overlap], x[overlap]] = measured[overlap]
        bad[y[overlap], x[overlap]] = False
        good = np.isfinite(data) & ~bad
        # Estimate only missing display samples using supported same-band neighbors.
        for width in (7, 15, 31):
            weight = cv2.boxFilter(good.astype("f4"), -1, (width, width))
            value = cv2.boxFilter(np.where(good, data, 0), -1, (width, width))
            fill = bad & ~good & (weight > 0.08)
            data[fill] = value[fill] / weight[fill]
            good[fill] = True
        report[name] = {
            "tested": len(x),
            "overlap": int(overlap.sum()),
            "single": int(single.sum()),
            "replaced": int((bad & good).sum()),
        }
        save(bands / f"{name}.fits", data, grid(8000), name, "ELECTRONS/S")
    (out / "cleanup.json").write_text(json.dumps(report, indent=2))
    original = out / "original_builder"
    original.mkdir(exist_ok=True)
    for name in ["provenance.json", "coadd_crab_backdrop"]:
        if not (original / name).exists():
            (original / name).symlink_to(root / name)
    grade(out, 1)


if __name__ == "__main__":
    clean(Path.home() / "crab")
