// --- Geometry & Physics Constants (1320x1320 reference space) ---
export const CONFIG = {
  W: 1320,
  FPS: 20,
  FOV_START: 811715, // ly (full rotated Hubble frame)
  FOV_END: 300,      // ly (VLBA 15 GHz common-beam frame)
  HUBBLE_CORE: { x: 654.8, y: 658.4 },
  VLBA_CORE: { x: 230.75, y: 378.77 }, // (188.8, 309.9) scaled 1080 -> 1320

  // 4-Act Timeline (seconds, total = 19.10s)
  T_DIVE_IN: 4.0,    // 0.00s -> 4.00s  (80 frames)
  T_TIMELAPSE: 12.2, // 4.00s -> 16.20s (118 epochs @ 0.10s + 0.40s settle)
  T_ZOOM_OUT: 1.4,   // 16.20s -> 17.60s (28 frames)
  T_END_HOLD: 1.5,   // 17.60s -> 19.10s (30 frames)
};

export const TOTAL_DURATION =
  CONFIG.T_DIVE_IN + CONFIG.T_TIMELAPSE + CONFIG.T_ZOOM_OUT + CONFIG.T_END_HOLD;

export const SCALE_GATES = [
  { sizeLy: 400000, label: "400,000 ly", color: "#c6ced8", highlight: false },
  { sizeLy: 100000, label: "100,000 ly", color: "#c6ced8", highlight: false },
  { sizeLy: 25000,  label: "25,000 ly",  color: "#c6ced8", highlight: false },
  { sizeLy: 5000,   label: "5,000 ly",   color: "#c6ced8", highlight: false },
  { sizeLy: 1500,   label: "1,500 ly",   color: "#ffffff", highlight: false },
  { sizeLy: 450,    label: "450 ly · 1 Hubble pixel", color: "#f5b242", highlight: true },
  { sizeLy: 300,    label: "300 ly",     color: "#ffffff", highlight: false },
];

export const CARDS = {
  hubble: {
    kicker: "QUASAR 3C 273 · HUBBLE VISIBLE LIGHT",
    title: "A supermassive black hole 2B light-years away",
    sub: "Full field ~800,000 ly · North up, east left",
  },
  dive: {
    kicker: "LOGARITHMIC SCALE DIVE",
    title: "Diving 2,700× deeper",
  },
  vlba1: {
    kicker: "MOJAVE / VLBA · 15 GHZ RADIO",
    title: "30 years of plasma knots in motion",
    sub: "Central 300 light-years · 118 real observations",
  },
  vlba2: {
    kicker: "APPARENT SUPERLUMINAL MOTION",
    title: "Plasma knots appear to outrun light",
    sub: "Viewing angle compresses light arrival times",
  },
};

// --- Easing & Helpers ---
export const clamp01 = (x) => Math.max(0, Math.min(1, x));
export const smoothstep = (x) => {
  const t = clamp01(x);
  return t * t * (3 - 2 * t);
};
export const quinticEase = (x) => {
  const t = clamp01(x);
  return t * t * t * (t * (t * 6 - 15) + 10);
};

export function formatLy(fov) {
  if (fov >= 10000) return `${(Math.round(fov / 1000) * 1000).toLocaleString()} ly`;
  if (fov >= 1000) return `${(Math.round(fov / 100) * 100).toLocaleString()} ly`;
  if (fov >= 400) return `${(Math.round(fov / 10) * 10).toLocaleString()} ly`;
  return `~${Math.round(fov).toLocaleString()} ly`;
}

export function dateToFraction(isoDate) {
  const first = Date.UTC(1995, 10, 6);
  const last = Date.UTC(2026, 4, 23);
  return clamp01((Date.parse(isoDate) - first) / (last - first));
}

// --- Pure Frame State Evaluator (works for rAF playback OR interactive scrubber) ---
export function evaluateState(tSec, epochs) {
  const t = ((tSec % TOTAL_DURATION) + TOTAL_DURATION) % TOTAL_DURATION;
  const { T_DIVE_IN, T_TIMELAPSE, T_ZOOM_OUT, FOV_START, FOV_END, HUBBLE_CORE, VLBA_CORE, W } = CONFIG;
  const logStart = Math.log10(FOV_START);
  const logEnd = Math.log10(FOV_END);

  // Determine normalized zoom progress e in [0 (Hubble), 1 (VLBA)]
  let act, u, e, epochIndex, ringAlpha = 0, hubbleCalloutAlpha = 0, vlbaHudAlpha = 0;
  let card = CARDS.hubble, cardAlpha = 1;

  if (t < T_DIVE_IN) {
    act = 1;
    u = t / T_DIVE_IN;
    e = quinticEase(u);
    epochIndex = 0;
    ringAlpha = smoothstep(u / 0.08);
    hubbleCalloutAlpha = 1 - smoothstep((u - 0.08) / 0.14);
    vlbaHudAlpha = u > 0.86 ? smoothstep((u - 0.86) / 0.14) : 0;
  } else if (t < T_DIVE_IN + T_TIMELAPSE) {
    act = 2;
    const localT = t - T_DIVE_IN;
    u = localT / T_TIMELAPSE;
    e = 1;
    epochIndex = Math.min(epochs.length - 1, Math.floor(localT / 0.1)); // 2 frames @ 20fps
    vlbaHudAlpha = 1;

    // Beat 1 -> Beat 2 crossfade at 5.5s into timelapse
    if (localT < 5.5) {
      card = CARDS.vlba1; cardAlpha = 1;
    } else if (localT < 5.8) {
      card = CARDS.vlba1; cardAlpha = 1 - smoothstep((localT - 5.5) / 0.3);
    } else if (localT < 6.1) {
      card = CARDS.vlba2; cardAlpha = smoothstep((localT - 5.8) / 0.3);
    } else {
      card = CARDS.vlba2; cardAlpha = 1;
    }
  } else if (t < T_DIVE_IN + T_TIMELAPSE + T_ZOOM_OUT) {
    act = 3;
    u = (t - T_DIVE_IN - T_TIMELAPSE) / T_ZOOM_OUT;
    e = 1 - quinticEase(u);
    epochIndex = epochs.length - 1;
    ringAlpha = 1 - smoothstep((u - 0.85) / 0.15);
    vlbaHudAlpha = u < 0.20 ? 1 - smoothstep(u / 0.20) : 0;
    hubbleCalloutAlpha = u > 0.72 ? smoothstep((u - 0.72) / 0.28) : 0;

    if (u < 0.22) {
      card = CARDS.vlba2; cardAlpha = 1 - smoothstep(u / 0.22);
    } else if (u > 0.72) {
      card = CARDS.hubble; cardAlpha = smoothstep((u - 0.72) / 0.28);
    } else {
      cardAlpha = 0;
    }
  } else {
    act = 4;
    u = 1;
    e = 0;
    epochIndex = 0;
    hubbleCalloutAlpha = 1;
    card = CARDS.hubble;
    cardAlpha = 1;
  }

  // Logarithmic FOV & Layer Transforms
  const fov = 10 ** (logStart + e * (logEnd - logStart));
  const zoom = FOV_START / fov;
  const logZ = Math.log10(zoom);

  const curCx = HUBBLE_CORE.x + e * (VLBA_CORE.x - HUBBLE_CORE.x);
  const curCy = HUBBLE_CORE.y + e * (VLBA_CORE.y - HUBBLE_CORE.y);

  // Hubble zoom and fade-out during the change of instruments
  const hAlpha = 1 - smoothstep((logZ - 0.78) / 0.78);
  const hZoom = Math.min(zoom, 32);
  const hTranslateX = ((curCx - HUBBLE_CORE.x * hZoom) / W) * 100;
  const hTranslateY = ((curCy - HUBBLE_CORE.y * hZoom) / W) * 100;

  // VLBA zoom & fade-in (crosses in around 2,800 ly -> 800 ly)
  const vScale = Math.max(0.08, FOV_END / fov);
  const vAlpha = smoothstep((logZ - 2.46) / 0.55);
  const vTranslateX = ((curCx - VLBA_CORE.x * vScale) / W) * 100;
  const vTranslateY = ((curCy - VLBA_CORE.y * vScale) / W) * 100;

  // Act 1 dynamic header text
  if (act === 1) {
    const diveSub =
      vAlpha < 0.25
        ? `Field: ${formatLy(fov)}  ·  ${Math.round(zoom).toLocaleString()}× zoom`
        : `Field: ${formatLy(fov)}  ·  switching to VLBA radio array`;
    const diveCard = { ...CARDS.dive, sub: diveSub };

    if (u < 0.18) { card = CARDS.hubble; cardAlpha = 1; }
    else if (u < 0.24) { card = CARDS.hubble; cardAlpha = 1 - smoothstep((u - 0.18) / 0.06); }
    else if (u < 0.30) { card = diveCard; cardAlpha = smoothstep((u - 0.24) / 0.06); }
    else if (u < 0.86) { card = diveCard; cardAlpha = 1; }
    else if (u < 0.93) { card = diveCard; cardAlpha = 1 - smoothstep((u - 0.86) / 0.07); }
    else { card = CARDS.vlba1; cardAlpha = smoothstep((u - 0.93) / 0.07); }
  }

  // Visible concentric scale rings in 1320x1320 SVG space
  const rings = SCALE_GATES.flatMap((gate) => {
    const rad = ((gate.sizeLy / fov) * W) * 0.5;
    if (rad < 24 || rad > W * 1.35 || ringAlpha <= 0.01) return [];
    const a = smoothstep((rad - 24) / 65) * (1 - smoothstep((rad - W * 0.55) / (W * 0.55))) * ringAlpha;
    if (a <= 0.02) return [];
    return [{ ...gate, cx: curCx, cy: curCy, rad, alpha: a }];
  });

  const dateStr = epochs[epochIndex];
  return {
    act, fov, zoom, epochIndex, dateStr,
    timelineFrac: dateToFraction(dateStr),
    card, cardAlpha, hubbleCalloutAlpha, vlbaHudAlpha,
    hubble: {
      alpha: hAlpha,
      transform: `translate(${hTranslateX}%, ${hTranslateY}%) scale(${hZoom})`,
    },
    vlba: {
      alpha: vAlpha,
      transform: `translate(${vTranslateX}%, ${vTranslateY}%) scale(${vScale})`,
    },
    rings,
  };
}

const byId = (id) => document.getElementById(id);
const portraitRange = byId("portraitRange");
const portraitFrame = byId("portraitFrame");
portraitRange.hidden = false;
function updatePortrait() {
  const archivalPercent = portraitRange.value;
  portraitFrame.style.setProperty("--wipe", archivalPercent + "%");
  portraitRange.setAttribute("aria-valuetext", archivalPercent + "% archival image");
}
portraitRange.addEventListener("input", updatePortrait);
updatePortrait();
portraitFrame.dataset.interactive = "";

function movePortrait(clientX) {
  const { left, width } = portraitFrame.getBoundingClientRect();
  portraitRange.value = Math.round(clamp01((clientX - left) / width) * 100);
  updatePortrait();
}

portraitFrame.addEventListener("pointerdown", (event) => {
  if (event.pointerType === "touch" || event.button !== 0) return;
  portraitFrame.setPointerCapture(event.pointerId);
  movePortrait(event.clientX);
});
portraitFrame.addEventListener("pointermove", (event) => {
  if (event.pointerType !== "touch" && portraitFrame.hasPointerCapture(event.pointerId)) movePortrait(event.clientX);
});

let portraitTouch;
portraitFrame.addEventListener("touchstart", (event) => {
  if (event.touches.length !== 1) {
    portraitTouch = undefined;
    return;
  }
  const { identifier, clientX, clientY } = event.touches[0];
  portraitTouch = { identifier, clientX, clientY, axis: undefined };
}, { passive: true });

portraitFrame.addEventListener("touchmove", (event) => {
  if (!portraitTouch || event.touches.length !== 1) return;
  const { clientX, clientY } = event.touches[0];
  if (!portraitTouch.axis) {
    const dx = Math.abs(clientX - portraitTouch.clientX);
    const dy = Math.abs(clientY - portraitTouch.clientY);
    if (Math.max(dx, dy) < 5) return;
    portraitTouch.axis = dx > dy ? "horizontal" : "vertical";
  }
  if (portraitTouch.axis === "horizontal") {
    if (event.cancelable) event.preventDefault();
    movePortrait(clientX);
  }
}, { passive: false });

portraitFrame.addEventListener("touchend", (event) => {
  if (!portraitTouch) return;
  const ended = Array.from(event.changedTouches).find(
    (touch) => touch.identifier === portraitTouch.identifier,
  );
  if (ended && !portraitTouch.axis) movePortrait(ended.clientX);
  portraitTouch = undefined;
}, { passive: true });
portraitFrame.addEventListener("touchcancel", () => { portraitTouch = undefined; });


const stage = byId("quasarStage");
const optical = byId("layerHubble");
const radio = byId("layerVlba");
const ctx = radio.getContext("2d", { alpha: false });
const play = byId("quasarPlay");
const zoomInput = byId("quasarZoom");
const epochInput = byId("quasarEpoch");
const status = byId("quasarStatus");
const atlasRoot = "assets/3c-273/viewer/";
const svgNS = "http://www.w3.org/2000/svg";
const radioFov = CONFIG.FOV_END;
const zoomLimit = CONFIG.FOV_START / radioFov * 3;
const dates = ["1995-11-06"];
const atlases = new Map();
let catalogPromise;
let catalog;
let drawnEpoch = -1;
let epoch = 0;
let zoom = 1;
let focus = [0.5, 0.5];
let playing = false;
let loadingTour = false;
let requestId = 0;
let position = 0;
let start = 0;
let currentFeature;
let actionToken = 0;
const pointers = new Map();

const features = {
  "hubble-field": { zoom: 1, focus: [0.5, 0.5], note: "The entire Hubble field, north up and east left." },
  "optical-jet": { zoom: 4, focus: [0.628, 0.635], note: "Bright knots trace the outer jet down and right of the quasar." },
  "spiral-galaxy": { zoom: 6, focus: [0.319, 0.642], note: "The golden spiral is a separate galaxy in the same Hubble field." },
  "radio-core": { zoom: 4100, focus: [0.24, 0.34], date: "1995-11-06", note: "The first radio observation. The brightest spot marks the reference core." },
  "knot-detachment": { zoom: 4900, focus: [0.39, 0.40], date: "2004-06-11", note: "Scrub nearby observations to follow the gap between the core and the downstream knot." },
  "latest-epoch": { zoom: 3250, focus: [0.50, 0.495], date: "2026-05-23", note: "The final observation shows a chain of knots down the radio jet." },
};

function getAtlas(index) {
  if (!atlases.has(index)) {
    const atlas = new Image();
    atlas.src = `${atlasRoot}radio-${String(index).padStart(2, "0")}.webp`;
    const entry = { atlas, ready: atlas.decode().catch((error) => {
      atlases.delete(index);
      throw error;
    }) };
    atlases.set(index, entry);
  }
  return atlases.get(index);
}

function getCatalog() {
  if (!catalogPromise) {
    catalogPromise = fetch(atlasRoot + "epochs.json").then((response) => {
      if (!response.ok) throw new Error("Epoch manifest failed");
      return response.json();
    }).then((data) => {
      catalog = data;
      dates.splice(0, dates.length, ...data.dates);
      epochInput.max = dates.length - 1;
      return data;
    }).catch((error) => {
      catalogPromise = undefined;
      throw error;
    });
  }
  return catalogPromise;
}

function drawEpoch(index) {
  if (!catalog) return false;
  if (drawnEpoch === index) return true;
  const { perAtlas, columns, cell } = catalog;
  const tile = index % perAtlas;
  const atlas = getAtlas(Math.floor(index / perAtlas)).atlas;
  if (!atlas.complete || !atlas.naturalWidth) return false;
  ctx.drawImage(atlas, (tile % columns) * cell, Math.floor(tile / columns) * cell,
    cell, cell, 0, 0, radio.width, radio.height);
  radio.dataset.epoch = dates[index];
  drawnEpoch = index;
  return true;
}

function renderRings(rings) {
  const group = byId("scaleRings");
  const nodes = [];
  for (const ring of rings) {
    const circle = document.createElementNS(svgNS, "circle");
    const label = document.createElementNS(svgNS, "text");
    for (const [key, value] of Object.entries({
      cx: ring.cx, cy: ring.cy, r: ring.rad, fill: "none", stroke: ring.color,
      "stroke-width": ring.highlight ? 3 : 1.6, opacity: ring.alpha,
    })) circle.setAttribute(key, value);
    const x = Math.max(160, Math.min(1160, ring.cx));
    const y = Math.max(204, Math.min(1170, ring.cy - ring.rad - 13));
    for (const [key, value] of Object.entries({
      x, y, "text-anchor": "middle", fill: ring.color, opacity: ring.alpha,
      class: ring.highlight ? "ring-label ring-label--highlight" : "ring-label",
    })) label.setAttribute(key, value);
    label.textContent = ring.label;
    nodes.push(circle, label);
  }
  if (nodes.length || group.firstChild) group.replaceChildren(...nodes);
}

function put(id, value) {
  const node = byId(id);
  if (node.textContent !== value) node.textContent = value;
}

function render(state) {
  const date = state.dateStr;
  optical.style.opacity = state.hubble.alpha;
  optical.style.transform = state.hubble.transform;
  const hasRadio = state.vlba.alpha > 0 && drawEpoch(state.epochIndex);
  radio.style.opacity = hasRadio ? state.vlba.alpha : 0;
  radio.style.transform = state.vlba.transform;
  byId("hubbleCallouts").style.opacity = state.hubbleCalloutAlpha;
  byId("hubbleFooter").style.opacity = state.hubbleCalloutAlpha;
  byId("vlbaFooter").style.opacity = hasRadio ? state.vlbaHudAlpha : 0;
  byId("hudHeader").style.opacity = state.cardAlpha;
  put("hudKicker", state.card.kicker);
  put("hudTitle", state.card.title);
  put("hudSub", state.card.sub);
  put("quasarField", formatLy(state.fov));
  put("quasarDate", date);
  put("vlbaDate", date.slice(0,7));
  const pct = `${state.timelineFrac * 100}%`;
  byId("timelineFill").style.width = pct;
  byId("timelineDot").style.left = pct;
  const barLy = state.fov < 125 ? 20 : 50;
  stage.querySelector(".scale-bar").style.width = `${100 * barLy / state.fov}cqw`;
  stage.querySelector(".scale-label").textContent = `${barLy} light-years`;
  zoomInput.value = Math.round(Math.log(state.zoom) / Math.log(zoomLimit) * 1000);
  zoomInput.setAttribute("aria-valuetext", formatLy(state.fov));
  epochInput.value = state.epochIndex;
  epochInput.setAttribute("aria-valuetext", date);
  renderRings(state.rings);
}

function markFeature(id) {
  currentFeature = id;
  for (const link of byId("quasarStops").querySelectorAll("a")) {
    if (link.hash === "#" + id) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}

function opticalMode(value = zoom) {
  return value < 290;
}

function visualScale(value = zoom) {
  const fov = CONFIG.FOV_START / value;
  return opticalMode(value) ? Math.min(value, 16) : radioFov / fov;
}

function panLimits(scale) {
  return Math.max(0, (1 - 1 / scale) / 2);
}

function fitFocus(point, value = zoom) {
  const limit = panLimits(visualScale(value));
  return point.map((v) => Math.max(0.5 - limit, Math.min(0.5 + limit, v)));
}

function renderManual() {
  const fov = CONFIG.FOV_START / zoom;
  const opticalVisible = opticalMode();
  const full = zoom === 1;
  const scale = visualScale();
  const transform = `translate(${(0.5 - focus[0] * scale) * 100}%, ${(0.5 - focus[1] * scale) * 100}%) scale(${scale})`;
  const rings = zoom > 16 && zoom < CONFIG.FOV_START / radioFov
    ? SCALE_GATES.flatMap((gate) => {
        const rad = 660 * gate.sizeLy / fov;
        return rad > 24 && rad < 570 ? [{ ...gate, rad, cx: 660, cy: 660, alpha: 0.75 }] : [];
      })
    : [];
  const card = full ? CARDS.hubble : opticalVisible
    ? { kicker: CARDS.hubble.kicker, title: zoom <= 16 ? "Exploring the Hubble field" : "Crossing to the radio scale", sub: `Field ${formatLy(fov)} · ${Math.round(zoom)}× zoom` }
    : { ...CARDS.vlba1, title: "The inner radio jet", sub: `Field ${formatLy(fov)} · North up, east left` };
  stage.dataset.zoomed = String(scale > 1);
  render({
    fov, zoom, epochIndex: epoch, dateStr: dates[epoch], rings, card, cardAlpha: 1,
    timelineFrac: dateToFraction(dates[epoch]),
    hubbleCalloutAlpha: full ? 1 : 0,
    vlbaHudAlpha: opticalVisible ? 0 : 1,
    hubble: { alpha: opticalVisible ? 1 - 0.58 * smoothstep((zoom - 16) / 80) : 0, transform },
    vlba: { alpha: opticalVisible ? 0 : 1, transform },
  });
}

function cancelTour({ resetPosition = true } = {}) {
  actionToken += 1;
  loadingTour = false;
  if (playing) cancelAnimationFrame(requestId);
  playing = false;
  if (resetPosition) position = 0;
  play.textContent = position ? "Resume the scale dive" : "Play the scale dive";
}

function fail() {
  status.textContent = "The radio frames could not load. Try again, or open the video below the viewer.";
}

async function updateRadio(token) {
  try {
    const data = await getCatalog();
    await getAtlas(Math.floor(epoch / data.perAtlas)).ready;
    if (token === actionToken && !playing) renderManual();
  } catch {
    if (token === actionToken) fail();
  }
}

function manualZoom(value, anchor = [0.5, 0.5]) {
  cancelTour();
  markFeature(undefined);
  status.textContent = "";
  const next = Math.max(1, Math.min(zoomLimit, value));
  if (opticalMode(next) !== opticalMode()) focus = [0.5, 0.5];
  const oldScale = visualScale();
  const nextScale = visualScale(next);
  focus = fitFocus(focus.map((coordinate, axis) =>
    coordinate + (anchor[axis] - 0.5) * (1 / oldScale - 1 / nextScale)), next);
  zoom = next;
  renderManual();
  if (!opticalMode()) updateRadio(actionToken);
}

async function jump(id) {
  const feature = features[id];
  if (!feature) return;
  cancelTour();
  const token = actionToken;
  status.textContent = feature.note;
  markFeature(id);
  if (feature.date) {
    try {
      const data = await getCatalog();
      if (token !== actionToken) return;
      const index = data.dates.indexOf(feature.date);
      if (index < 0) throw new Error("Feature observation unavailable");
      await getAtlas(Math.floor(index / data.perAtlas)).ready;
      if (token !== actionToken) return;
      epoch = index;
    } catch {
      if (token === actionToken) fail();
      return;
    }
  } else epoch = 0;
  zoom = feature.zoom;
  focus = fitFocus(feature.focus);
  renderManual();
}

function tick(now) {
  position = (now - start) / 1000;
  if (position >= TOTAL_DURATION) {
    cancelTour();
    jump("hubble-field");
    return;
  }
  const state = evaluateState(position, dates);
  zoom = state.zoom;
  focus = [0.5, 0.5];
  epoch = state.epochIndex;
  render(state);
  requestId = requestAnimationFrame(tick);
}

play.addEventListener("click", async () => {
  if (playing || loadingTour) {
    if (loadingTour) status.textContent = "";
    cancelTour({ resetPosition: false });
    return;
  }
  const token = ++actionToken;
  if (features[location.hash.slice(1)]) history.replaceState(null, "", location.pathname + location.search);
  loadingTour = true;
  play.textContent = "Cancel loading";
  status.textContent = "Loading the radio observations…";
  try {
    const data = await getCatalog();
    await Promise.all(Array.from({ length: Math.ceil(data.dates.length / data.perAtlas) },
      (_, index) => getAtlas(index).ready));
    if (token !== actionToken) return;
    loadingTour = false;
    playing = true;
    status.textContent = "";
    markFeature(undefined);
    play.textContent = "Pause";
    stage.dataset.zoomed = "false";
    start = performance.now() - position * 1000;
    requestId = requestAnimationFrame(tick);
  } catch {
    if (token === actionToken) {
      cancelTour();
      fail();
    }
  }
});

byId("quasarControls").hidden = false;
byId("quasarStops").hidden = false;
byId("quasarReset").addEventListener("click", () => {
  history.replaceState(null, "", location.pathname + location.search);
  jump("hubble-field");
});
byId("quasarIn").addEventListener("click", () => manualZoom(zoom * 2));
byId("quasarOut").addEventListener("click", () => manualZoom(zoom / 2));
zoomInput.addEventListener("input", () => manualZoom(zoomLimit ** (Number(zoomInput.value) / 1000)));
epochInput.addEventListener("input", async () => {
  const index = Number(epochInput.value);
  cancelTour();
  const token = actionToken;
  markFeature(undefined);
  status.textContent = "";
  try {
    const data = await getCatalog();
    await getAtlas(Math.floor(index / data.perAtlas)).ready;
    if (token !== actionToken) return;
    epoch = index;
    if (zoom < CONFIG.FOV_START / radioFov) {
      zoom = CONFIG.FOV_START / radioFov;
      focus = [0.5, 0.5];
    }
    renderManual();
  } catch {
    if (token === actionToken) fail();
  }
});

byId("quasarStops").addEventListener("click", (event) => {
  const link = event.target.closest("a");
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  if (location.hash !== link.hash) history.pushState(null, "", link.hash);
  jump(link.hash.slice(1));
});
function loadHash() {
  const id = location.hash.slice(1);
  if (features[id]) jump(id);
  else if (!id && currentFeature) jump("hubble-field");
}
window.addEventListener("hashchange", loadHash);
loadHash();

function fractionAt(event) {
  const bounds = stage.getBoundingClientRect();
  return [(event.clientX - bounds.left) / bounds.width, (event.clientY - bounds.top) / bounds.height];
}

function pan(dx, dy) {
  if (visualScale() <= 1) return;
  cancelTour();
  markFeature(undefined);
  focus = fitFocus([focus[0] - dx / visualScale(), focus[1] - dy / visualScale()]);
  renderManual();
}

stage.addEventListener("wheel", (event) => {
  if (document.activeElement !== stage && !event.ctrlKey) return;
  event.preventDefault();
  const direction = Math.sign(event.deltaY);
  manualZoom(zoom * (direction > 0 ? 1 / 1.4 : 1.4), fractionAt(event));
}, { passive: false });
stage.addEventListener("keydown", (event) => {
  const arrow = { ArrowLeft: [-0.08, 0], ArrowRight: [0.08, 0], ArrowUp: [0, -0.08], ArrowDown: [0, 0.08] };
  if (event.key === "+" || event.key === "=") manualZoom(zoom * 2);
  else if (event.key === "-") manualZoom(zoom / 2);
  else if (arrow[event.key] && visualScale() > 1) pan(...arrow[event.key]);
  else return;
  event.preventDefault();
});
stage.addEventListener("pointerdown", (event) => {
  if (event.button !== 0) return;
  stage.setPointerCapture(event.pointerId);
  pointers.set(event.pointerId, fractionAt(event));
  if (event.pointerType === "mouse") stage.focus({ preventScroll: true });
});
stage.addEventListener("pointermove", (event) => {
  const previous = pointers.get(event.pointerId);
  if (!previous) return;
  const point = fractionAt(event);
  pointers.set(event.pointerId, point);
  if (pointers.size === 2) {
    const other = [...pointers.entries()].find(([id]) => id !== event.pointerId)[1];
    const before = Math.hypot(previous[0] - other[0], previous[1] - other[1]);
    const after = Math.hypot(point[0] - other[0], point[1] - other[1]);
    if (before > 0.02) manualZoom(zoom * after / before, [(point[0] + other[0]) / 2, (point[1] + other[1]) / 2]);
  } else if (pointers.size === 1) pan(point[0] - previous[0], point[1] - previous[1]);
});
for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) {
  stage.addEventListener(event, ({ pointerId }) => pointers.delete(pointerId));
}
