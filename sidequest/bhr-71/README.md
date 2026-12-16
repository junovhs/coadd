# BHR 71 | optical to infrared proof

2026-12-15, Codex review, owner-requested standalone Spotlight, no Cosmic 100 slot.
PASS for local comparison proofs only. Field 180.402, -65.147 ICRS, Musca.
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
accepting the crop. No public release or registry change at this stage.
MAST cone, Level 3 imaging, release 2026-04-07 for all four Webb bands.
Program 1290 jw01290-o023_t025_miri_f1500w has maximum footprint RA
180.372933 deg, west of both sources. No HST match in that cone.
Legacy viewer request layer=decaps2, response BANDS=griz and generic
SURVEY=DECaLS. Preserve the exact query in fetch.py.

## Reproducing the review

From this folder with Python, NumPy, SciPy, OpenCV, Astropy and requests,
run python fetch.py, python register.py, then python grade.py. Use a fresh
cache for changed inputs or processing. FITS and derived planes stay local.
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
