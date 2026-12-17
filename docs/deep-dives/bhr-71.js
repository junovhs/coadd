const media = "assets/bhr-71/";
const $ = selector => document.querySelector(selector);
const clamp = x => Math.min(1, Math.max(0,x));
const smooth = x => { x=clamp(x); return x*x*(3-2*x); };
// The standalone exports use the same timeline in native pixels.
export function drawStory(canvas, spec, visible, webb, time) {
  const c=canvas.getContext("2d"), W=canvas.width, H=Math.round(W*680/600);
  const {poses,beats}=spec;
  const i=Math.max(1,poses.findIndex(p=>p[0]>=time));
  const a=poses[i-1], b=poses[i];
  // Reach the close-up earlier and leave time to inspect it at rest.
  const f=smooth((time-a[0])/(.68*(b[0]-a[0])));
  const z=a[3]*Math.pow(b[3]/a[3],f);
  const x=a[1]+(b[1]-a[1])*f, y=a[2]+(b[2]-a[2])*f;

  // Preserve the full north-south extent and crop both bands identically.
  const top=Math.round(W*.20);
  const span=9608*W/H;
  const sample=(image)=>{
    const width=span*image.width/(11176*z), height=image.height/z;
    c.drawImage(image,x*image.width/11176-width/2,y*image.height/9608-height/2,
                width,height,0,0,W,H);
  };
  c.setTransform(1,0,0,1,0,top);
  c.save();
  c.beginPath(); c.rect(0,0,W,H); c.clip();
  c.imageSmoothingQuality='high';
  c.globalAlpha=1;
  sample(webb);
  const [startIn,full,back,finish]=spec.wipe;
  const fraction=Math.min(smooth((time-startIn)/(full-startIn)),smooth((finish-time)/(finish-back)));
  if(fraction>0){
    const edge=Math.round(fraction*W);
    c.save();
    c.beginPath(); c.rect(0,0,edge,H); c.clip();
    sample(visible);
    c.restore();
    if(fraction<1){
      c.save();
      c.translate(edge,H*.6); c.scale(W/393,W/393);
      c.fillStyle=c.strokeStyle='#ffcc72';
      c.fillRect(-.85,-393,1.7,786);
      c.beginPath(); c.arc(0,0,11,0,2*Math.PI);
      c.fillStyle='#101216'; c.fill(); c.lineWidth=1.25; c.stroke();
      c.beginPath();
      for(const d of [-1,1]){
        c.moveTo(2*d,-3.5); c.lineTo(6*d,0); c.lineTo(2*d,3.5);
      }
      c.stroke(); c.restore();
    }
  }
  c.setTransform(W/393,0,0,W/393,0,top);
  const scale=393*z/span;
  const screen=([u,v])=>[196.5+(u-x)*scale,H/W*196.5+(v-y)*scale];
  drawFeatures(c,spec,time,screen,scale);
  c.restore();
  c.setTransform(W/393,0,0,W/393,0,0);
  const index=beats.findLastIndex(beat=>beat[0]<=time);
  const [,eyebrow,title,subtitle,meta]=beats[index];
  const gold='#ffbf55', ink='#020306', gray='#b5b8c4';
  c.save();
  const header=top*393/W;
  c.fillStyle=ink; c.fillRect(0,0,393,header);
  c.fillStyle=gold; c.fillRect(0,0,3,header);
  c.font='bold 12px Arial'; c.letterSpacing='.8px'; c.fillText(eyebrow,15,17);
  c.letterSpacing='-.65px'; c.font='bold 26px Arial';
  c.fillStyle='#fff'; c.fillText(title,14,45,365);
  c.letterSpacing='0px'; c.font='17px Arial'; c.fillStyle='#e6e8ef';
  c.fillText(subtitle,15,66,362);

  // Below the uncropped field, show projected distance at the cloud and
  // elapsed film time. The ticks are story beats, not observation epochs.
  c.translate(0,header+H*393/W);
  c.fillStyle=ink; c.fillRect(0,-.15,393,64);
  c.translate(0,2);
  const au=z<1.55?10000:z<3.3?5000:z<6?2000:1000;
  const bar=au*scale/(.03122896*184);
  c.fillStyle=gray;
  c.fillRect(14,15,bar,1);
  for(const x of [14,14+bar])c.fillRect(x,12,1,7);
  c.font='11px Arial'; c.fillText('≈ '+au.toLocaleString('en-US')+' AU',bar+22,19);
  c.textAlign='right'; c.fillStyle='#e6e8ef'; c.font='14px Arial';
  c.fillText(meta,379,20);
  const progress=365*time/spec.duration;
  c.fillStyle='#585960'; c.fillRect(14,30,365,1);
  c.fillStyle=gold; c.fillRect(14,30,progress,1);
  for(const t of [0,2,5.1,8.65,12.15,16.2,spec.duration]){
    c.fillStyle=gray; c.beginPath(); c.arc(14+365*t/spec.duration,30.5,1.3,0,2*Math.PI); c.fill();
  }
  c.fillStyle=gold; c.beginPath(); c.arc(14+progress,30.5,2.8,0,2*Math.PI); c.fill();
  c.font='11px Arial'; c.fillStyle=gray;
  c.fillText('00:19',379,48);
  c.textAlign='center'; c.fillText('VISIBLE LIGHT  /  INFRARED',196.5,48);
  c.textAlign='left'; c.fillText('00:00',14,48);
  c.restore();
  return index;
}


// Use the same native-pixel geometry for the film and live Webb layer.
function drawFeatures(c,spec,time,screen,scale){
  function outline(){
    c.strokeStyle='rgba(0,0,0,.85)'; c.lineWidth=2.9; c.stroke();
    c.strokeStyle='#ffdc84'; c.lineWidth=1.45; c.stroke();
  }
  const [begin,end,walls]=spec.tunnel;
  if(time>begin && time<end){
    c.save();
    c.globalAlpha=smooth((time-begin)/.3)*smooth((end-time)/.3);
    c.setLineDash([5,3]);
    for(const wall of walls){
      const [tip,a,b,rim]=wall.map(screen);
      c.beginPath(); c.moveTo(...tip); c.bezierCurveTo(...a,...b,...rim);
      outline();
    }
    c.restore();
  }
  for(const [start,stop,cx,cy,r,label] of spec.rings) {
    if(time<start || time>stop) continue;
    c.globalAlpha=smooth((time-start)/.38)*smooth((stop-time)/.3);
    const [u,v]=screen([cx,cy]);
    c.beginPath(); c.arc(u,v,r*scale,0,Math.PI*2); outline();
    if(label){
      c.save();
      c.font='bold 13px Arial'; c.textAlign='center';
      c.fillStyle='#101216'; c.fillRect(u-22,v-r*scale-24,44,19);
      c.fillStyle='#ffdc84'; c.fillText(label,u,v-r*scale-10);
      c.restore();
    }
  }
  c.globalAlpha=1;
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
  const marks=$('#marks');
  let active=3, story;
  fetch(media+'story.json').then(response=>response.json()).then(data=>{
    story=data;
    project();
  }).catch(error=>console.error('Could not load BHR 71 guides',error));

  function annotate(p,q){
    if(!story || active===3)return;
    const dpr=Math.min(3,window.devicePixelRatio||1);
    const width=stage.clientWidth, height=stage.clientHeight;
    if(marks.width!==Math.round(width*dpr) || marks.height!==Math.round(height*dpr)){
      marks.width=Math.round(width*dpr);
      marks.height=Math.round(height*dpr);
    }
    const c=marks.getContext('2d');
    c.setTransform(dpr,0,0,dpr,0,0);
    c.clearRect(0,0,width,height);
    const scale=(q.x-p.x)/11176;
    const screen=([u,v])=>[p.x+u*scale,p.y+v*scale];
    // Suppress overlapping labels during the first part of a flight.
    marks.style.opacity=active===1 ? smooth((560*scale-50)/42) : 1;
    drawFeatures(c,story,story.stills[active],screen,scale);
  }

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
    annotate(p,q);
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
    active=i;
    marks.hidden=home;
    project();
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
