(() => {
  const $ = id => document.getElementById(id);
  const film = $('film').querySelector('img');
  const toggle = $('toggle-film');
  const source = film.getAttribute('src');
  function showFilm(on) {
    film.hidden = !on;
    if (on) film.src = source;
    else film.removeAttribute('src');
    toggle.textContent = on ? 'Stop GIF' : 'Play GIF';
  }
  toggle.hidden = false;
  toggle.onclick = () => showFilm(film.hidden);
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) showFilm(false);
  const OSD = window.OpenSeadragon;
  if (!OSD) return;
  const visits = ['09-06','09-15','09-25','10-02','10-12','10-22','10-30','11-08','11-16','11-25'];
  const stops = [
    [4000,4000,8000,'Drag to pan or pinch to zoom. Choose Moving wisps to fly into the center and play the ten Hubble visits.'],
    [4000,4000,1030,'Watch the blue arcs above and to the right of the bright pair. Step back and forth to see the gap between the arcs and the stars grow.'],
    [4000,4000,470,'The lower right member of the bright pair is the pulsar. Its light saturates the detector. The star itself is far too small to resolve.'],
    [3420,2660,1830,'Follow the gold thread up from the left. It turns back on itself where the blue cavity meets a web of glowing gas.'],
    [4900,4250,1590,'A bright ridge runs diagonally across the blue glow. Zoom in to separate its many fine strands.'],
    [3400,5360,1620,'Trace the narrow plume down toward the edge. The bright thread splits into a fan of curling filaments.']
  ];
  const buttons = [...$('stops').children];
  const stage = $('stage');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const viewer = OSD({
    id: 'map', showNavigationControl: false, showNavigator: false,
    tileSources: {
      width: 8000, height: 8000, tileSize: 512, tileOverlap: 1, maxLevel: 13,
      getTileUrl: (level,x,y) => `assets/crab/tiles/${level}/${x}_${y}.webp`
    },
    animationTime: 1.15, springStiffness: 5, blendTime: reduced ? 0 : .15,
    maxZoomPixelRatio: 4, minZoomImageRatio: 1, visibilityRatio: .65,
    gestureSettingsMouse: {scrollToZoom:false, clickToZoom:false},
    gestureSettingsTouch: {clickToZoom:false}
  });
  const patch = document.createElement('canvas');
  patch.width = patch.height = 768;
  patch.style.pointerEvents = 'none';
  const ctx = patch.getContext('2d');
  const frames = [];
  let index = 0, timer, playing = false, selection = 0, ready = false;
  function display(i) {
    index = (i + visits.length) % visits.length;
    $('time').value = index;
    const iso = '2005-' + visits[index];
    $('date').dateTime = iso;
    $('date').textContent = new Date(iso).toLocaleDateString('en-US',
      {timeZone:'UTC',month:'short',day:'numeric',year:'numeric'});
    $('time').setAttribute('aria-valuetext', $('date').textContent);
    if (frames[index]) ctx.drawImage(frames[index],0,0);
  }
  function play(value) {
    playing = value;
    clearInterval(timer);
    $('play').textContent = playing ? 'Ⅱ Pause' : '▶ Play';
    if (playing && ready) timer = setInterval(() => display(index+1),250);
  }
  function focus(i) {
    selection = i;
    const [x,y,side,hint] = stops[i];
    $('hint').textContent = hint;
    buttons.forEach((b,k) => b.setAttribute('aria-pressed', k === i));
    if (!viewer.isOpen()) return;
    const bounds = new OSD.Rect((x-side/2)/8000,(y-side/2)/8000,side/8000,side/8000);
    viewer.viewport.fitBounds(bounds,reduced);
  }
  buttons.forEach((b,i) => {
    const [x,y] = stops[i];
    b.style.setProperty('--size', ['cover','cover','270%','530%','550%','550%'][i]);
    if (i>2) b.style.setProperty('--pos', `${(x-750)/65}% ${(y-750)/65}%`);
    b.onclick = () => { focus(i); play(i===1); };
  });
  function core() {
    if (selection !== 1 && selection !== 2) focus(1);
  }
  $('play').onclick = () => { if (!playing) core(); play(!playing); };
  function step(i) { play(false); core(); display(i); }
  $('prev').onclick = () => step(index-1);
  $('next').onclick = () => step(index+1);
  $('time').oninput = e => step(Number(e.target.value));
  $('fit').onclick = () => { focus(0); play(false); };
  for (const [id,ratio] of [['plus',1.6],['minus',1/1.6]]) {
    $(id).onclick = () => {
      viewer.viewport.zoomBy(ratio,null,reduced);
      viewer.viewport.applyConstraints(reduced);
    };
  }
  $('expand').onclick = () => {
    const big = stage.classList.toggle('big');
    $('expand').setAttribute('aria-pressed',big);
    $('expand').setAttribute('aria-label', big ? 'Exit expanded viewer' : 'Expand viewer');
    $('expand').textContent = big ? '×' : '⛶';
    for (const node of document.querySelectorAll('.mast,.foot,main > :not(#tour),#guide,.crab-intro')) node.inert = big;
  };
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && stage.classList.contains('big')) $('expand').click();
  });
  function scale() {
    const px = viewer.viewport.deltaPixelsFromPoints(new OSD.Point(1,0),true).x / 13.235;
    const length = [1,.5,.25,.1,.05,.025,.01].find(ly => ly*px < Math.min(105,stage.clientWidth*.21));
    $('scale').firstElementChild.style.width = (length*px)+'px';
    $('scale').lastElementChild.textContent = length+' ly';
  }
  viewer.addHandler('viewport-change',scale);
  viewer.addHandler('resize',scale);
  viewer.addHandler('open',async () => {
    focus(selection);
    scale();
    viewer.addOnceHandler('tile-drawn', () => { $('sky').firstElementChild.hidden = true; });
    try {
      const images = await Promise.all(visits.map(async (_,i) => {
        const img = new Image();
        img.src = `assets/crab/visit-${i}.webp`;
        await img.decode();
        return img;
      }));
      frames.push(...images);
      display(index);
      viewer.addOverlay({element:patch,location:new OSD.Rect(3616/8000,3616/8000,768/8000,768/8000),
        checkResize:false});
      ready = true;
      play(playing);
    } catch {
      play(false);
      $('clock').textContent = 'Playback unavailable. Try the film below or reload the page.';
    }
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) play(false); });
})();
