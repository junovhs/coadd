const media = "assets/bhr-71/";
const $ = selector => document.querySelector(selector);
const clamp = x => Math.min(1, Math.max(0,x));
const smooth = x => { x=clamp(x); return x*x*(3-2*x); };
// The standalone exports use the same timeline in native pixels.
export function drawStory(canvas, spec, visible, webb, time) {
  const c=canvas.getContext("2d"), W=canvas.width, H=canvas.height;
  const {duration,loop,poses,beats,rings}=spec;
  const i=Math.max(1,poses.findIndex(p=>p[0]>=time));
  const a=poses[i-1], b=poses[i];
  const f=smooth((time-a[0])/(b[0]-a[0]));
  const z=a[3]*Math.pow(b[3]/a[3],f);
  const x=a[1]+(b[1]-a[1])*f, y=a[2]+(b[2]-a[2])*f;
  const mix=Math.min(clamp(time/beats[1][0]),clamp((duration-time)/loop));
  c.setTransform(1,0,0,1,0,0);
  c.imageSmoothingQuality='high';
  if(mix<1) c.drawImage(visible,0,0,W,H);
  c.globalAlpha=mix;
  const sx=(x/11176-.5/z)*webb.width, sy=(y/9608-.5/z)*webb.height;
  c.drawImage(webb,sx,sy,webb.width/z,webb.height/z,0,0,W,H);
  if(webb.detail && z>1.6) {
    c.globalAlpha=smooth((z-1.6)/.9);
    c.drawImage(webb.detail,W*(.5+(3800-x)*z/11176),H*(.5+(800-y)*z/9608),4000*W*z/11176,6000*H*z/9608);
  }
  c.setTransform(W/393,0,0,W/393,0,0);
  const scale=393*z/11176;
  for(const [start,stop,cx,cy,r] of rings) {
    if(time<start || time>stop) continue;
    c.globalAlpha=smooth((time-start)/.38)*smooth((stop-time)/.3);
    c.beginPath();
    c.arc(196.5+(cx-x)*scale,H/W*196.5+(cy-y)*scale,r*scale,0,Math.PI*2);
    c.strokeStyle='rgba(0,0,0,.68)'; c.lineWidth=2.1; c.stroke();
    c.strokeStyle='#ffe3a6'; c.lineWidth=1.05; c.stroke();
  }
  c.globalAlpha=1;
  const index=beats.findLastIndex(beat=>beat[0]<=time);
  const [, ,title,subtitle,meta]=beats[time>duration-loop/2?0:index];
  c.fillStyle='#0b0d11'; c.fillRect(0,0,294,48);
  c.fillStyle='#191c21'; c.fillRect(0,48,294,19);
  c.fillStyle='#fff'; c.font='bold 14.6px Arial'; c.fillText(title,9,19,276);
  c.fillStyle='#e8e8e9'; c.font='13.2px Arial'; c.fillText(subtitle,9,38,276);
  c.fillStyle='#b6bbc3'; c.font='11.5px Arial'; c.fillText(meta,9,61,276);
  return index;
}


function wipe() {
  const stage=$('#wipe'), grip=$('#grip'), before=$('#before'), block=$('#inspection');
  const viewer=OpenSeadragon({
    id:'sky', tileSources:media+'jwst_ir.dzi', showNavigationControl:false,
    drawer:'canvas', visibilityRatio:1, constrainDuringPan:true, minZoomImageRatio:1,
    animationTime:1.15, springStiffness:4, blendTime:.12, immediateRender:true,
    gestureSettingsMouse:{clickToZoom:false}, gestureSettingsTouch:{clickToZoom:false}
  });
  const vp=viewer.viewport;
  const places=[...document.querySelectorAll('.place')];
  const details=[
    ['The carved tunnel','Look just below the bright waist. Light from IRS 1 bounces off dust along the walls of a hollow swept out by flowing gas. The faint optical fan traces the same opening.'],
    ['Twin newborn stars','IRS 1 lies at the tip of the blue fan. Look a little to the right for the smaller orange fan around IRS 2. Each young star drives its own flow of gas.'],
    ['Where the jets hit','Trace the ragged red arcs toward the upper right. Fast gas catches up with slower material, heating molecules until they glow in infrared light.'],
    [$('#feature').textContent,$('#note').textContent]
  ];
  // The optical field fits in one texture. Project its entire extent through
  // the Webb camera and clip in screen space, independently of tile loading.
  function project(){
    const item=viewer.world.getItemAt(0);
    if(!item)return;
    const p=vp.pixelFromPoint(item.imageToViewportCoordinates(0,0,true),true);
    const q=vp.pixelFromPoint(item.imageToViewportCoordinates(11176,9608,true),true);
    before.firstElementChild.style.transform=
      `translate3d(${p.x}px,${p.y}px,0) scale(${(q.x-p.x)/stage.clientWidth},${(q.y-p.y)/stage.clientHeight})`;
  }
  function resize(){
    vp.maxZoomLevel=vp.getHomeZoom()*15;
    project();
  }
  viewer.addHandler('open',resize);
  viewer.addHandler('resize',resize);
  viewer.addHandler('after-resize',()=>{
    if(vp.getZoom(true)<=vp.getHomeZoom()*1.08)vp.goHome(true);
    resize();
  });
  viewer.addHandler('animation',project);
  viewer.addHandler('update-viewport',project);
  viewer.addOnceHandler('tile-drawn',()=>$('#fallback').hidden=true);
  let split=45, flight;
  function move(value){
    split=100*clamp(value/100);
    before.style.clipPath=`inset(0 ${100-split}% 0 0)`;
    grip.style.left=split+'%';
    grip.setAttribute('aria-valuenow',Math.round(split));
  }
  function drag(e){
    cancelAnimationFrame(flight);
    const box=stage.getBoundingClientRect();
    move((e.clientX-box.left)*100/box.width);
  }
  grip.onpointerdown=e=>{
    if(e.button!==0)return;
    e.preventDefault();
    grip.setPointerCapture(e.pointerId);
    drag(e);
  };
  grip.onpointermove=e=>{if(grip.hasPointerCapture(e.pointerId))drag(e);};
  grip.onkeydown=e=>{
    const value={ArrowLeft:split-2,ArrowRight:split+2,Home:0,End:100}[e.key];
    if(value===undefined)return;
    e.preventDefault();cancelAnimationFrame(flight);move(value);
  };
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  function visit(i){
    const home=i===3;
    places.forEach((btn,k)=>btn.setAttribute('aria-pressed',k===i));
    [$('#feature').textContent,$('#note').textContent]=details[i];
    const instant=reduced.matches;
    if(home)vp.goHome(instant);
    else {
      const [x,y,z]=[[5430,5190,4.3],[5810,4820,7.2],[6550,2690,3.15]][i];
      vp.fitBounds(new OpenSeadragon.Rect(x/11176-.5/z,(y-4804/z)/11176,1/z,9608/11176/z),instant);
    }
    cancelAnimationFrame(flight);
    const from=split, to=home?45:8, start=performance.now();
    function glide(now){
      const f=instant?1:clamp((now-start)/820);
      move(from+(to-from)*smooth(f));
      if(f<1)flight=requestAnimationFrame(glide);
    }
    glide(start);
  }
  places.forEach((btn,i)=>btn.onclick=()=>visit(i));
  $('#home').onclick=()=>visit(3);
  function sync(){
    const full=document.fullscreenElement || block.classList.contains('expanded');
    $('#expand').textContent=full?'Exit full screen':'Full screen ⛶';
    document.body.style.overflow=full?'hidden':'';
  }
  $('#expand').onclick=async()=>{
    if(document.fullscreenElement)return document.exitFullscreen();
    if(block.requestFullscreen && document.fullscreenEnabled)return block.requestFullscreen();
    block.classList.toggle('expanded');sync();
  };
  document.addEventListener('fullscreenchange',sync);
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape' && block.classList.contains('expanded')){
      block.classList.remove('expanded');sync();
    }
  });
}
if($('#wipe'))wipe();
