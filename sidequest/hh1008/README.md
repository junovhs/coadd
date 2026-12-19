# HH 1008 · G287.73−0.92 | checkpoint, 19 December 2026

The clearest follow-up is north of PCYC 666. Look at A on Sheet 2. A curved ridge rises through the bright lip to a compact, resolved F164N excess near **161.18899°, −59.92996°** (ICRS, approximate brightness center, about 7.8″ north of the catalog position). It lies in the HH 1166 region. Compare the ACS knot in [Reiter et al., Fig. 9](https://doi.org/10.1093/mnras/stx1489) before assigning a counterpart. The 2006 and 2015 F658N views show the southern HH 1008 bow clearly. There is no convincing uninterrupted narrow iron feature from the head or stem to that bow in this inspection. Stripes, a bright star spike, residuals from stars and changing diffuse emission limit this test. No sensitivity limit or physical association is claimed.

The F470N difference outlines the head and tracks both edges of the narrow stem. There are small ridges inside the head. The rim geometry is also compatible with UV illumination. No separate embedded outflow is secure from these bands alone. A useful spectroscopic test would compare the northern excess, a nearby off-axis background and the southern bow, separating iron, hydrogen recombination and molecular lines and measuring radial velocities. Use the [Smith et al. Hubble image](https://arxiv.org/pdf/1002.4898#page=15) for the bow morphology.

## Reading the files

* Sheet-1 through Sheet-3 are full-resolution PNGs. Lower windows on Sheet 1 are one grid pixel per image pixel. Only Webb SW has that native sampling. The comparison is morphological. The HST tiles span 7 and 23 March 2006, then 12 March 2015. F658N includes Hα and [N II]. The 15 June 2025 Webb exposures are infrared. Do not infer transverse speeds from these panels.
* Open 162, 164, 444, 470, 2006, 2015, DSS2R, DSS2I, FeII and H2 FITS files together. Their 8400 × 12600 TAN grid has north up, east left and 31.2311 mas pixels. Load targets.reg in DS9. Coordinates in CSV files use zero-based pixels, increasing y north. NaN means no usable sample. The valid FITS byte mask assigns bits 0 through 5 in order to the four Webb and two ACS images. 50,377,065 pixels support all four and 48,997,721 support all six. Preserve the original SCI, WHT, uncertainty and context extensions in cache for further work.
* The 16-bit RGB master follows F162M's original orientation with FITS rows reversed for display. North points toward the right and slightly up. Its 11,437 × 4,732 canvas has 50,386,995 four-band pixels (93.10%). The native and north-up counts differ slightly because of resampling. The 8K crop starts at column 3010 and row 200 from the top left. Of 33,177,600 pixels, 33,124,631 have all bands and none lack all four. coverage.png uses the same first four bits as valid.fits in the master orientation. Partial pixels use only available channels. Edge colors and bright cores can be unreliable. The 4K version is an area average. The global asinh stretch has a smooth highlight shoulder. No 16-bit channel reaches 65535. There is no generated detail or repair of saturated data.
* inputs.csv gives download URLs, lengths, SHA-256, dates, native support and per-tile registration. archive.csv is a MAST cone snapshot including overlapping associations, not a list of unique exposures. PID 17836 visits 08 and 14 (2026-09-13 and 2026-11-05) were EXCLUSIVE_ACCESS and queried only as metadata. No data request was made for them. DSS2 is a two-color density rendering from NASA SkyView Red and IR 32-bit WCS FITS. SkyView Blue returned no data. These plate values are not calibrated fluxes. Credits and prior art are in REVIEW.md and original headers.

## Measurement limits

Fit compact field stars to F162M with peak limits to reject saturation, shape and contrast cuts, mutual matching, then iterated affine fits. This is a saturation screen, not an exposure-level DQ audit. ACS tiles are averaged where valid. Pooled median radial residuals are 20.6 and 13.9 mas, including stellar motions. F164N, F444W and F470N medians are 1.20, 6.71 and 7.36 mas. DSS2 shifts use bright ACS 2015 matches and have ~0.36″ residuals. These are in-sample alignment diagnostics. The fit JSON and lock CSV files retain the transforms and individual Webb/ACS residuals.

Use **FeII = F164N − 1.04017 F162M** and **H2 = F470N − 0.88005 F444W** as signed excesses in MJy/sr. For each pair the script cross-convolves with the other filter's normalized median empirical stellar PSF. Median aperture ratios from 998 and 805 isolated stars have robust dispersions 0.0331 and 0.0326. The NPZ kernels and per-star ratios are saved. Variations in stellar color, extinction, PSF, diffuse continuum and line contamination in the comparison filters survive subtraction. F444W includes the H₂ wavelength. These are neither pure line fluxes nor significance maps. A line claim needs spectral checks and local background and uncertainty modeling.

**sources.csv** contains 148 screening hits ordered by F444W aperture sum. Inspect S03 at the head, S06 along the stem and S01/S02 as a close pair. A blind peak search precedes a geometric corridor cut. Require a compact F444W peak above 16 local robust noise units, F470N within 0.95 grid pixel and no local point-like peak above 5 robust units within 5 pixels in either ACS epoch. The latter uses a difference of Gaussians, with noise estimated 7–13 pixels away. Contrast numbers are heuristic in structured nebulosity. F444_sum_native sums background-subtracted surface brightness within five native LW pixels. It is not aperture-corrected photometry. These can include background stars, unresolved knots, artifacts and known sources. No proof of membership, novelty or optical absence. PCYC 666 itself lacks valid F444W core samples. See the separate catalog marker from [Povich et al.](https://vizier.cds.unistra.fr/viz-bin/VizieR?-source=J/ApJS/194/14).

## Rebuild

Run in this directory with Python 3.10, NumPy 2.2.6, SciPy 1.15.3, Astropy 6.1.7, requests 2.34.2, opencv-python-headless 5.1.0.95, Pillow 12.3.0 and Lato fonts. The scripts use an out directory. Allow 13 GB disk and several GB RAM. Future archive reprocessing can change hashes.

```sh
set -e
for script in fetch dss register plates lines sources stats render
do
    python3 "$script.py"
done
python3 sheets.py 1 2 3
python3 verify.py
```
