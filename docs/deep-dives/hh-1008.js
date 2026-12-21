const media = "assets/hh-1008/";
const $ = selector => document.querySelector(selector);
const clamp = x => Math.min(1, Math.max(0, x));
const smooth = x => { x = clamp(x); return x * x * (3 - 2 * x); };
const ease = x => .5 - .5 * Math.cos(Math.PI * clamp(x)); // sine in-out
const W = 7680, H = 4160;

function wipe() {
  const stage = $('#wipe'), grip = $('#grip'), before = $('#before'), block = $('#inspection');
  const viewer = OpenSeadragon({
    id: 'sky', tileSources: media + 'jwst_ir-r2208.dzi', showNavigationControl: false,
    drawer: 'canvas', homeFillsViewer: true, visibilityRatio: 1, constrainDuringPan: true, minZoomImageRatio: 1,
    animationTime: 1.15, springStiffness: 4, blendTime: .12, immediateRender: true,
    gestureSettingsMouse: { clickToZoom: false }, gestureSettingsTouch: { clickToZoom: false }
  });
  const vp = viewer.viewport;
  const places = [...document.querySelectorAll('.place')];
  const details = [
    ['The head', 'Hubble shows a dark ball with a bright crescent where ultraviolet light strikes it. Webb shows the cloud itself glowing, with point-like sources clustered near the lit front.'],
    ['Stars inside', 'Near this bright front edge sits PCYC 666, a young stellar object from the Pan-Carina catalog. Its core saturated Webb’s 4.4-micron band, so its color here is not reliable.'],
    ['The long stem', 'The pillar narrows into a thin, curling stem several light-years long. In visible light it is a shadow. In infrared its wrinkled surface and the stars behind it come through.'],
    [$('#feature').textContent, $('#note').textContent]
  ];
  // The Hubble layer is registered to the same 7,680 × 4,160 grid. Project its full extent
  // through the Webb camera and clip in screen space, independently of tile loading.
  function project() {
    const item = viewer.world.getItemAt(0);
    if (!item) return;
    const p = vp.pixelFromPoint(item.imageToViewportCoordinates(0, 0, true), true);
    const q = vp.pixelFromPoint(item.imageToViewportCoordinates(W, H, true), true);
    before.firstElementChild.style.transform =
      `translate3d(${p.x}px,${p.y}px,0) scale(${(q.x - p.x) / stage.clientWidth},${(q.y - p.y) / stage.clientHeight})`;
  }
  function resize() { vp.minZoomLevel = vp.getHomeZoom(); vp.maxZoomLevel = vp.getHomeZoom() * 15; project(); }
  viewer.addHandler('open', resize);
  // Swap in the full-resolution Hubble layer (same grid) once the page is up.
  viewer.addOnceHandler('tile-drawn', () => {
    const full = new Image();
    full.onload = () => { before.firstElementChild.src = full.src; project(); };
    full.src = media + 'hubble-7680.webp?v=r2208';
  });
  viewer.addHandler('resize', resize);
  viewer.addHandler('after-resize', () => {
    if (!tour && vp.getZoom(true) <= vp.getHomeZoom() * 1.08) vp.goHome(true);
    resize();
  });
  viewer.addHandler('animation', project);
  viewer.addHandler('update-viewport', project);
  viewer.addOnceHandler('tile-drawn', () => $('#fallback').hidden = true);
  let split = 0, flight, tour = 0, touched = false;
  function move(value) {
    split = 100 * clamp(value / 100);
    before.style.clipPath = `inset(0 ${100 - split}% 0 0)`;
    grip.style.left = split + '%';
    grip.setAttribute('aria-valuenow', Math.round(split));
  }
  function drag(e) {
    touched = true; cancelAnimationFrame(flight);
    const box = stage.getBoundingClientRect();
    move((e.clientX - box.left) * 100 / box.width);
  }
  grip.onpointerdown = e => {
    if (e.button !== 0) return;
    e.preventDefault(); grip.setPointerCapture(e.pointerId); drag(e);
  };
  grip.onpointermove = e => { if (grip.hasPointerCapture(e.pointerId)) drag(e); };
  grip.onkeydown = e => {
    const value = { ArrowLeft: split - 2, ArrowRight: split + 2, Home: 0, End: 100 }[e.key];
    if (value === undefined) return;
    e.preventDefault(); touched = true; cancelAnimationFrame(flight); move(value);
  };
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  // Close-up centres and zooms in native grid pixels (z = full width / visible width).
  const views = [[6545, 1935, 7.4], [6654, 2007, 14], [4700, 1920, 2.85]];
  // Opening shot: the full image holds for a beat, the divider sweeps out to 60% and back
  // to 6%, the camera zooms in on the left end and pans the whole pillar left to right in
  // 8 s, pushes in 10% on the head, holds, and zooms back out to the full image.
  // Any user input ends it where it is.
  const head = [6545, 1935];
  function settle() {
    cancelAnimationFrame(flight);
    if (touched) return;
    touched = true;
    const from = split, start = performance.now(), instant = reduced.matches;
    (function glide(now) {
      const f = instant ? 1 : clamp((now - start) / 700);
      move(from + (6 - from) * smooth(f));
      if (f < 1) flight = requestAnimationFrame(glide);
    })(start);
  }
  function endTour() { if (tour) { cancelAnimationFrame(tour); tour = 0; } }
  function frame(cx, cy, zoom) {
    const v = 1 / zoom, h = v * stage.clientHeight / stage.clientWidth, top = H / W;
    cx = Math.min(1 - v / 2, Math.max(v / 2, cx));
    cy = Math.min(top - h / 2, Math.max(h / 2, cy));
    vp.zoomTo(zoom, null, true); vp.panTo(new OpenSeadragon.Point(cx, cy), true);
  }
  // Start close enough that about 72% of the image width is in view, so the pan has room to travel.
  function startZoom() { return Math.max(vp.getHomeZoom(), 1 / .72); }
  const T = { hold: 1.2, out: 2.6, back: 2.8, zoomIn: 2.2, pan: 8, push: 2.6, dwell: 1.6, zoomOut: 2.8 };
  function opening() {
    if (reduced.matches) { move(6); touched = true; return; }
    const start = performance.now(), mid = H / W / 2;
    const wipeEnd = T.hold + T.out + T.back, panStart = wipeEnd + T.zoomIn, panEnd = panStart + T.pan;
    const pushEnd = panEnd + T.push, outStart = pushEnd + T.dwell, end = outStart + T.zoomOut;
    // Interpolate a view (centre x, centre y, zoom), zoom in log space so speed feels even.
    const mix = (a, b, f) => [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] * Math.pow(b[2] / a[2], f)];
    const step = now => {
      const t = (now - start) / 1000, z0 = startZoom(), zh = vp.getHomeZoom();
      const v = 1 / z0, left = v / 2, right = 1 - v / 2;
      const full = [.5, mid, zh], panFrom = [left, mid, z0], panTo = [right, mid, z0];
      const onHead = [head[0] / W, head[1] / W, z0 * 1.1];
      let view;
      if (t < wipeEnd) view = full;
      else if (t < panStart) view = mix(full, panFrom, ease((t - wipeEnd) / T.zoomIn));
      else if (t < panEnd) view = mix(panFrom, panTo, ease((t - panStart) / T.pan));
      else if (t < pushEnd) view = mix(panTo, onHead, ease((t - panEnd) / T.push));
      else if (t < outStart) view = onHead;
      else view = mix(onHead, full, ease((t - outStart) / T.zoomOut));
      if (t < end) frame(...view); else vp.goHome(true);
      if (!touched) {
        if (t < T.hold) move(0);
        else if (t < T.hold + T.out) move(60 * ease((t - T.hold) / T.out));
        else if (t < wipeEnd) move(60 - 54 * ease((t - T.hold - T.out) / T.back));
        else { move(6); touched = true; }
      }
      tour = t < end ? requestAnimationFrame(step) : 0;
    };
    tour = requestAnimationFrame(step);
  }
  // Cover the viewer until the opening frame is sharp, with a live tile count.
  const veil = $('#loading'), bar = veil.querySelector('i'), pct = veil.querySelector('b');
  let loaded = 0, shown = 0, ready = false, idle = 0;
  viewer.addHandler('tile-loaded', () => loaded++);
  (function meter() {
    if (ready) return;
    const q = viewer.imageLoader, waiting = q.jobQueue.length + q.jobsInProgress;
    shown = Math.max(shown, loaded + waiting ? loaded / (loaded + waiting) : 0);
    bar.style.transform = `scaleX(${shown})`;
    pct.textContent = Math.floor(shown * 100) + '%';
    // Queue drained after loading began: the opening frame is complete.
    idle = loaded && !waiting ? idle + 1 : 0;
    if (idle > 8) return reveal();
    requestAnimationFrame(meter);
  })();
  function reveal() {
    if (ready) return;
    ready = true;
    bar.style.transform = 'scaleX(1)'; pct.textContent = '100%';
    veil.classList.add('done');
    veil.dataset.revealedAt = Math.round(performance.now());
    opening();
  }
  viewer.addHandler('open', () => {
    const item = viewer.world.getItemAt(0);
    if (item.getFullyLoaded()) return reveal();
    item.addHandler('fully-loaded-change', e => { if (e.fullyLoaded) reveal(); });
  });
  setTimeout(reveal, 9000);
  ['pointerdown', 'wheel', 'touchstart'].forEach(type =>
    $('#sky').addEventListener(type, endTour, { capture: true, passive: true }));
  grip.addEventListener('pointerdown', () => { cancelAnimationFrame(flight); touched = true; });
  function visit(i) {
    const home = i === 3;
    places.forEach((btn, k) => btn.setAttribute('aria-pressed', k === i));
    [$('#feature').textContent, $('#note').textContent] = details[i];
    const instant = reduced.matches;
    if (home) vp.goHome(instant);
    else {
      const [x, y, z] = views[i];
      vp.fitBounds(new OpenSeadragon.Rect(x / W - .5 / z, (y - H / 2 / z) / W, 1 / z, H / W / z), instant);
    }
    endTour(); settle();
  }
  places.forEach((btn, i) => btn.onclick = () => visit(i));
  function sync() {
    const full = document.fullscreenElement || block.classList.contains('expanded');
    $('#expand').textContent = full ? 'Exit full screen' : 'Full screen ⛶';
    document.body.style.overflow = full ? 'hidden' : '';
  }
  $('#expand').onclick = async () => {
    if (document.fullscreenElement) return document.exitFullscreen();
    if (block.requestFullscreen && document.fullscreenEnabled) return block.requestFullscreen();
    block.classList.toggle('expanded'); sync();
  };
  document.addEventListener('fullscreenchange', sync);
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && block.classList.contains('expanded')) { block.classList.remove('expanded'); sync(); }
  });
}
// Size the viewer to the window space left under the headline, so it never hangs off the bottom.
function fit() {
  const block = $('#inspection');
  if (block) block.style.setProperty('--above', block.getBoundingClientRect().top + scrollY + 'px');
}
fit(); addEventListener('resize', fit);
if ($('#wipe')) wipe();
