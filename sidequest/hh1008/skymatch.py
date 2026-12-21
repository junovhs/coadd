"""Re-run sky matching on the individual exposures (the JWST pipeline's skymatch step,
'match' mode) and level the mosaic's detector seams.

The i2d mosaics keep small background pedestals where the number or set of contributing
exposures changes: straight seams along detector edges (a thin vertical line near
lattice x 9792, the pale rectangle right of x 10565). Here, per band:

1. Every cached exposure (exposures.py: CRF SCI/DQ + WCS) is sampled on a grid of
   detector pixels and compared with the mosaic at the same sky position. Only sky
   pixels count: stars, spikes and bright nebula are clipped against a smooth
   background.
2. Offsets come only from exposure-to-exposure overlaps: median sky differences of
   every overlapping pair, solved by weighted least squares with zero sum (skymatch's
   'match' mode).
3. The matched exposures give a consensus sky; the mosaic's pedestal against it is
   measured in each coverage cell (sky covered by the same set of detectors) and that
   one level per cell is the correction, with edges exactly on the detector footprints.
   Its median over the 8K frame is set to zero (overall sky unchanged). Saved as
   out/clean/skymatch{k}.npy.

Commands: model (venv-bhr71), apply / revert (Siesta venv) on FITS + Dusk planes.
apply also adds back spike_full.py's ad hoc rectangle levelling (tile_step), which
this replaces.
"""

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
W = HERE / "out" / "clean"
ROWS, COLS = slice(200, 4520), slice(3010, 10690)
CROP_TOP = 160
NAMES = ("F162M", "F164N", "F444W", "F470N")
FITS = HERE.parent / ".work" / "studio" / "hh-1008" / "fits"
PROJECT = Path.home() / "Siesta" / "Astro" / "HH 1008 · Dusk"
TAG = "skymatch.py"


def lattice_of(k, world, ref, grid, A):
    """Sky -> oriented lattice (row, col) for band k (inverse of clean.sky_of)."""
    if k == 0:
        xy = ref.all_world2pix(world, 0)
    else:
        u = grid.all_world2pix(world, 0) @ A[:, :2].T + A[:, 2]
        xy = ref.all_world2pix(grid.all_pix2world(u, 0), 0)
    return 4731 - xy[:, 1], xy[:, 0]


def model():
    import cv2
    from astropy.io import fits
    from astropy.wcs import WCS
    from scipy import ndimage as nd
    from scipy.sparse import lil_matrix
    from scipy.sparse.linalg import lsqr

    sys.path.insert(0, str(HERE))
    from common import out, grid
    from fetch import files
    from clean import FILT, sky_of

    ref = WCS(fits.getheader(out / "cache" / files[0], 1))
    report = {}
    q = 4
    for k in range(4):
        M = np.load(W / f"clean{k}.npy", mmap_mode="r")
        H, Wd = M.shape
        Mq = np.asarray(M[::q, ::q], "f4")
        h, wd = Mq.shape
        # sky pixels: within 2.5 sigma of a smooth background (no stars, spikes, bright nebula)
        fill = np.nan_to_num(Mq, nan=float(np.nanmedian(Mq)))
        bg = nd.median_filter(fill, 41)
        mad = nd.median_filter(np.abs(fill - bg), 41) * 1.4826 + 1e-3
        sky = (np.abs(Mq - bg) < 2.5 * mad) & np.isfinite(Mq)
        rr, cc = np.mgrid[0:h, 0:wd]
        world = sky_of(k, (rr * q).ravel(), (cc * q).ravel(), ref)
        G, polys, names = [], [], []
        for f in sorted((out / "cache" / "exposures").glob("*.npz")):
            z = np.load(f)
            if (str(z["filt"]), str(z["pupil"])) != FILT[k]:
                continue
            w = WCS(fits.Header.fromstring(str(z["header"])))
            sci, dq = z["sci"], z["dq"]
            ok = np.isfinite(sci) & ((dq & 1) == 0)
            lin = w.wcs_world2pix(world, 0)
            near = np.all((lin > -50) & (lin < 2098), axis=1)
            g = np.full(h * wd, np.nan, "f4")
            if near.sum() < 1000:
                continue
            p = w.all_world2pix(world[near], 0, quiet=True)
            ix, iy = np.rint(p[:, 0]).astype(int), np.rint(p[:, 1]).astype(int)
            ins = (ix >= 4) & (ix < 2044) & (iy >= 4) & (iy < 2044)
            idx = np.nonzero(near)[0][ins]
            v = np.where(ok[iy[ins], ix[ins]], sci[iy[ins], ix[ins]], np.nan)
            g[idx] = v
            G.append(g.reshape(h, wd))
            e = np.r_[np.arange(4, 2044, 16), 2043]
            border = np.r_[np.c_[e, e * 0 + 4], np.c_[e * 0 + 2043, e], np.c_[e[::-1], e * 0 + 2043], np.c_[e * 0 + 4, e[::-1]]]
            br, bc = lattice_of(k, w.all_pix2world(border.astype(float), 0), ref, grid, A=np.array(json.load(open(out / f"fit{k}.json"))["affine"]) if k else None)
            polys.append(np.c_[bc, br])
            names.append(f.stem.split("_o020")[0])
        n = len(G)
        # pairwise sky differences -> least squares offsets (skymatch 'match')
        rows, rhs, wts = [], [], []
        for i in range(n):
            for j in range(i + 1, n):
                m = sky & np.isfinite(G[i]) & np.isfinite(G[j])
                c = int(m.sum())
                if c < 300:
                    continue
                rows.append((i, j)); rhs.append(float(np.median(G[i][m] - G[j][m]))); wts.append(np.sqrt(c))
        Amat = lil_matrix((len(rows) + 1, n))
        b = np.zeros(len(rows) + 1)
        for t, ((i, j), d, wt) in enumerate(zip(rows, rhs, wts)):
            Amat[t, i], Amat[t, j], b[t] = wt, -wt, wt * d
        Amat[len(rows), :] = 1000.0  # sum of offsets = 0
        delta = lsqr(Amat.tocsr(), b, atol=1e-10, btol=1e-10)[0]
        resid = [abs(delta[i] - delta[j] - d) for (i, j), d in zip(rows, rhs)]
        # consensus sky from matched exposures; pedestal of the mosaic per coverage cell
        cnt = np.zeros((h, wd), "f4"); tot = np.zeros((h, wd), "f4")
        for g, dl in zip(G, delta):
            fin = np.isfinite(g)
            tot[fin] += g[fin] - dl; cnt[fin] += 1
        T = np.where(cnt > 0, tot / np.maximum(cnt, 1), np.nan)
        P = Mq - T
        def bits(shape, scale):
            code = np.zeros(shape, "i8")
            for t, poly in enumerate(polys):
                mk = np.zeros(shape, "u1")
                cv2.fillPoly(mk, [np.rint(poly / scale).astype(np.int32)], 1)
                code |= mk.astype("i8") << t
            return code
        codeq = bits((h, wd), q)
        good = sky & np.isfinite(P) & (codeq != 0)
        cells, inv = np.unique(codeq[good], return_inverse=True)
        med = {}
        for ci, cval in enumerate(cells):
            vals = P[good][inv == ci]
            if vals.size >= 400:
                med[int(cval)] = float(np.median(vals))
        code = bits((H, Wd), 1)
        Cfull = np.full((H, Wd), np.nan, "f4")
        for cval, v in med.items():
            Cfull[code == cval] = v
        # cells too small to measure: nearest measured value
        miss = np.isnan(Cfull) & (code != 0)
        if miss.any():
            small = Cfull[::q, ::q]
            idx = nd.distance_transform_edt(np.isnan(small), return_distances=False, return_indices=True)
            nearest = small[idx[0], idx[1]]
            up = np.repeat(np.repeat(nearest, q, 0), q, 1)[:H, :Wd]
            Cfull[miss] = up[miss]
        frame = Cfull[ROWS, COLS][CROP_TOP:]
        zero = float(np.nanmedian(frame))
        C = np.nan_to_num(Cfull - zero).astype("f4")
        np.save(W / f"skymatch{k}.npy", C)
        f = C[ROWS, COLS][CROP_TOP:]
        report[NAMES[k]] = dict(exposures=n, pairs=len(rows), pair_resid_median=round(float(np.median(resid)), 4),
                                cells=len(cells), cells_measured=len(med), zero=round(zero, 4),
                                frame_range=[round(float(f.min()), 3), round(float(f.max()), 3)],
                                offsets=dict(zip(names, np.round(delta, 3).tolist())))
        print(NAMES[k], {a: report[NAMES[k]][a] for a in list(report[NAMES[k]])[:7]}, flush=True)
    json.dump(report, open(W / "skymatch.json", "w"), indent=1)


def tile_part(k):
    """spike_full.py's rectangle levelling, as it was applied (Dusk frame, pre-crop rows)."""
    if k > 1:
        return 0
    sys.path.insert(0, str(HERE))
    import spike_full as S

    return S.tile_step(np.load(W / f"clean{k}.npy").astype("f4"))


def correction(k):
    """What apply subtracts, on the Dusk frame before the crop (4320 rows)."""
    C = np.load(W / f"skymatch{k}.npy", mmap_mode="r")[ROWS, COLS]
    t = tile_part(k)
    return np.asarray(C, "f4") - (t[ROWS, COLS] if k <= 1 else 0)


def _write(sign):
    from astropy.io import fits

    for k, name in enumerate(NAMES):
        x = correction(k)
        f = FITS / f"{name}.fits"
        with fits.open(f) as hd:
            hist = [str(h) for h in hd[0].header.get("HISTORY", [])]
            on = any(TAG in h for h in hist)
            if sign > 0 and on:
                raise SystemExit(f"{name}: skymatch already applied")
            if sign < 0 and not on:
                raise SystemExit(f"{name}: skymatch not applied")
            a = hd[0].data.astype("f4") - sign * x[::-1]
            h = hd[0].header.copy()
            if sign > 0:
                h["HISTORY"] = "skymatch.py: exposure sky levels re-matched (pipeline skymatch, match mode); replaces spike_full's sky step; clean/skymatch*.npy."
            else:
                del h["HISTORY"]
                for s in hist:
                    if TAG not in s:
                        h["HISTORY"] = s
            fits.PrimaryHDU(np.ascontiguousarray(a, ">f4"), h).writeto(f, overwrite=True)
        band = np.load(PROJECT / f"band{k}.npy")
        tmp = PROJECT / f"band{k}.tmp.npy"
        np.save(tmp, (band - sign * x[CROP_TOP:]).astype("f4"))
        tmp.replace(PROJECT / f"band{k}.npy")
        print(name, "done", flush=True)
    sys.path.insert(0, str(Path.home() / "siesta-designer" / "astro"))
    import stars as starlight
    from signals import build

    (PROJECT / "stars.json").unlink(missing_ok=True)
    starlight.ensure(PROJECT, [np.load(PROJECT / f"band{k}.npy", mmap_mode="r") for k in range(4)])
    build(PROJECT)
    (PROJECT / "thumb.json").unlink(missing_ok=True)


if __name__ == "__main__":
    {"model": model, "apply": lambda: _write(1), "revert": lambda: _write(-1)}[sys.argv[1]]()
