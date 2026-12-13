#!/usr/bin/env python3
"""Build a local, north-up Crab backdrop for coadd. Python 3.12.

    python -m pip install numpy==2.3.5 astropy==8.0.3 scipy==1.17.0
    python scripts/build_crab_backdrop.py --plan
    python scripts/build_crab_backdrop.py --self-test
    python scripts/build_crab_backdrop.py --out ~/crab

Allow tens of GB outside the checkout. Use a dedicated output directory.
Reruns reuse the cache and replace generated products. Keep provenance.json
and the cache for reproducibility if MAST reprocesses a product in place.
Drop only the coadd_crab_backdrop subfolder into the studio. Sibling bands/
contains 12 linear, WCS-aligned mosaics with NaN off footprint. The RGB grade
is illustrative. No absolute inter-band photometry, proper-motion corrections
or epoch synthesis. Inspect alignment, coverage and residual seams at 1:1.
Overlay each movie opaquely at its own box to replace the later static core.
The target is the supplied ICRS coordinate. The optical frames follow field
stars, while the X-ray frames follow the pile-up centroid. Check a blink
comparison of stars before zooming across the different instruments.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from http.client import IncompleteRead
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time
import urllib.request
import warnings

import astropy
from astropy.io import fits
from astropy.wcs import WCS
import numpy as np
import scipy
from scipy import ndimage as nd
from scipy.interpolate import RectBivariateSpline

N = 8000
CENTER = (83.63308333333333, 22.0145)
SCALE = 0.0525
MAST = "https://mast.stsci.edu/api/v0.1/Download/file?uri=mast:"
CADC = "https://cadc-west-01.canfar.net/raven/files/cadc:CFHT/"
# CADC CAOM Plane/Artifact MD5, CFHT 19AD84 processed MegaPrime images.
MD5 = {
    2433954: "e9ac1ab26417c5686e28a3c5391e04fe",
    2433955: "7663dd930ef2759207306a71383bcffd",
    2433956: "fe6623d70d582caab3dfd028aed6479e",
    2433957: "8b08a0002cac40996569da4d016aa538",
    2433958: "fe891149d1635d06c1c49173d3b28ff9",
    2433959: "d4476663c27923b857aabfa6d5893918",
    2433960: "291f2a228cc3328df68fac181e8fae78",
    2434144: "9d22a14f24902b7e0f6a46144fce6f96",
    2434145: "3aedbd239ee18beb9f067953fabc6647",
    2434146: "1940f4e9537b21c43f4558dab968690f",
    2434147: "137745f6a2dcbf4ed165d78e99c451be",
    2434148: "bcf00482e57695b3ccbd8deb25bd9775",
    2434149: "d45639b67d9f2a0806eba7db2c7d3137",
    2434150: "3eefec15a363a44e95429717dc9fbfdc",
    2434151: "3fc24e9d0803f4cb91fe18642d301250",
    2434152: "dec1681ae95339756add6219eefcf9af",
    2434153: "8a4b351fc693fe858e8fe2772efa6776",
    2434154: "14a667cd6588d9738843dd8f86d8db42",
    2434155: "945aba09a4175dc5ef87f1c1b91680ca",
    2434156: "497a597bd4b6d0d0fcb345e957016c7c",
    2434157: "ccb5d5babd9a36394a1f552258d29ffb",
}


def products():
    for band, start in zip("ugr", (2433954, 2434144, 2434151)):
        for i in range(start, start + 7):
            yield band, CADC + f"{i}p.fits.fz", MD5[i]
    # Six pointings per line. Omit failed continuum visits and partial H-beta.
    for band in ("f502n", "f631n", "f673n"):
        for v in range(1, 7):
            name = f"hst_17500_{v:02}_wfc3_uvis_{band}_if85{v:02}_drc.fits"
            yield band, MAST + "HST/product/" + name, None
    for filt in ("f150w2-f162m", "clear-f480m"):
        name = f"jw01714-o006_t005_nircam_{filt}_i2d.fits"
        yield filt.split("-")[1], MAST + "JWST/product/" + name, None
    for band in ("f560w", "f1130w", "f1800w", "f2100w"):
        name = f"jw01714-o001_t001_miri_{band}_i2d.fits"
        yield band, MAST + "JWST/product/" + name, None


def download(cache, url, expected):
    file = cache / url.rsplit("/", 1)[1]
    tmp = file.with_suffix(".part")
    for attempt in range(4):
        try:
            src = file if file.is_file() else tmp
            if src == tmp:
                request = urllib.request.Request(url, headers={"User-Agent": "coadd-M1/1.0"})
                with urllib.request.urlopen(request, timeout=240) as r, tmp.open("wb") as f:
                    shutil.copyfileobj(r, f, 1024 * 1024)
                    size = r.headers.get("Content-Length")
                    if size and int(size) != f.tell():
                        raise ValueError(f"Short response for {url}")
            with src.open("rb") as f:
                digest = hashlib.file_digest(f, "md5" if expected else "sha256").hexdigest()
            if expected and digest != expected:
                raise ValueError(f"CADC checksum mismatch for {file}")
            with fits.open(src) as hdus:
                last = hdus[-1].fileinfo()
                if len(hdus) < 2 or src.stat().st_size < last["datLoc"] + last["datSpan"]:
                    raise ValueError(f"Incomplete FITS file {src}")
                if not expected and ("SCI" not in hdus or "WHT" not in hdus):
                    raise ValueError(f"Expected SCI and WHT in {src}")
            if src == tmp:
                tmp.replace(file)
            return file, {"url": url, "md5" if expected else "sha256": digest}
        except (OSError, ValueError, IndexError, IncompleteRead):
            tmp.unlink(missing_ok=True)
            if file.exists() or attempt == 3:
                raise
            time.sleep(2 ** (attempt + 1))


def grid(n):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = CENTER
    w.wcs.crpix = [(n + 1) / 2] * 2
    w.wcs.cdelt = [-SCALE / 3600, SCALE / 3600]
    w.wcs.radesys = "ICRS"
    return w


def mapping(src, dst, shape, n):
    """Inverse WCS on a sparse lattice, cross-checked against exact midpoints."""
    axis = np.linspace(0, n - 1, max(5, n // 96 + 1))

    def exact(x, y):
        return src.all_world2pix(*dst.all_pix2world(x, y, 0), 0, quiet=True)

    sx, sy = exact(*np.meshgrid(axis, axis))
    h, w = shape
    if sx.max() < -2 or sx.min() > w + 1 or sy.max() < -2 or sy.min() > h + 1:
        return None
    splines = [RectBivariateSpline(axis, axis, a) for a in (sx, sy)]
    mid = (axis[1:] + axis[:-1]) / 2
    for spline, check in zip(splines, exact(*np.meshgrid(mid, mid))):
        error = np.max(np.abs(spline(mid, mid) - check))
        if not error < 0.005:
            raise ValueError(f"WCS approximation error {error} source pixels")
    return splines


def tiles(n, side=512):
    for i in range(0, n, side):
        for j in range(0, n, side):
            yield slice(i, min(i + side, n)), slice(j, min(j + side, n))


def project(image, weight, splines, out, scale, sky, sat):
    """Bilinear sampling in bounded tiles, excluding edges and invalid weights."""
    h, w = image.shape
    for region in tiles(len(out)):
        y, x = [np.arange(s.start, s.stop) for s in region]
        xx, yy = [s(y, x) for s in splines]
        if xx.max() < 0 or yy.max() < 0 or xx.min() >= w or yy.min() >= h:
            continue
        left, top = max(0, int(xx.min()) - 1), max(0, int(yy.min()) - 1)
        area = np.s_[top:int(yy.max()) + 3, left:int(xx.max()) + 3]
        patch = np.asarray(image[area], dtype="f4")
        valid = np.isfinite(patch) & (patch < sat)
        if weight is not None:
            valid &= weight[area] > 0
        else:
            valid &= patch > -30000
        data = np.where(valid, (patch - sky) * scale, np.nan)
        block = nd.map_coordinates(data, [yy - top, xx - left], order=1, cval=np.nan)
        ok = np.isfinite(block)
        out[region][ok] = block[ok]


def warp(file, out, dst, cfht):
    out[:] = np.nan
    with fits.open(file, memmap=not cfht) as hdus:
        for hdu in (hdus[1:] if cfht else [hdus["SCI"]]):
            if not hdu.is_image or len(hdu.shape) != 2:
                continue
            header = hdu.header.copy()
            if cfht and "PV1_4" in header and header.get("CTYPE1") == "RA---TAN":
                header["CTYPE1"], header["CTYPE2"] = "RA---TPV", "DEC--TPV"
            src = WCS(header, fobj=hdus).celestial
            transform = mapping(src, dst, hdu.shape, len(out))
            if transform is None:
                continue
            data = hdu.data
            if cfht:
                sat = float(header.get("SATURATE", 65535))
                sample = data[::12, ::12].astype(float)
                sky = float(np.nanmedian(sample[(sample > -30000) & (sample < sat)]))
                scale = 1 / float(header.get("EXPTIME") or hdus[0].header["EXPTIME"])
                weight = None
                unit = "ADU/s"
            else:
                weight = hdus["WHT"].data
                unit = header.get("BUNIT", hdus[0].header.get("BUNIT", "unknown"))
                sat, scale, sky = np.inf, 1.0, 0.0
            project(data, weight, transform, out, scale, sky, sat)
            if cfht:
                del hdu.data
    if not np.isfinite(out).any():
        raise ValueError(f"No target overlap for {file}")
    return unit


def offsets(stack):
    """Robust overlap sky differences, solved simultaneously with zero mean."""
    rows, differences = [], []
    for i, a in enumerate(stack):
        for j, b in enumerate(stack[:i]):
            diff = a[::12, ::12] - b[::12, ::12]
            diff = diff[np.isfinite(diff)]
            if diff.size >= 30:
                row = np.zeros(len(stack))
                row[i], row[j] = 1, -1
                rows.append(row)
                differences.append(np.median(diff))
    if not rows:
        return np.zeros(len(stack))
    return np.linalg.lstsq(rows, differences, rcond=None)[0]


def taper(image):
    """Feather over ~3 arcsec inside irregular footprints, ignoring tiny holes."""
    valid = np.isfinite(image[::8, ::8])
    clean = nd.binary_closing(valid, border_value=1) & nd.maximum_filter(valid, 3)
    if clean.all():
        return np.ones_like(clean, dtype="f4")
    return np.clip(nd.distance_transform_edt(clean) / 8, 0, 1).astype("f4")


def alpha(mask, region):
    y, x = [np.arange(s.start, s.stop) / 8 for s in region]
    return nd.map_coordinates(mask, np.meshgrid(y, x, indexing="ij"), order=1, mode="nearest")


def combine(stack, out, cfht):
    sky = offsets(stack)
    masks = [] if cfht else [taper(a) for a in stack]
    for region in tiles(len(out)):
        a = np.stack([v[region] - np.float32(b) for v, b in zip(stack, sky)])
        if cfht:
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", "All-NaN slice encountered")
                out[region] = np.nanmedian(a, axis=0)
        else:
            weights = np.stack([alpha(m, region) + 0.01 for m in masks])
            weights[~np.isfinite(a)] = 0
            total = weights.sum(axis=0)
            out[region] = np.nansum(a * weights, axis=0) / np.where(total > 0, total, np.nan)
    return sky.tolist()


def save(file, data, dst, band, unit):
    header = dst.to_header()
    header["OBJECT"] = "M1"
    header["FILTER"] = band
    header["BUNIT"] = unit
    header["ORIGIN"] = "coadd / build_crab_backdrop.py"
    tmp = file.with_suffix(".part")
    fits.writeto(tmp, data, header, overwrite=True, checksum=True)
    tmp.replace(file)


def mosaic(band, items, root, dst, n):
    cfht = band in ("u", "g", "r")
    records = []
    with TemporaryDirectory(dir=root) as work:
        stack = np.memmap(Path(work) / "stack", mode="w+", dtype="f4",
                          shape=(len(items), n, n))
        units = set()
        for plane, (url, md5) in zip(stack, items):
            print("Processing", url.rsplit("/", 1)[1], flush=True)
            file, record = download(root / "cache", url, md5)
            units.add(warp(file, plane, dst, cfht))
            records.append(record)
        if len(units) != 1:
            raise ValueError(f"Inconsistent units in {band}: {units}")
        data = np.empty((n, n), dtype="f4")
        shifts = combine(stack, data, cfht)
        del plane, stack
    save(root / "bands" / f"{band}.fits", data, dst, band, units.pop())
    good = np.isfinite(data)
    corners = good[np.ix_([0, -1], [0, -1])].ravel().tolist()
    print(f"{band}: {good.mean():.3%} covered, corners SE SW NE NW: {corners}")
    return dict(sources=records, sky_offsets=shifts, valid_pixels=int(good.sum()),
                corners_SE_SW_NE_NW=corners)


# Color contributions per band. Green-blue oxygen, red sulfur, cooler near-IR,
# amber mid-IR. Edge taper affects detail only. Keep the full CFHT field.
RGB = {
    "u": (0.02, 0.06, 0.46), "g": (0.06, 0.40, 0.20), "r": (0.48, 0.13, 0.05),
    "f502n": (0.02, 0.36, 0.29), "f631n": (0.19, 0.12, 0.02),
    "f673n": (0.32, 0.04, 0.02), "f162m": (0.03, 0.16, 0.28),
    "f480m": (0.15, 0.13, 0.04), "f560w": (0.08, 0.06, 0.02),
    "f1130w": (0.09, 0.04, 0.01), "f1800w": (0.08, 0.03, 0),
    "f2100w": (0.06, 0.02, 0),
}


def grade(bands, folder, dst, n):
    limits = {}
    missing_base = 0
    with ExitStack() as files:
        layers = {}
        for band in RGB:
            a = files.enter_context(fits.open(bands / f"{band}.fits"))[0].data
            lo, hi = np.nanpercentile(a[::7, ::7], (1.5, 99.8))
            if not np.isfinite(hi - lo) or hi <= lo:
                raise ValueError(f"Invalid display limits for {band}")
            limits[band] = [float(lo), float(hi)]
            layers[band] = (a, taper(a) if len(band) > 1 else None)
        canvas = np.empty((3, n, n), dtype="f4")
        for region in tiles(n):
            block = canvas[(slice(None),) + region]
            block.fill(0)
            covered = np.zeros(block.shape[1:], dtype=bool)
            base = np.zeros_like(covered)
            for band, (a, mask) in layers.items():
                lo, hi = limits[band]
                raw = a[region]
                if mask is None:
                    base |= np.isfinite(raw)
                covered |= np.isfinite(raw)
                x = np.where(np.isfinite(raw), (raw - lo) / (hi - lo), 0)
                x = np.arcsinh(6 * np.clip(x, 0, 8)) / np.arcsinh(6)
                if mask is not None:
                    x *= np.where(base, alpha(mask, region), 1.0)
                block += np.asarray(RGB[band], dtype="f4")[:, None, None] * x
            missing_base += int((~base).sum())
            if not covered.all():
                raise ValueError(f"No valid source pixels in {region}. Check bands/ before publishing.")
            block[:] = np.tanh(block * 1.15)
        for name, plane in zip("rgb", canvas):
            save(folder / f"base_{name}.fits", plane, dst, name, "relative")
    return limits, missing_base


def write_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def build(root, n=N, inputs=None, wait_cache=False):
    folder, bands = root / "coadd_crab_backdrop", root / "bands"
    for d in (folder, bands, root / "cache"):
        d.mkdir(exist_ok=True, parents=True)
    dst = grid(n)
    groups = {}
    for band, url, md5 in products() if inputs is None else inputs:
        groups.setdefault(band, []).append((url, md5))
    report = {
        "icrs_deg": CENTER, "arcsec_per_pixel": SCALE, "side": n,
        "pulsar_reference_xy_zero_based": [(n - 1) / 2] * 2,
        "pulsar_reference_xy_fits": [(n + 1) / 2] * 2,
        "box_convention": "top-left origin, pixel edges, [x0,y0,x1,y1), north up, east left",
        "motion_boxes": {key: [(n - w) // 2] * 2 + [(n + w) // 2] * 2
                         for key, w in (("ACS_10526", 768), ("ACIS_S", 960)) if n >= w},
        "software": {"astropy": astropy.__version__, "numpy": np.__version__,
                     "scipy": scipy.__version__},
        "bands": {}, "rgb_weights": RGB,
    }
    # Reproject complete bands while independent downloads are in progress.
    pending = dict(groups)
    while pending:
        band = next((b for b, items in pending.items() if not wait_cache or all(
            (root / "cache" / url.rsplit("/", 1)[1]).is_file() for url, _ in items)), None)
        if band is None:
            time.sleep(10)
            continue
        items = pending.pop(band)
        report["bands"][band] = mosaic(band, items, root, dst, n)
        write_json(root / "provenance.json", report)
    limits, missing_base = grade(bands, folder, dst, n)
    report.update(display_limits=limits, pixels_without_cfht=missing_base)
    print(f"Pixels covered only by space telescope data: {missing_base}")
    write_json(root / "provenance.json", report)
    write_json(folder / "lightfield-project.json", {
        "schema": "lightfield.project.v1", "id": "crab-m1", "name": "Crab Nebula",
        "subtitle": "M1 · CFHT MegaCam / HST WFC3 / JWST NIRCam + MIRI",
        "base": {c: f"base_{c}.fits" for c in "rgb"}, "overlays": [],
        "defaultGrade": {"autoStretch": False},
        "credit": "CFHT/CADC 19AD84 · NASA/ESA HST 17500 · NASA/ESA/CSA JWST 1714 · MAST",
    })
    print("Import", folder)


def self_test():
    """Exercise compressed image HDUs, weights, flips, sky offsets and bundle I/O."""
    n = 128
    w = grid(n)
    y, x = np.mgrid[:n, :n]
    signal = (100 + x + 2 * y).astype("f4")
    src = grid(n + 16)
    src.wcs.cdelt[0] *= -1
    image = np.pad(signal[:, ::-1], 8, mode="edge")
    h = src.to_header()
    h["EXPTIME"] = 1.0
    h["BUNIT"] = "MJy/sr"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        inputs = []
        for band in RGB:
            file = root / (band + ".fits")
            cfht = len(band) == 1
            if cfht:
                images = [fits.CompImageHDU(image.astype("i2"), header=h)]
            else:
                wt = np.ones_like(image)
                wt[16:20, 16:20] = 0
                images = [fits.ImageHDU(image, header=h, name="SCI"),
                          fits.ImageHDU(wt, name="WHT")]
            fits.HDUList([fits.PrimaryHDU(), *images]).writeto(file)
            md5 = hashlib.md5(file.read_bytes()).hexdigest() if cfht else None
            inputs.append((band, file.as_uri(), md5))
        build(root / "output", n, inputs)
        data = fits.getdata(root / "output/bands/f502n.fits")
        assert np.isnan(data[9, n - 10])
        assert np.allclose(data[30:70], signal[30:70], atol=1e-4)
        assert np.allclose(offsets(np.stack([signal, signal + 10])), [-5, 5])
        folder = root / "output/coadd_crab_backdrop"
        doc = json.loads((folder / "lightfield-project.json").read_text())
        for name in doc["base"].values():
            a, header = fits.getdata(folder / name, header=True)
            assert a.shape == (n, n) and a.dtype.itemsize == 4 and np.isfinite(a).all()
            assert a[-1, -1] > a[0, 0]
            assert np.allclose(WCS(header).wcs.cdelt, w.wcs.cdelt)
        assert np.allclose(grid(N).all_world2pix([CENTER], 0), [[3999.5, 3999.5]])
        assert len(set(url for _, url, _ in products())) == 45
    print("Self-test passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--plan", action="store_true", help="Print source URLs without downloading")
    group.add_argument("--self-test", action="store_true", help="Run offline miniature FITS test")
    parser.add_argument("--out", type=Path, default=Path.home() / "crab")
    parser.add_argument("--wait-cache", action="store_true",
                        help="Wait for a separate downloader to populate cache/ atomically")
    args = parser.parse_args()
    if args.plan:
        for entry in products():
            print(*entry)
    elif args.self_test:
        self_test()
    else:
        build(args.out.expanduser().resolve(), wait_cache=args.wait_cache)
