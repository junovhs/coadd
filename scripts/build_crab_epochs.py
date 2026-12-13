"""Register GO 10526 drizzle products directly onto the central backdrop WCS."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.time import Time
from astropy.wcs import WCS
from build_crab_backdrop import MAST, download, grid
from PIL import Image
from scipy import ndimage as nd
from scipy.optimize import least_squares

# ACS Data Handbook §5.3 Table 5.6, WFC POLV F606W.
EFF = {"POL0V": 1.2960, "POL60V": 1.3238, "POL120V": 1.2781}
N = 768
DST = grid(N)
MID = (N - 1) / 2


def centroid(a, x, y, search):
    x, y = round(x), round(y)
    box = a[y - search : y + search + 1, x - search : x + search + 1]
    if box.shape != (2 * search + 1,) * 2:
        return
    j, i = np.unravel_index(box.argmax(), box.shape)
    x, y = x + i - search, y + j - search
    stamp = a[y - 4 : y + 5, x - 4 : x + 5].astype(float)
    if stamp.shape != (9, 9) or not np.isfinite(stamp).all():
        return
    stamp -= np.median(stamp)
    if not 0.18 < stamp.max() < 46:
        return
    stamp /= stamp.max()
    Y, X = np.mgrid[-4:5, -4:5]

    def err(p):
        u, v, s, f, b = p
        return (
            b + f * np.exp(-((X - u) ** 2 + (Y - v) ** 2) / (2 * s * s)) - stamp
        ).ravel()

    fit = least_squares(err, [0, 0, 1, 1, 0], max_nfev=25)
    u, v, s, _f, _b = fit.x
    if 0.65 < s < 1.6 and max(abs(u), abs(v)) < 1.1 and fit.cost < 0.75:
        return x + u, y + v


def catalog(a, w):
    smooth = nd.gaussian_filter(a, 1)
    peaks = smooth - nd.gaussian_filter(a, 4)
    y, x = np.where((peaks > 0.09) & (nd.maximum_filter(peaks, 11) == peaks))
    xy = DST.all_world2pix(w.all_pix2world(np.c_[x, y], 0), 0) - MID
    stars = [
        centroid(a, i, j, 2) for i, j, p in zip(x, y, xy) if 95 < np.max(abs(p)) < 850
    ]
    return DST.all_world2pix(w.all_pix2world([s for s in stars if s], 0), 0)


def basis(x, y):
    x, y = (x - MID) / 500, (y - MID) / 500
    return np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=-1)


def solve(a, w, ref):
    guess = w.all_world2pix(DST.all_pix2world(ref, 0), 0)
    found = [centroid(a, x, y, 8) for x, y in guess]
    ok = np.array([p is not None for p in found])
    stars = ref[ok]
    delta = DST.all_world2pix(w.all_pix2world([p for p in found if p], 0), 0) - stars
    matrix = basis(*stars.T)
    robust = least_squares(
        lambda p: (matrix @ p.reshape(-1, 2) - delta).ravel(),
        np.zeros(12),
        loss="soft_l1",
        f_scale=0.08,
    )
    keep = np.linalg.norm(robust.fun.reshape(-1, 2), axis=1) < 0.4
    for tol in (0.35, 0.26, None):
        m = matrix[keep]
        if len(m) < 10:
            raise ValueError(f"Only {len(m)} field stars")
        inv = np.linalg.pinv(m)
        coef = inv @ delta[keep]
        residual = np.linalg.norm(delta - matrix @ coef, axis=1)
        if tol is not None:
            keep = residual < tol
    # Leave each star out in turn via the linear regression leverage identity.
    loo = residual[keep] / (1 - np.diag(m @ inv))
    return coef, {
        "stars": len(m),
        "matched": len(delta),
        "loo_rms_px": float(np.mean(loo**2) ** 0.5),
        "rms_px": float(np.mean(residual[keep] ** 2) ** 0.5),
        "coefficients": coef.tolist(),
        "xy": stars[keep].tolist(),
        "loo_px": loo.tolist(),
    }


def warp(a, weight, w, coef):
    y, x = np.mgrid[:N, :N]
    dx, dy = np.moveaxis(basis(x, y) @ coef, -1, 0)
    u, v = w.all_world2pix(*DST.all_pix2world(x + dx, y + dy, 0), 0)
    good = np.isfinite(a) & (weight > 0)
    image = nd.map_coordinates(np.where(good, a, 0), [v, u], order=1)
    # Renormalize spatial weights over only valid samples of this exposure.
    support = nd.map_coordinates(good.astype("f4"), [v, u], order=1)
    return image / np.where(support > 0, support, np.nan), support


def build(root):
    cache = root / "cache"
    cache.mkdir(exist_ok=True, parents=True)
    folder = root / "crab_acs_epochs"
    folder.mkdir(exist_ok=True)
    frames, rows, report = [], [], {}
    ref = None
    for i in range(1, 11):
        bands, times, rms = {}, [], []
        for j in range(1, 5):
            name = f"j9fx{i:02}0{j}1_drc.fits"
            file, record = download(cache, MAST + "HST/product/" + name, None)
            with fits.open(file) as h:
                p = h[0].header
                key = p["FILTER2"] if p["FILTER1"] == "F606W" else p["FILTER1"]
                assert (
                    p["PROPOSID"] == 10526 and h["SCI"].header["BUNIT"] == "ELECTRONS/S"
                )
                w = WCS(h["SCI"].header).celestial
                a = h["SCI"].data
                if ref is None:
                    assert key == "F550M"
                    ref = catalog(a, w)
                coef, diag = solve(a, w, ref)
                bands[key], support = warp(a, h["WHT"].data, w, coef)
                times.append(p["EXPSTART"])
                rms.append(diag["rms_px"])
                record.update(
                    diag,
                    band=key,
                    mjd=p["EXPSTART"],
                    seconds=p["EXPTIME"],
                    min_support=float(support.min()),
                    partial=int((support < 0.99999).sum()),
                    invalid=int(np.isnan(bands[key]).sum()),
                )
                report[name] = record
                print(
                    name,
                    key,
                    diag["stars"],
                    round(rms[-1], 4),
                    record["invalid"],
                    flush=True,
                )
        assert list(bands) == ["F550M", *EFF]
        stokes = (2 / 3) * sum(bands[k] * c for k, c in EFF.items())
        frames.append([bands["F550M"], stokes])
        utc = Time(min(times), format="mjd", scale="utc").isot
        rows.append(
            dict(
                visit=i,
                start_utc=utc,
                file=utc[:10],
                **dict(zip([k + "_rms_px" for k in bands], rms)),
            )
        )
    (root / "acs_registration.json").write_text(json.dumps(report, indent=2))
    stack = np.array(frames)
    if not np.isfinite(stack).all():
        raise ValueError("Incomplete coverage")
    levels = np.percentile(stack, [2, 98], axis=(0, 2, 3))
    blend = (
        (stack - levels[0, :, None, None]) / np.diff(levels, axis=0)[:, :, None, None]
    ).mean(axis=1)
    # Measure the actual output, including resampling. Select isolated,
    # unsaturated field stars visible in every epoch, never the pulsar.
    positions = []
    for x, y in ref:
        if max(abs(x - MID), abs(y - MID)) > MID - 10:
            continue
        pts = [centroid(f, x, y, 3) for f in blend]
        if all(pts):
            positions.append(pts)
    xy = np.array(positions)
    if len(xy) < 5:
        raise ValueError(f"Too few common stars ({len(xy)})")
    error = xy - np.median(xy, axis=1, keepdims=True)
    rms = np.sqrt(np.mean(np.sum(error**2, axis=2), axis=0))
    print("Output registration", len(xy), "stars", rms)
    report["output_star_xy"] = xy.tolist()
    (root / "acs_registration.json").write_text(json.dumps(report, indent=2))
    for row, r in zip(rows, rms):
        row.update(rms_px=r, stars=len(xy))
    if not np.all(rms < 0.1):
        raise ValueError("Registration exceeds 0.1 px")
    lo, hi = np.percentile(blend, [0.1, 99.6])
    for row, frame, (green, intensity) in zip(rows, blend, stack):
        path = folder / row["file"]
        hdr = DST.to_header()
        hdr["DATE-OBS"] = row["start_utc"]
        hdr["REG_RMS"] = row["rms_px"]
        hdr["BUNIT"] = "relative"
        hdr["ORIGIN"] = "NASA/ESA HST ACS WFC GO 10526 / MAST"
        hdr.add_history("Mean of F550M and Stokes I with fixed series p2-p98 scaling.")
        for k, (low, high) in enumerate(levels.T):
            hdr[f"LOW{k}"], hdr[f"HIGH{k}"] = low, high
        hdr["PNGLO"], hdr["PNGHI"] = lo, hi
        hdus = [fits.PrimaryHDU(frame.astype("f4"), hdr)]
        for band, data in [("F550M", green), ("F606W_I", intensity)]:
            ext = fits.ImageHDU(data.astype("f4"), DST.to_header(), name=band)
            ext.header["BUNIT"] = "ELECTRONS/S"
            hdus.append(ext)
        fits.HDUList(hdus).writeto(str(path) + ".fits", overwrite=True, checksum=True)
        png = np.clip((frame[::-1] - lo) / (hi - lo), 0, 1)
        Image.fromarray(np.rint(65535 * png).astype("uint16")).save(str(path) + ".png")
    with (folder / "crab_acs_epochs.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path.home() / "crab")
    build(parser.parse_args().out)
