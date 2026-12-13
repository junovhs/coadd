# Crab blue and gold masters

Use the original build_crab_backdrop.py and build_crab_epochs.py outputs under ~/crab. The camera and delivery scripts use that same default path. The environment needs numpy 2.0 or newer, scipy, astropy, OpenCV, Pillow, ffmpeg with libx264 and prores_ks, and gifsicle.

1. Run `python scripts/crab_clean.py` to build temporary display mosaics in ~/crab/graded/support. It uses the input drizzle context maps to flag compact single-filter spikes near singly covered pixels. Where possible it substitutes multiply exposed area measurements at the same sky coordinate. The fallback is a local same-band estimate. This can suppress small real structures, so reserve the result for display. The calibrated inputs stay unchanged.
2. Run `python scripts/crab_masters.py --preview` for a small visual check, then `python scripts/crab_masters.py` for the full scene. It writes the September 6 Studio bundle, 16-bit animated PNG and ProRes 422 HQ clip. Keep cleanup.json and provenance.json from support before discarding temporary products.
3. Run `python scripts/crab_camera.py` for the fixed 80 arcsec view and the separate 60 fps zoom. Only the APNG is needed at this point. All three scripts overwrite their own generated products on rerun.

Only the central 768 of 8000 pixels vary. The later outer field spans 2019–24. A shared low-frequency RGB correction across the 2005 visits retains the wide-field lighting through the transition. The color mapping emphasizes F550M in blue and F606W excess in gold. This is a qualitative composite, with saturation at the pulsar and mixed observation years. See the original CSV for observation times. Motion runs at four observations per second with uneven time intervals presented at equal durations. No temporal interpolation is used.

To edit, place the 4 fps ProRes clip on a 60 fps timeline, repeat it, and use frame sampling. Animate camera scale independently of playback. The example starts at 420 arcsec, reaches 52 arcsec after 10 seconds, then holds framing for the last two passes.
