"""Full-field Crab display masters built from the local FITS package and ACS visits."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from astropy.io import fits
from build_crab_backdrop import grid, save
from render_crab_animation import blue_amber

BOX = np.s_[3616:4384, 3616:4384]


def grade(rgb):
    """A single continuous transfer for the entire scene, RGB in [0,1]."""
    red, green, blue = cv2.split(rgb)
    y = 0.24 * red + 0.58 * green + 0.18 * blue
    warm = np.maximum(red - blue, 0)
    cool = np.maximum(blue - red, 0)
    color = cv2.merge(
        [
            red + 0.20 * warm - 0.21 * cool,
            green + 0.13 * warm + 0.12 * cool,
            blue + 0.18 * cool - 0.34 * warm,
        ]
    )
    # Deep sky, open midtones and a gentle shoulder.
    color = np.maximum(color, 0.12 * y[..., None])
    return np.clip(
        color * (1.07 + 0.13 * np.tanh(7 * (y - 0.135)) - 0.30 * y)[..., None], 0, 1
    )


def read_field(root, step=1):
    folder = root / "coadd_crab_backdrop"
    return grade(
        np.stack(
            [fits.getdata(folder / f"base_{b}.fits")[::-step, ::step] for b in "rgb"],
            axis=-1,
        ).astype("f4")
    )


def png(path, img):
    assert cv2.imwrite(
        str(path),
        np.rint(img[:, :, ::-1] * 65535).clip(0, 65535).astype("uint16"),
        [cv2.IMWRITE_PNG_COMPRESSION, 1],
    )


def main(root, preview):
    out = root / "graded"
    out.mkdir(exist_ok=True)
    files = sorted((root / "crab_acs_epochs").glob("*.fits"))
    assert len(files) == 10
    root = out / "support"
    if preview:
        field = read_field(root, 8)
        png(out / "wide_test.png", field)
        field = grade(
            np.stack(
                [
                    fits.getdata(root / "coadd_crab_backdrop" / f"base_{b}.fits")[::-1][
                        3200:4800, 3200:4800
                    ]
                    for b in "rgb"
                ],
                axis=-1,
            ).astype("f4")
        )
        box = np.s_[416:1184, 416:1184]
    else:
        field = np.empty((8000, 8000, 3), "f4")
        for i, b in enumerate("rgb"):
            field[:, :, i] = fits.getdata(
                root / "coadd_crab_backdrop" / f"base_{b}.fits"
            )[::-1]
        for j in range(0, 8000, 256):
            field[j : j + 256] = grade(field[j : j + 256])
        box = BOX
    from render_crab_animation import integrate

    cores = integrate(list(blue_amber(files)), field[box] * 255)
    if preview:
        field[box] = cores[0] / 255
        png(
            out / "test.png",
            cv2.resize(field, (800, 800), interpolation=cv2.INTER_AREA),
        )
        return
    from crab_playback import masters

    studio = out / "coadd_crab_backdrop"
    studio.mkdir(exist_ok=True)
    field[box] = cores[0] / 255
    for b, plane in zip("rgb", field.transpose(2, 0, 1)):
        save(studio / f"base_{b}.fits", plane[::-1].copy(), grid(8000), b, "relative")
    doc = json.loads((root / "coadd_crab_backdrop/lightfield-project.json").read_text())
    doc.update(
        id="crab-blue-gold",
        name="Crab Nebula · Blue and Gold",
        subtitle="Hubble ACS · 6 Sep 2005 core · CFHT, Hubble and Webb outer field",
        credit=doc["credit"] + " · NASA/ESA HST ACS 10526",
    )
    (studio / "lightfield-project.json").write_text(json.dumps(doc, indent=2))
    png(
        out / "portrait.png",
        cv2.resize(field, (1600, 1600), interpolation=cv2.INTER_AREA),
    )
    masters(out, field, cores)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.home() / "crab")
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    main(args.root, args.preview)
