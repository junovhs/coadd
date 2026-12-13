"""Verify the local bundle and show the full field, footprints and native crops."""

import argparse
import json
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from build_crab_backdrop import CENTER, SCALE, N, products
from PIL import Image, ImageDraw, ImageFont


def verify(root):
    folder = root / "coadd_crab_backdrop"
    info = json.loads((root / "provenance.json").read_text())
    seen = {s["url"] for band in info["bands"].values() for s in band["sources"]}
    assert seen == {u for _, u, _ in products()}
    rgb = np.empty((N, N, 3), "uint8")
    coverage = np.zeros((N, N, 3), "uint8")
    for k, band in enumerate("rgb"):
        path = folder / f"base_{band}.fits"
        assert path.stat().st_size < 260 * 2**20
        with fits.open(path) as h:
            a = h[0].data
            assert h[0].verify_checksum() == 1
            assert a.shape == (N, N) and np.isfinite(a).all()
            w = WCS(h[0].header)
            assert np.allclose(w.wcs.cdelt, [-SCALE / 3600, SCALE / 3600], atol=1e-12)
            assert np.allclose(w.all_world2pix([CENTER], 0), 3999.5)
            rgb[:, :, k] = np.rint(a[::-1] * 255).clip(0, 255)
            print(path.name, path.stat().st_size / 2**20, "MiB")
    for band in info["bands"]:
        channel = 0 if len(band) == 1 else 1 if band.endswith("n") else 2
        with fits.open(root / "bands" / f"{band}.fits") as h:
            assert h[0].verify_checksum() == 1
            coverage[:, :, channel] += np.isfinite(h[0].data[::-1])
    print("Uncovered", int((coverage.sum(axis=2) == 0).sum()))
    print("Corner counts CFHT HST JWST", coverage[np.ix_([0, -1], [0, -1])])
    assert coverage.sum(axis=2).min() > 0
    sheet = Image.new("RGB", (2400, 1960), "#0d1116")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("DejaVuSans.ttf", 26)
    for j, (img, title) in enumerate(
        [
            (rgb, "420″ field   /   North up, east left"),
            (
                coverage * np.array([85, 85, 42], dtype="uint8"),
                "Valid bands   /   Red CFHT   ·   Green Hubble   ·   Blue Webb",
            ),
        ]
    ):
        sheet.paste(
            Image.fromarray(img).resize((1180, 1180), Image.Resampling.LANCZOS),
            (10 + j * 1200, 60),
        )
        draw.text((12 + j * 1200, 14), title, font=font)
    for j, (x, y) in enumerate([(0, 0), (7410, 0), (0, 7410), (7410, 7410)]):
        sheet.paste(Image.fromarray(rgb[y : y + 590, x : x + 590]), (5 + 600 * j, 1300))
        draw.text(
            (10 + 600 * j, 1254), ["NE", "NW", "SE", "SW"][j] + "   /   1:1", font=font
        )
    sheet.save(root / "verify_backdrop_seams.png")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path.home() / "crab")
    verify(p.parse_args().out)
