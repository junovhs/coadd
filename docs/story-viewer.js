/* Project Lookback shared story viewer.
 *
 * One viewer for every story page. The page supplies a JSON config in
 * <script type="application/json" id="viewer-config"> and this markup:
 *   [data-viewer] .viewer-stage > img.viewer-fallback + div.viewer-osd
 *   .viewer-layers (filled here), .viewer-zoom buttons, .viewer-marks,
 *   .viewer-note, and a .dl download menu whose links name a data-size.
 *
 * Config
 *   base        Deep Zoom (.dzi) path or {image: url} for the base view.
 *   states      {name: path or {image: url}} opaque composites that are
 *               faded over the base by the reveal slider.
 *   layers      [{id, label}] toggle buttons. stateFor maps the sorted,
 *               "+"-joined set of pressed ids to a state name.
 *   initial     {layers: [...], amount: 0-100}
 *   slider      {from, to} labels, or null for no slider.
 *   captions    {stateName | "base": text}
 *   marks       [{label, rect: [cx, cy, w, h], layers, amount, note, link}]
 *               rect is in pixels of an image rectWidth wide.
 *   downloads   {name, files: {stateName | "base": {sizeId: url}}, baseOnly: [stateName]}
 *
 * Downloads always give the full frame at the chosen size, showing the
 * layers and reveal currently set in the viewer. When the slider sits
 * between its ends, the two matching files are blended in the browser.
 */
(() => {
  "use strict";
  const root = document.querySelector("[data-viewer]");
  const configNode = document.getElementById("viewer-config");
  if (!root || !configNode) return;
  const config = JSON.parse(configNode.textContent);
  const $ = (selector) => root.querySelector(selector);
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const mobile = window.matchMedia("(max-width: 720px)");
  const layerIds = (config.layers || []).map((layer) => layer.id);
  const selected = new Set(config.initial?.layers ?? layerIds);
  let amount = config.initial?.amount ?? 100;
  let remembered = selected.size ? [...selected] : [...layerIds];
  let activeMark = null;

  const stateName = () => {
    if (!selected.size || amount === 0) return null;
    const key = [...selected].sort().join("+");
    return config.stateFor ? config.stateFor[key] ?? null : key;
  };

  /* ---------- Controls ---------- */
  const layerBox = $(".viewer-layers");
  const note = $(".viewer-note");
  const buttons = new Map();
  let slider = null;
  if (layerBox && layerIds.length) {
    for (const layer of config.layers) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = layer.label;
      button.className = "pill";
      button.addEventListener("click", () => {
        if (selected.has(layer.id)) selected.delete(layer.id);
        else selected.add(layer.id);
        if (selected.size) remembered = [...selected];
        if (selected.size && amount === 0) amount = 100;
        clearMark();
        update(true);
      });
      buttons.set(layer.id, button);
      layerBox.append(button);
    }
    if (config.slider) {
      const label = document.createElement("label");
      label.className = "reveal";
      label.innerHTML = "<span></span><input type=\"range\" min=\"0\" max=\"100\"><span></span>";
      const [from, input, to] = label.children;
      from.textContent = config.slider.from;
      to.textContent = config.slider.to;
      input.setAttribute("aria-label", config.slider.label || "Reveal the selected layers");
      input.addEventListener("input", () => {
        amount = Number(input.value);
        if (amount > 0 && !selected.size) remembered.forEach((id) => selected.add(id));
        clearMark();
        update(false);
      });
      slider = input;
      layerBox.append(label);
    }
    layerBox.hidden = false;
  }

  function syncControls() {
    for (const [id, button] of buttons) button.setAttribute("aria-pressed", String(selected.has(id) && amount > 0));
    if (slider) {
      slider.value = String(amount);
      slider.setAttribute("aria-valuetext", amount + "%");
    }
    if (note && !activeMark) {
      const text = config.captions?.[stateName() || "base"];
      note.textContent = text || "";
      note.hidden = !text;
    }
    syncDownloads();
  }

  /* ---------- Deep zoom ---------- */
  let viewer = null;
  let baseItem = null;
  const stateItems = new Map();
  let fadeFrame = 0;

  const tileSource = (source) => typeof source === "string" ? source : { type: "image", url: source.image };

  function render(animate) {
    if (!viewer) return;
    cancelAnimationFrame(fadeFrame);
    const target = new Map();
    const visible = stateName();
    for (const [name] of stateItems) target.set(name, name === visible ? amount / 100 : 0);
    if (!animate || motion.matches) {
      for (const [name, item] of stateItems) item.setOpacity(target.get(name));
      return;
    }
    const start = performance.now();
    const from = new Map([...stateItems].map(([name, item]) => [name, item.getOpacity()]));
    const step = (now) => {
      const t = Math.min(1, (now - start) / 320);
      const eased = t * t * (3 - 2 * t);
      for (const [name, item] of stateItems) item.setOpacity(from.get(name) + (target.get(name) - from.get(name)) * eased);
      if (t < 1) fadeFrame = requestAnimationFrame(step);
    };
    fadeFrame = requestAnimationFrame(step);
  }

  function update(animate) {
    syncControls();
    render(animate);
  }

  async function startZoom() {
    const element = $(".viewer-osd");
    if (!window.OpenSeadragon || !element) return;
    element.hidden = false;
    viewer = window.OpenSeadragon({
      element,
      drawer: "canvas",
      showNavigationControl: false,
      blendTime: 0.1,
      animationTime: 0.65,
      visibilityRatio: 1,
      constrainDuringPan: true,
      homeFillsViewer: mobile.matches,
      maxZoomPixelRatio: 2,
      imageLoaderLimit: 8,
      maxImageCacheCount: 160,
      gestureSettingsMouse: { clickToZoom: false, dblClickToZoom: true, scrollToZoom: false },
      minScrollDeltaTime: 0,
      showNavigator: !mobile.matches,
      navigatorPosition: "TOP_RIGHT",
      navigatorSizeRatio: 0.16,
      navigatorAutoFade: false,
    });
    mobile.addEventListener("change", (ev) => {
      if (!viewer) return;
      viewer.viewport.homeFillsViewer = ev.matches;
      viewer.viewport.goHome(true);
    });
    // The mouse wheel always scrolls the page, even over the image. Zoom with the
    // on-image controls, the slider, pinch or double-click.
    viewer.addHandler("canvas-scroll", (event) => { event.preventDefaultAction = true; event.preventDefault = false; });
    const add = (source, opacity) => new Promise((resolve, reject) => viewer.addTiledImage({
      tileSource: tileSource(source),
      opacity,
      preload: true,
      success: ({ item }) => resolve(item),
      error: reject,
    }));
    try {
      baseItem = await add(config.base, 1);
      for (const [name, source] of Object.entries(config.states || {})) stateItems.set(name, await add(source, 0));
    } catch {
      viewer.destroy();
      viewer = null;
      element.hidden = true;
      return;
    }
    viewer.viewport.goHome(true);
    render(false);
    // Keep the still image up until the opening view is fully drawn.
    const opening = [baseItem, stateItems.get(stateName())].filter(Boolean);
    const ready = () => {
      if (root.classList.contains("is-live") || !opening.every((item) => item.getFullyLoaded())) return;
      opening.forEach((item) => item.removeHandler("fully-loaded-change", ready));
      $(".viewer-fallback").hidden = true;
      root.classList.add("is-live");
    };
    opening.forEach((item) => item.addHandler("fully-loaded-change", ready));
    ready();

    const zoom = (factor) => viewer.viewport.zoomBy(factor, undefined, motion.matches).applyConstraints(motion.matches);
    const home = () => { viewer.viewport.goHome(motion.matches); clearMark(); syncControls(); };
    root.querySelectorAll("[data-zoom=in]").forEach((b) => b.addEventListener("click", () => zoom(1.6)));
    root.querySelectorAll("[data-zoom=out]").forEach((b) => b.addEventListener("click", () => zoom(1 / 1.6)));
    root.querySelectorAll("[data-zoom=home]").forEach((b) => b.addEventListener("click", home));
    zoomControls(zoom, home);
    setupMarks();
  }

  /* ---------- On-image zoom controls: badge, slider, readout ---------- */
  function zoomControls(zoom, home) {
    const stage = $(".viewer-stage");
    // Layers may be tiled at different sizes; report the most detailed one.
    const size = [baseItem, ...stateItems.values()].map((item) => item.getContentSize())
      .reduce((a, b) => (b.x > a.x ? b : a));
    const fmt = (n) => Math.round(n).toLocaleString("en-US");
    const vp = viewer.viewport;
    const lo = () => vp.getHomeZoom(), hi = () => vp.getMaxZoom();
    const maxTimes = hi() / lo();

    const badge = document.createElement("div");
    badge.className = "vz-badge";
    badge.innerHTML = `<b>Zoomable image</b><span>${fmt(size.x)} × ${fmt(size.y)} px · up to ${Math.round(maxTimes)}× deep</span><em>Drag to pan · use + / − or the slider to zoom in</em>`;
    stage.append(badge);

    const bar = document.createElement("div");
    bar.className = "vz";
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Zoom");
    bar.innerHTML = '<button type="button" class="vz-btn" data-vz="out" aria-label="Zoom out">−</button>' +
      '<input class="vz-range" type="range" min="0" max="1000" value="0" aria-label="Zoom level">' +
      '<button type="button" class="vz-btn" data-vz="in" aria-label="Zoom in">+</button>' +
      '<output class="vz-read">1×</output>' +
      '<button type="button" class="vz-btn vz-fit" data-vz="home" aria-label="Fit the whole image">⤢</button>';
    stage.append(bar);
    const range = bar.querySelector(".vz-range"), read = bar.querySelector(".vz-read");
    bar.querySelector("[data-vz=in]").addEventListener("click", () => zoom(1.6));
    bar.querySelector("[data-vz=out]").addEventListener("click", () => zoom(1 / 1.6));
    bar.querySelector("[data-vz=home]").addEventListener("click", home);
    let dragging = false;
    range.addEventListener("input", () => {
      dragging = true;
      const z = lo() * Math.pow(hi() / lo(), Number(range.value) / 1000);
      vp.zoomTo(z, undefined, true);
      vp.applyConstraints(true);
    });
    range.addEventListener("change", () => { dragging = false; });
    const sync = () => {
      const z = vp.getZoom(true), times = z / lo();
      if (!dragging) range.value = String(Math.round(1000 * Math.log(Math.max(1, z / lo())) / Math.log(hi() / lo())));
      const native = baseItem.viewportToImageZoom(z) * window.devicePixelRatio;
      read.textContent = native >= 0.98 ? `${times.toFixed(times < 10 ? 1 : 0)}× · full res` : `${times.toFixed(times < 10 ? 1 : 0)}×`;
      range.style.setProperty("--p", (Number(range.value) / 10) + "%");
    };
    viewer.addHandler("animation", sync);
    viewer.addHandler("zoom", sync);
    viewer.addHandler("resize", sync);
    sync();
    const engaged = () => root.classList.add("vz-engaged");
    ["canvas-drag", "zoom"].forEach((e) => viewer.addHandler(e, () => { if (vp.getZoom() > lo() * 1.05) engaged(); }));
    viewer.addHandler("canvas-drag", engaged);
  }

  /* ---------- Jump-to marks ---------- */
  const markBox = $(".viewer-marks");
  const markButtons = [];
  function clearMark() {
    activeMark = null;
    markButtons.forEach((button) => button.setAttribute("aria-pressed", "false"));
  }
  function setupMarks() {
    if (!markBox || !config.marks?.length) return;
    const scale = baseItem.getContentSize().x / (config.rectWidth || baseItem.getContentSize().x);
    for (const mark of config.marks) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "pill";
      button.textContent = mark.label;
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", () => {
        const [cx, cy, w, h] = mark.rect;
        viewer.viewport.fitBoundsWithConstraints(
          baseItem.imageToViewportRectangle((cx - w / 2) * scale, (cy - h / 2) * scale, w * scale, h * scale),
          motion.matches,
        );
        if (mark.layers) {
          selected.clear();
          mark.layers.forEach((id) => selected.add(id));
          if (selected.size) remembered = [...selected];
          amount = mark.amount ?? 100;
        }
        activeMark = mark;
        markButtons.forEach((entry) => entry.setAttribute("aria-pressed", String(entry === button)));
        update(true);
        if (note) {
          note.textContent = "";
          const strong = document.createElement("strong");
          strong.textContent = mark.label + ". ";
          note.append(strong, mark.note || "");
          if (mark.link) {
            const link = document.createElement("a");
            link.href = mark.link;
            link.textContent = " Read more";
            note.append(link);
          }
          note.hidden = false;
        }
        const box = $(".viewer-stage").getBoundingClientRect();
        if (box.top < 0 || box.bottom > window.innerHeight) {
          $(".viewer-stage").scrollIntoView({ block: "center", behavior: motion.matches ? "auto" : "smooth" });
        }
      });
      markButtons.push(button);
      markBox.append(button);
    }
    markBox.hidden = false;
  }

  /* ---------- Downloads ---------- */
  const menuButton = root.querySelector(".dl > button");
  const menu = root.querySelector(".dl-menu");
  const links = [...root.querySelectorAll(".dl-menu a[data-size]")];
  const status = root.querySelector(".dl-status");
  const downloads = config.downloads || { files: {} };
  const fileFor = (state, size) => (downloads.files[state] || {})[size];
  const downloadState = () => {
    const state = stateName();
    return state && !(downloads.baseOnly || []).includes(state) ? state : null;
  };

  function syncDownloads() {
    const state = downloadState();
    const blending = state && amount < 100;
    for (const link of links) {
      const href = fileFor(state || "base", link.dataset.size);
      if (href) link.href = href;
      link.dataset.blend = blending ? "1" : "";
    }
    const view = root.querySelector(".dl-view");
    if (view) {
      const label = state ? (config.downloadLabels?.[state] || state) : (config.downloadLabels?.base || "");
      view.textContent = label ? (blending ? `${label}, ${amount}% revealed` : label) : "";
    }
  }

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.decoding = "async";
      image.onload = () => resolve(image);
      image.onerror = reject;
      image.src = src;
    });
  }

  async function blendDownload(link) {
    const state = downloadState();
    const size = link.dataset.size;
    const [w, h] = link.dataset.dims.split("x").map(Number);
    if (status) { status.textContent = "Preparing your image…"; status.hidden = false; }
    try {
      const [base, top] = await Promise.all([loadImage(fileFor("base", size)), loadImage(fileFor(state, size))]);
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const context = canvas.getContext("2d");
      context.drawImage(base, 0, 0, w, h);
      context.globalAlpha = amount / 100;
      context.drawImage(top, 0, 0, w, h);
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.94));
      const url = URL.createObjectURL(blob);
      const save = document.createElement("a");
      save.href = url;
      save.download = `${downloads.name}-${state}-${amount}pct-${size}.jpg`;
      document.body.append(save);
      save.click();
      save.remove();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
      if (status) status.hidden = true;
    } catch {
      if (status) status.textContent = "That size could not be prepared here. Try a smaller size.";
    }
  }

  if (menuButton && menu) {
    const close = () => { menu.hidden = true; menuButton.setAttribute("aria-expanded", "false"); };
    menuButton.addEventListener("click", () => {
      const open = menu.hidden;
      menu.hidden = !open;
      menuButton.setAttribute("aria-expanded", String(open));
    });
    document.addEventListener("click", (event) => { if (!root.querySelector(".dl").contains(event.target)) close(); });
    document.addEventListener("keydown", (event) => { if (event.key === "Escape") close(); });
    for (const link of links) {
      link.addEventListener("click", (event) => {
        if (link.dataset.blend === "1") {
          event.preventDefault();
          blendDownload(link);
        }
        close();
      });
    }
  }

  /* ---------- Before / after wipe ---------- */
  for (const wipe of document.querySelectorAll("[data-wipe]")) {
    const stage = wipe.querySelector(".wipe-stage");
    const range = wipe.querySelector("input[type=range]");
    const [before, after] = stage.querySelectorAll("img");
    const set = () => stage.style.setProperty("--reveal", range.value + "%");
    range.addEventListener("input", set);
    set();
    const choices = [...wipe.querySelectorAll("[data-before]")];
    for (const choice of choices) {
      choice.addEventListener("click", () => {
        before.src = choice.dataset.before;
        after.src = choice.dataset.after;
        const caption = wipe.querySelector(".wipe-caption");
        if (caption) caption.textContent = choice.dataset.caption;
        choices.forEach((entry) => entry.setAttribute("aria-pressed", String(entry === choice)));
      });
    }
    wipe.classList.add("is-live");
  }

  syncControls();
  startZoom();
})();
