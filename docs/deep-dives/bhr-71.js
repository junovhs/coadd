const media = "assets/bhr-71/";
const $ = selector => document.querySelector(selector);
const clamp = x => Math.min(1, Math.max(0,x));
const smooth = x => { x=clamp(x); return x*x*(3-2*x); };
const image = async src => {
  const img = new Image();
  img.src=src;
  await img.decode();
  return img;
};

// The player and the offline renderer draw the same timeline in native pixels.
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

async function story(){
  const canvas=$('#story'), play=$('#play'), range=$('#timeline'), stops=$('#stops');
  const [spec,visible,webb]=await Promise.all([
    fetch(media+'story.json').then(r=>r.json()),image(media+'optical-1536.webp'),image(media+'jwst_ir-2794.webp')
  ]);
  let t=0, running=false, stamp, raf, prev=-1, full=webb;
  range.max=spec.duration;
  function paint(){
    const idx=drawStory(canvas,spec,visible,full,t);
    range.value=t;
    $('#clock').textContent=t.toFixed(1)+' / '+spec.duration+' s';
    if(prev!==idx){
      [...stops.children].forEach((el,j)=>el.setAttribute('aria-current',idx===j?'location':'false'));
      canvas.setAttribute('aria-label',spec.beats[idx].slice(2).join('. '));
      prev=idx;
    }
  }
  function tick(now){
    t=(t+(now-stamp)*Number($('#speed').value)/1000)%spec.duration;
    stamp=now; paint(); raf=requestAnimationFrame(tick);
  }
  function pause(){
    cancelAnimationFrame(raf); running=false; play.textContent='Play story';
  }
  function seek(value){pause(); t=value; paint();}
  const chapters=['Blue and gold light in the cavity','Find IRS 1 and IRS 2','Where the gas hits the cloud'];
  spec.stills.forEach((time,i)=>{
    const btn=document.createElement('button');
    btn.className='chapter';
    const img=new Image();
    img.src=media+'chapter-'+i+'.webp'; img.alt='';
    const title=document.createElement('strong');
    title.textContent=spec.beats[i+2][1];
    const hint=document.createElement('span');
    hint.textContent=chapters[i];
    btn.append(img,title,hint);
    btn.onclick=()=>seek(time);
    stops.append(btn);
  });
  function step(direction){
    const frame=Math.round(t*30)+direction;
    seek(Math.max(0,Math.min(spec.duration,frame/30)));
  }
  $('#back').onclick=()=>step(-1);
  $('#forward').onclick=()=>step(1);
  $('#speed').oninput=()=>{$('#rate').textContent=$('#speed').value+'×';stamp=performance.now();};
  play.onclick=()=>{
    if(running) return pause();
    running=true; play.textContent='Pause';stamp=performance.now();raf=requestAnimationFrame(tick);
  };
  range.oninput=()=>seek(+range.value);
  $('#restart').onclick=()=>seek(0);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause();});
  paint(); play.disabled=false;range.disabled=false;
  // Use the high-resolution crop around the stars without a 107 MP mobile decode.
  image(media+'story-detail.webp').then(img=>{webb.detail=img;paint();}).catch(()=>{});
}

function wipe(){
  const stage=$('#wipe'), range=$('#split'), handle=$('#grip'), block=$('#inspection');
  const viewer=OpenSeadragon({id:'sky',showNavigationControl:false,showNavigator:false,
    animationTime:.45,blendTime:.18,visibilityRatio:1,constrainDuringPan:true,
    minZoomImageRatio:1,maxZoomPixelRatio:30,homeFillsViewer:false,
    gestureSettingsMouse:{clickToZoom:false},gestureSettingsTouch:{clickToZoom:false}});
  let mode='split', left, right;
  const items={};
  function clip(){
    if(!left || !right)return;
    const fraction=+range.value/100;
    const point=viewer.viewport.pointFromPixel(new OpenSeadragon.Point(stage.clientWidth*fraction,0),true);
    const x=left.viewportToImageCoordinates(point,true).x;
    left.setClip(new OpenSeadragon.Rect(0,0,Math.max(.001,Math.min(x,11176)),9608));
    handle.style.left=range.value+'%';
  }
  function select(key){
    mode=key;
    for(const [name,item] of Object.entries(items)){
      item.setOpacity(name===key || (key==='split' && ['optical','jwst_ir'].includes(name))?1:0);
    }
    if(left)left.setClip(null);
    handle.hidden=key!=='split';range.hidden=key!=='split';$('#labels').hidden=key!=='split';
    if(key==='split')clip();
    for(const btn of document.querySelectorAll('[data-view]'))btn.setAttribute('aria-pressed',btn.dataset.view===key);
  }
  const layers=['jwst_ir','optical','f200w','f360m'];
  function load(i){
    const name=layers[i];
    viewer.addTiledImage({tileSource:media+name+'.dzi',opacity:i>1?0:1,success:({item})=>{
      items[name]=item;right=items.jwst_ir;left=items.optical;
      if(!i){viewer.viewport.goHome(true);limit();}
      select(mode);
      if(i+1<layers.length)load(i+1);
      else document.querySelectorAll('[data-view]').forEach(el=>el.disabled=false);
    }});
  }
  function limit(){viewer.viewport.maxZoomLevel=viewer.viewport.getHomeZoom()*15;}
  function update(){
    if(!right)return;
    if(mode==='split')clip();
    $('#zoom').textContent=(viewer.viewport.getZoom(true)/viewer.viewport.getHomeZoom()).toFixed(1)+'×';
  }
  viewer.addHandler('viewport-change',update);
  viewer.addHandler('resize',()=>{limit();update();});
  viewer.addHandler('animation',update);
  viewer.addHandler('animation-finish',update);
  for(const btn of document.querySelectorAll('[data-view]')){
    btn.disabled=true; btn.onclick=()=>select(btn.dataset.view);
  }
  // At home, dragging anywhere scrubs the comparison. At magnification,
  // leave the field free to pan and move the split with its grip.
  stage.addEventListener('pointerdown',e=>{
    if(mode!=='split'||!right||e.button!==0)return;
    if(!handle.contains(e.target) && viewer.viewport.getZoom(true)>viewer.viewport.getHomeZoom()*1.01)return;
    e.stopPropagation();e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    range.value=100*clamp((e.clientX-stage.getBoundingClientRect().left)/stage.clientWidth);
    clip();
  },true);
  handle.onpointermove=e=>{
    if(!handle.hasPointerCapture(e.pointerId))return;
    range.value=100*clamp((e.clientX-stage.getBoundingClientRect().left)/stage.clientWidth);clip();
  };
  range.oninput=clip;
  $('#plus').onclick=()=>{viewer.viewport.zoomBy(1.6);viewer.viewport.applyConstraints();};
  $('#minus').onclick=()=>{viewer.viewport.zoomBy(1/1.6);viewer.viewport.applyConstraints();};
  $('#home').onclick=()=>viewer.viewport.goHome();
  $('#expand').onclick=async()=>{
    if(document.fullscreenElement)await document.exitFullscreen();
    else if(block.requestFullscreen)await block.requestFullscreen();
    else {block.classList.toggle('expanded');sync();}
  };
  function sync(){
    $('#expand').textContent=document.fullscreenElement||block.classList.contains('expanded')?'Exit full screen':'Full screen';
    requestAnimationFrame(()=>{limit();viewer.viewport.goHome(true);update();});
  }
  document.addEventListener('fullscreenchange',sync);
  load(0);
}
if(document.querySelector('#wipe')){
  wipe();
  story().catch(()=>{$('#play').textContent='Story unavailable';});
}
