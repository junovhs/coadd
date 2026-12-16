# BHR 71 | optical to infrared proof

2026-12-15, Codex review, owner-requested standalone Spotlight, no Cosmic 100 slot.
PASS. Published 2026-12-15 as the BHR 71 Spotlight (docs/deep-dives/bhr-71.html). Field 180.402, -65.147 ICRS, Musca.
[ALMA outflow study](https://doi.org/10.3847/1538-4357/aaef87) identifies distinct
IRS 1 and IRS 2 flows. Scattered light and line emission trace their surroundings.
Do not claim to see both stellar surfaces or attribute every narrowband pixel to H2.

Benchmark reviewed at original 3000 x 1500, [VLT + Spitzer IRAC triptych](https://www.spitzer.caltech.edu/image/sig07-005-spitzer-digs-up-hidden-stars-in-a-dark-molecular-cloud),
NASA/JPL-Caltech/T. Bourke et al., 2007 release. Already shows the reveal.
No reuse. Earlier observation dates not inferred from release. Search terms
BHR71 / BHR 71, IRS2, JWST NIRCam 5552 F480M, ESO optical, Spitzer, ALMA,
APOD, AstroBin, Reddit. No novelty or exhaustive latest-epoch claim.
Added value is a registered sweep resolving much finer cavity detail than
IRAC (~2 arcsec), including a separate 2.12 micron shock-sensitive band.
[STScI program](https://www.stsci.edu/jwst-program-info/download/jwst/pdf/5552/)
observation 6, NASA/ESA/CSA Webb, MAST public i2d, 7 April 2025,
pipeline 3.0.0 products dated 1 October 2026, MJy/sr, SCI and WHT.
MAST 0.045 degree cone also returned 1290 MIRI spectroscopy. Omit MIRI
for resolution consistency. ESO TAP ivoa.obscore FORS% footprint intersection
0.05 deg and center search 0.12 deg returned no calibrated matches.
[DECaPS2](https://decaps.skymaps.info/) DECam via Legacy Survey viewer,
griz FITS, 0.262 arcsec sampling. Small i preview confirms silhouette,
southern wisp and peripheral stars. Survey and Webb epochs differ.
Public science data only, retain program and survey acknowledgments.
Budget ~9.1 GB downloads. Verify positive weights and registration before
accepting the crop. No registry change; Spotlight only.
MAST cone, Level 3 imaging, release 2026-04-07 for all four Webb bands.
Program 1290 jw01290-o023_t025_miri_f1500w has maximum footprint RA
180.372933 deg, west of both sources. No HST match in that cone.
Legacy viewer request layer=decaps2, response BANDS=griz and generic
SURVEY=DECaLS. Preserve the exact query in fetch.py.

## Studio pack download

[bhr-71-studio-pack.zip](https://github.com/junovhs/coadd/releases/download/bhr-71-studio-pack-v1/bhr-71-studio-pack.zip)
(495 MB). Unzip, drag the `bhr-71` folder onto coadd Studio, then **Load grade**
with `bhr-71-wip.grade.json` (also in `grades/`). The pixels include every fix
below; see `STUDIO_PACK.txt` for the contents.

## Reproducing the review

From this folder with Python, NumPy, SciPy, OpenCV, Astropy, requests and
Pillow (plus ffmpeg for the film), run in order:

1. `python fetch.py` downloads DECaPS2 griz and the four NIRCam i2d mosaics.
2. `python register.py` destripes, repairs defects and registers all bands.
3. `python streaks.py` subtracts two diffraction spikes from a bright star
   just north of the frame (a diagonal across the upper left and a vertical
   line near the right edge). Each line is refit per band; a running-median
   profile along it is subtracted. Originals stay as cache/*.prestreak.npy,
   models and line fits as cache/*streaks.npz.
4. `python grade.py --denoise` removes short row-correlated readout patterns
   (a running median along rows of a vertical high-pass, stars and nebula
   masked) and blends faint sky toward a lightly smoothed copy, weighted by
   local signal-to-noise. Writes cache/*.clean.npy; later steps use these.
   Then `python grade.py --despike` fills cosmic rays and hot pixels that
   appear in only one of F200W/F360M/F480M (62 in this field, logged to
   cache/lone.json); real sources appear in all three.
5. `python grade.py` writes proofs and QA; `python grade.py --render` writes
   the 16-bit masters (cache/masters) and the web previews. The Webb color
   takes chroma from channels blurred by 14 native pixels (~0.44 arcsec) and
   tone from the sharp data, so the wavelength-dependent diffraction-spike
   ripples of F200W/F360M/F480M no longer alternate in color.
6. `python tiles.py` writes Deep Zoom tiles and full-resolution downloads for
   the Spotlight viewer.
7. `python film.py` renders the looping film from the masters.
8. `python grade.py --studio` writes the coadd Studio pack to
   sidequest/.work/studio/bhr-71/. Drag that folder onto Studio to grade:
   preview color planes F480M (+H2 knots) / F360M / F200W with native
   11,176 x 9,608 luminance for 100% view and full-size export.

Use a fresh cache for changed inputs or processing. FITS and derived planes stay local.
The reference is F200W TAN, zero-based half-open x 144..11320, y 248..9856.
cache/grid.json stores pixel transforms and sky corners. The proof is an
8x area reduction before tone mapping. Its optical detail remains seeing limited.
The eight QA columns are g r i z F200W F212N F360M F480M. Rows show shared
stars nearest four inset corners, the nearest common star to center, then
a wider core field. Each cell has its own stretch. The narrowband image
contains residual readout noise and contributes only at high signal.

Coverage caveat. Row and column interpolation across enclosed bad samples
is done on original grids before geometric alignment, with masks saved
as cache/*defects.npz. Two short-wave defects reach 69 x 54 samples.
All output pixels finite after repairs. Of 107379008 pixels, 60366 depend on
at least one repaired nearest sample and 162 on all four. This metric
excludes peripheral taps of the cubic kernel. No recovery of missing detail
is claimed. Median in-fit radial residuals vs F200W are 0.12 to 0.14 Webb
pixels for infrared and 0.88 to 1.04 Webb pixels for optical. Proper motion,
blends and seeing limit cross-epoch agreement. Review before final output.
