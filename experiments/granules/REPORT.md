# Cells on a star
## Discovery report and edit notes · 14 December 2026

**Open with pair 1.** Freeze at frame 012. Draw a line across the long granule, then advance seven exposures. Two bright regions separate almost exactly along the predicted axis. Below them a smaller patch loses nearly all its bright area. Now show pair 2, where the same construction misses. The honest question is *how much of the next minute can you read from shape alone?*

These are convective patterns in the solar photosphere. The images support a striking resemblance to dividing tissue. They do not establish biological equivalence, a vertical flow reversal or a universal rule for an individual granule.

### The three cuts

All times UTC on 19 February 2007. Each cut has 55 real frames, about 10 min 04 s, 208 × 208 native samples, about 8,125 km wide. Angles compare the parent long axis and the line between daughter centroids. Zero means perfect agreement. Areas below are watershed pixels at opening and last tracked frame for each object.

|Rank and use|Start–end|Parent n, area|Fading n, area|First two basins / first missing, zero-based|Axis error|
|---|---|---|---|---|---|
|1 · Strongest geometry|19:15:30–19:25:34|7, 1683 → 2426|5, 1106 → 574|019 / 029|2.4°|
|2 · Strongest fade|19:03:23–19:13:27|8, 3271 → 4314|5, 1324 → 408|019 / 024|41.4°|
|3 · Slow build, fade first|19:10:28–19:20:32|7, 1236 → 2153|4, 1464 → 465|043 / 037|60.6°|

In pair 1 the smaller cell's above-mean footprint falls from 367 pixels to 21, in pair 2 from 536 to 14. Pair 3 is less certain, with 127 of 987 bright pixels still present before track loss and a sharp intensity spike elsewhere in frame 040. Neighbor counts change during the clips. The third parent has only four neighbors when the smaller track ends. Never hold the opening number over a changing outline. A track ending can mean absorption or loss of contrast. None of these intensity movies alone proves a physical death or a stalled upflow.

### Solar shortlist

1. **[Hinode SOT/BFI, JAXA DARTS, 19 February](https://darts.isas.jaxa.jp/pub/hinode/sot/level0/2007/02/19/FG/H1900/)** · Selected and downloaded. Quiet near disk center, 19:00:02.511–19:29:51.656. G band 430.5 nm, 512², 0.05448 arcsec/px or 39.06 km/px at the observation date, about 26 pixels across 1,000 km. Sampling is finer than [optical resolution](https://hinode.nao.ac.jp/en/for-researchers/instruments/sot/filtergram/) of roughly 0.2 arcsec. 161 G frames at 11.162–11.203 s intervals, median 11.180 s. 88.10 MB per channel, 176.20 MB with Ca II H. Level 0, public mission data. [NAOJ acknowledgment and instrument citations](https://hinode.nao.ac.jp/en/for-researchers/analysis-guide/instruction-for-hinode-data-users/instruction-for-hinode-data-users.html) apply to both Hinode runs. No blanket CC license assumed. Credit Hinode/SOT, ISAS/JAXA, NAOJ and mission partners, archive DARTS. Use the full mission acknowledgment for publication.
2. **[Hinode SOT/BFI, 17 February](https://darts.isas.jaxa.jp/pub/hinode/sot/level0/2007/02/17/FG/H1500/)** · Best repeat experiment. Checked directory plus sample FITS headers. Use 15:00:02–15:29:39 only, before the gap and mode change. Near-center G and Ca II H, 512², same sampling, ~11.18 s. Estimated 160 G files, 87.6 MB, ~175 MB paired. [Observing context](https://www.researchgate.net/publication/328035984_Manifestations_of_bright_points_observed_in_G-band_and_Ca_II_H_by_Hinode_SOT). Reserve this date for blind validation.
3. **[SUNRISE I / IMaX, balloon, MPS via NASA VSO](https://vso.nascom.nasa.gov/cgi/show_details?provider=MPS)** · [9 June 2009, 00:36:03–00:58:46](https://www2.mps.mpg.de/homes/solanki/publikationen/j404.pdf#page=2), quiet disk center, Fe I 525.02 nm, 0.055 arcsec/px (~40 km), restored resolution roughly 0.15–0.18 arcsec, 33 s. Roughly 42 snapshots. Budget ~176 MB for one 1024² float32 plane per time, before cropping or spectral and polarization planes. This is a size estimate. VSO catalogs intensity spectra. Availability of derived velocities, exact delivered dimensions, price in bytes and reuse terms remain unverified. Seek MPS/SUNRISE terms before release.

**Resolution exclusions.** [Solar Orbiter PHI/HRT](https://www.mps.mpg.de/solar-physics/solar-orbiter-phi) at typical close perihelion gives about 100 km per sample, only ~10 across. The [long Hinode supergranulation series](https://www.aanda.org/articles/aa/pdf/2009/09/aa11101-08.pdf#page=2) offers context but its binned BFI sampling gives only ~13. Neither enters the analysis. No ground-based observations used.

### Biological shortlist

All four records carry [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute creators, link the record and license, and indicate cropping, inversion, time changes and grading. Pixel sampling below does not imply equivalent optical resolving power.

1. **[Letort et al., EpiCure](https://zenodo.org/records/20607705)** · MovieEpitheliumFigure5.zip, 25.84 MB, includes corrected labels. Inspected movie1/raw.tif, 340 × 366 × 30, ImageJ interval 360 s, 3.218114 px/µm (0.311 µm/px). A 10 µm bar spans 32.2 px. Strong junctions, a little more background texture. **Verified division.** In data_generalisations/movie1, use x=0, y=210, width=145, height=135. Corrected label 454 at (67,278) in zero-based frame 27 becomes 616 and 624 at (47,269) and (91,272) in frame 28. Both persist into 29. The raw 8-bit movie shows the new junction. Use frames 24–29 for the reveal. The original unmodified ZIP is included as MovieEpitheliumFigure5.zip, credited to Gaëlle Letort et al. under CC BY 4.0. Match the events by phase and label each clock separately. Larger notumMovie.zip is 1.21 GB.
2. **[Natalie Dye, MPI-CBG wing discs](https://zenodo.org/records/22760592)** · Best quantitative match. E-cadherin–GFP apical 2D projections, curated lineages, curvature-corrected areas and actual frame times in cumultimesec.txt. Choose Ecd_20141010_P2.zip (508.30 MB), 0.208 µm/px, 5 min nominal cadence, 0.5 µm z steps. A 10 µm bar spans 48.1 px. Movie 5 has 0.196 µm/px. XY dimensions unavailable in record. Avoid movie 2 for representative proliferation per depositor. Metadata reviewed, no full ZIP download.
3. **[Villars, Letort & Levayer, DeXtrusion](https://zenodo.org/records/7586394)** · Best immediate visual match. Inspected 011.tif, 21.04 MB, 590 × 297 × 60, unsigned 16-bit. Bright junctions over very dark interiors. Its matching division and death ZIPs have 100 and 18 ROI entries, respectively. 008.tif is 13.67 MB and 39 frames with only three division entries. [Authors describe](https://pmc.ncbi.nlm.nih.gov/articles/PMC10323232/) 0.275 µm/px and 5 min for rescaled training data. The 011 TIFF says 1 px/µm and 60 s. Treat its calibration as unresolved. Use 011 for timing rehearsals without a scale bar. Invert luminance for dark lanes and keep the two axes at identical magnification.
4. **[MDCK light sheet](https://zenodo.org/records/15174037)** · 75.28 MB, membrane and nucleus, XY 0.178 µm/px, z 0.5 µm, 20 min between source stacks, selected points only. Useful for verifying what is actually dividing. Too sparse for the main beat. Stack dimensions unspecified.

The survey also screened [BioImage Archive](https://www.ebi.ac.uk/bioimage-archive/), [Dryad monolayers](https://datadryad.org/dataset/doi%3A10.5061/dryad.m37pvmdjf) and [additional Drosophila stacks](https://zenodo.org/records/4114074). The ranked records give clearer links between frames, junctions and event annotations. Do not substitute a z sweep for time.

## Unexpected Opportunities

* **Same field, different height sensitivity.** All 161 [Ca II H files](https://darts.isas.jaxa.jp/pub/hinode/sot/level0/2007/02/19/FG/H1900/) are included with the G-band originals. They start 1.579–1.614 s later. Blink from the G band into Ca II H to see which knots remain bright as the granular texture softens. Register the two filters separately before compositing. Broad Ca II H mixes heights and cannot supply a pure chromospheric layer or magnetic map.
* **Reveal the motion behind brightness.** [Jean-Marie Malherbe's five Hinode/NFI sequences](https://doi.org/10.57745/TT8JRX) include a 12.21 MB preview and 3.43 GB Dopplergram ZIP, Etalab 2.0. Fe I 557.6 nm, 0.08 or 0.16 arcsec sampling (~58 or 116 km). The finer mode meets the pixel criterion. Use a separate, dated insert showing velocity sign, never as a registered overlay here. For same-event vector magnetism plus velocity, pursue IMaX spectropolarimetry.
* **Pull back in scale.** The [48-hour Hinode observation](https://www.aanda.org/articles/aa/pdf/2009/09/aa11101-08.pdf#page=2) connects families of fragmenting granules to larger flows. Mark the epoch change and use a time-integrated flow map rather than drawing a fictitious enclosing wall.
* **Go beneath the surface.** [CO5BOLD quiet-Sun snapshots](https://zenodo.org/records/22281701) provide a 12 km simulation grid. Seven FITS entries are metadata pointing to HDF5 volumes. A labeled synthetic section could show return flows. It cannot reconstruct these particular granules.

## What the wider field says

**[Lewis’s law](https://pmc.ncbi.nlm.nih.gov/articles/PMC6525589/)** concerns average area at a given neighbor count. The trend is clear, though linearity is untested. **[Von Neumann’s law](https://journals.aps.org/pre/abstract/10.1103/PhysRevE.103.012610)** describes ideal two-dimensional foam coarsening. Its positive growth slope is absent from this check. It does not specify a division trigger.

|Opening neighbors|Interior observations|Mean area px²|Continuous 67 s tracks|Median area change px²|Grew|
|---:|---:|---:|---:|---:|---:|
|4|469|968|297|+42|56.6%|
|5|774|1262|578|+41|55.5%|
|6|643|1651|548|−0.5|50.0%|
|7|423|2094|370|−25.5|46.8%|
|8|174|2665|150|−281.5|36.0%|
|9|56|3353|46|−567.5|32.6%|

Every sixth exposure, starting at zero, centroids ≥55 px from edges. Only reciprocal uninterrupted tracks contribute changes. This censors splits, losses and difficult matches. Repeated observations are correlated, and regression to the mean and changing segmentation can affect the sign. These numbers cannot estimate unconditional survival.

**[Hertwig-style orientation](https://pmc.ncbi.nlm.nih.gov/articles/PMC13691091/)** is the stronger lead. For 121 persistent split candidates the median angle error was 29.6°, with 48 within 20°. For 61 parents with moment-axis ratio ≥1.5 the median was 22.3°, with 29 within 20°. Uniform independent directions would give 22.2% within 20°. Elongated masks can themselves favor such cuts. This conditional, retrospective comparison says nothing about *whether* the cell splits. On February 17 freeze the algorithm, include all eligible cells, compare with area-only and previous-growth baselines, separate merges from losses and preserve uncertain outcomes.

## Reproduction and grading

Run python fetch.py then python track.py in a fresh folder with FFmpeg, Python 3.12, NumPy 2.5.5, SciPy, Astropy 8.0.3, OpenCV 4.11 and scikit-image 0.26. The script reuses cache.npz if present. Regenerate the cache after any preprocessing change.

Two dark outer columns are replaced by adjacent values outside all delivered crops. Divide by interior frame mean, register consecutive band-pass images with subpixel ECC translations, accumulate offsets and resample the original normalized intensity once with cubic interpolation. This corrects bulk drift and flicker. No mission dark/flat correction, local destretch, invented frames or velocity inference. Occasional detector specks remain. Scale uses FITS CDELT1 and the geocentric solar distance, projected near disk center.

Watershed the negative smoothed intensity (σ 3.1 px), merge peaks with saddle prominence below 0.052 of frame mean, count contacts of ≥5 grid edges. Full basins include lane territory. Track reciprocal majority overlap, require two substantial successor regions persisting ≥8 exposures, and search nearby shrinking tracks with weak terminal peaks. The search yielded 121 possible splits, 64 fading tracks and 14 nonreused pairs after additional filters. Selected by outcome, visual separation, fade and orientation. The cut is perpendicular to the major moment axis six steps before the last parent, compared to daughter separation eight steps after that parent. It is an orientation test, not a fit to the narrowest waist.

Each pair folder contains 000.png–054.png and tracks.json. Divide 16-bit values by 28000 for relative intensity. The source is 16-bit storage with lower effective precision. No display curve is baked in. The zero-based crop is in aligned image coordinates. Source point minus subtract_xy minus crop origin gives local x,y, y downward. Close each vertex list. Neighbor counts use the full masks, not the number of simplified vertices. Daughter overlays stop after at most 13 frames or earlier if tracking fails. The 5 fps preview is accelerated, with independent clocks. Gold and blue show selected basins, green shows successors, and white dashes show the frozen cut.
