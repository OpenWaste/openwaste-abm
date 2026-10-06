// Interpolate by stable agent ID along recorded walking positions, never row index.
function route(points) {
  const lengths = [0];
  const longitudeScale = Math.cos(points[0][1] * Math.PI / 180);
  for (let i = 1; i < points.length; i++) {
    lengths.push(lengths[i-1] + Math.hypot(
      (points[i][0]-points[i-1][0])*longitudeScale, points[i][1]-points[i-1][1]));
  }
  return {points, lengths, total:lengths[lengths.length-1]};
}
function along(path, progress, withTail=false) {
  const distance = progress * path.total;
  let i = 1;
  while (i < path.lengths.length-1 && path.lengths[i] < distance) i++;
  if (path.points.length === 1) return {position:path.points[0], tail:[]};
  const span = path.lengths[i]-path.lengths[i-1];
  const t = span ? (distance-path.lengths[i-1])/span : 1;
  return {position:path.points[i-1].map((v, j)=>v+(path.points[i][j]-v)*t),
    tail:withTail ? path.points.slice(i) : []};
}
function population(people) {
  const dots = [], groups = new Map();
  for (const person of people) {
    if (person.exited) continue;
    if (person.travelling) {dots.push(person);continue;}
    const key = person.position.join(',');
    if (!groups.has(key)) groups.set(key,{position:person.position,count:0,types:{}});
    const group = groups.get(key);
    group.count++;
    group.types[person.agent_type]=(group.types[person.agent_type] || 0)+1;
  }
  const occupancy = [...groups.values()];
  for (const group of occupancy) group.detail = `${group.count} at destination\n`+
    Object.entries(group.types).sort().map(([type,count])=>`${type.replaceAll('_',' ')}: ${count}`).join('\n');
  return {people:dots,occupancy};
}
export class AgentMotion {
  constructor(frame) {this.frame=frame;this.tracks=[];this.duration=0;this.start=0;
    this.final=population(frame.people || []);this.fixed=this.final;}
  progress(now) {return this.duration ? Math.min(1,Math.max(0,(now-this.start)/this.duration)) : 1;}
  setFrame(frame, duration, now) {
    if (frame.epoch !== this.frame.epoch || frame.minute < this.frame.minute) {
      this.frame=frame;this.tracks=[];this.duration=0;this.final=population(frame.people);this.fixed=this.final;return;
    }
    if (frame.minute === this.frame.minute) return;
    const progress=this.progress(now);
    const oldTracks=new Map(this.tracks.map(track=>[track.person.id,track]));
    const previous=new Map(this.frame.people.filter(p=>!p.exited).map(p=>[p.id,p]));
    const fixed=[];
    this.tracks=[];
    for (const person of frame.people) {
      const old=previous.get(person.id);
      const unfinished=oldTracks.get(person.id);
      const remainder=unfinished && progress<1 ? along(unfinished.path,progress,true) : null;
      const points=remainder ? [remainder.position,...remainder.tail] : old ? [old.position] : [];
      points.push(...(person.motion || []),person.position);
      const path=route(points);
      if (duration>0 && path.total>1e-12) this.tracks.push({person,path});
      else fixed.push(person);
    }
    this.frame=frame;this.start=now;this.duration=duration;
    this.fixed=population(fixed);this.final=population(frame.people);
  }
  sample(now) {
    const progress=this.progress(now);
    if (progress>=1 || !this.tracks.length) return {...this.final,animating:false};
    return {people:[...this.fixed.people,...this.tracks.map(({person,path})=>
      ({...person,position:along(path,progress).position}))],
      occupancy:this.fixed.occupancy,animating:true};
  }
  settle() {this.duration=0;this.tracks=[];}
}

let loading;
function loadDeck() {
  if (!loading) loading = new Promise((resolve, reject) => {
    const url = 'https://cdn.jsdelivr.net/npm/deck.gl@9.1.14/dist.min.js';
    // Solara hosts RequireJS; the UMD bundle registers there instead of window.
    if (window.requirejs) {
      window.requirejs([url], resolve, reject);
      return;
    }
    const script = document.createElement('script');
    script.src = url;
    script.onload = () => window.deck ? resolve(window.deck) : reject(new Error('deck.gl unavailable'));
    script.onerror = () => reject(new Error('Could not load deck.gl'));
    document.head.appendChild(script);
  });
  return loading;
}

export default {async render({model, el}) {
  let library;
  try { library = await loadDeck(); } catch (error) { el.textContent = "Could not load deck.gl. Check network access and reload."; return; }
  const {Deck, MapView, WebMercatorViewport, GeoJsonLayer, ScatterplotLayer, BitmapLayer, TextLayer, TileLayer} = library;
  const root = document.createElement('div');
  root.style.cssText = `position:relative;width:100%;height:${model.get('height')};background:#eef0f1;overflow:hidden`;
  root.setAttribute('aria-label', 'deck.gl campus map');
  const canvas = document.createElement('canvas');
  canvas.setAttribute('aria-label', 'Campus paths, waste stations and people');
  root.appendChild(canvas);
  const attribution = document.createElement('div');
  attribution.style.cssText = 'position:absolute;right:0;bottom:0;background:#ffffffdd;font-size:11px;padding:2px 5px;z-index:2';
  attribution.innerHTML = model.get('attribution');
  root.appendChild(attribution);
  el.appendChild(root);
  const bounds = model.get('bounds');
  const initial = new WebMercatorViewport({width:root.clientWidth || 640,height:root.clientHeight || 427})
    .fitBounds([[bounds[0][1],bounds[0][0]],[bounds[1][1],bounds[1][0]]],{padding:model.get('height')==='100dvh'?Math.min(160,root.clientWidth/6,root.clientHeight/5):18});
  let viewState = {longitude:initial.longitude,latitude:initial.latitude,zoom:initial.zoom,pitch:0,bearing:0,maxZoom:22};
  const baseLayers = [
    new TileLayer({id:'basemap',data:model.get('tile_url'),minZoom:0,maxZoom:19,tileSize:256,
      getTileData: async ({index:{x,y,z},signal}) => {
        const url=model.get('tile_url').replace('{x}',x).replace('{y}',y).replace('{z}',z);
        const response=await fetch(url,{signal});
        if (!response.ok) throw new Error(`Basemap HTTP ${response.status}`);
        return createImageBitmap(await response.blob());
      },
      renderSubLayers: props => {
        const [[west,south],[east,north]] = props.tile.boundingBox;
        return new BitmapLayer(props,{id:`${props.id}-bitmap`,data:null,image:props.data,bounds:[west,south,east,north]});
      }}),
    new GeoJsonLayer({id:'buildings',data:model.get('buildings'),filled:true,stroked:true,
      getFillColor:[130,140,150,22],getLineColor:[95,105,115,160],lineWidthMinPixels:1}),
    new GeoJsonLayer({id:'paths',data:model.get('paths'),getLineColor:[63,81,181,210],lineWidthMinPixels:2})
  ];
  const motion = new AgentMotion(model.get('frame'));
  let display = motion.sample(performance.now());
  const layers = () => [...baseLayers,
    new ScatterplotLayer({id:'destination-occupancy',data:display.occupancy,
      getPosition:d=>d.position,getFillColor:[51,65,85,230],
      getRadius:7,radiusUnits:'pixels',
      stroked:true,getLineColor:[255,255,255],lineWidthMinPixels:2,pickable:true}),
    new ScatterplotLayer({id:'model-locations',data:model.get('locations'),
      getPosition:d=>d.position,getFillColor:[255,255,255,190],getRadius:5,radiusUnits:'pixels',
      stroked:true,getLineColor:[51,65,85],lineWidthMinPixels:2,pickable:true}),
    new ScatterplotLayer({id:'people',data:display.people,getPosition:d=>d.position,
      getFillColor:d=>d.color,getRadius:3,radiusUnits:'pixels',pickable:true}),
    new ScatterplotLayer({id:'stations',data:model.get('stations'),getPosition:d=>d.position,
      getFillColor:d=>d.color,getRadius:9,radiusUnits:'pixels',stroked:true,
      getLineColor:[255,255,255],lineWidthMinPixels:2,pickable:true,
      onClick:({object})=>{if(object){model.set('selected_station',{id:object.label,at:Date.now()});model.save_changes();}}}),
    new TextLayer({id:'station-labels',data:model.get('stations'),getPosition:d=>d.position,
      getText:d=>d.label,getColor:[40,45,50],getSize:12,getPixelOffset:[0,18],getTextAnchor:'middle'})
  ];
  function tooltip({object}) {
    if (!object) return null;
    const locations=model.get('locations') || [];
    if (object.location_id) {
      const group=display.occupancy.find(g=>g.position.every((v,i)=>Math.abs(v-object.access_position[i])<1e-9));
      return {text:object.detail+'\n'+(group ? group.detail : '0 at destination')};
    }
    if (object.types) {
      const names=locations.filter(l=>l.access_position.every((v,i)=>Math.abs(v-object.position[i])<1e-9)).map(l=>l.detail);
      return {text:[...names,object.detail].join('\n')};
    }
    return {text:object.detail || `Person ${object.id}: ${object.agent_type.replaceAll('_',' ')}`};
  }
  const status=document.createElement('div');status.setAttribute('role','status');root.appendChild(status);
  const deck = new Deck({canvas,parent:root,width:'100%',height:'100%',
    views:new MapView({repeat:false}),viewState,controller:{scrollZoom:false},
    onViewStateChange:({viewState:next})=>{viewState=next;deck.setProps({viewState});},
    layers:layers(),getTooltip:tooltip,
    onError:(error)=>{status.textContent='Map error: '+String(error.message).replace(/https?:[^\s]+/g,'[resource URL]');}
  });
  const controls = document.createElement('div');
  controls.style.cssText='position:absolute;right:16px;bottom:82px;z-index:2;display:flex;gap:4px';
  for (const [label,delta] of [['+',1],['−',-1]]) {
    const button=document.createElement('button');button.textContent=label;
    button.setAttribute('aria-label',delta>0?'Zoom in':'Zoom out');
    button.style.cssText='background:white;border:1px solid #bbb;width:30px;height:30px;font-size:20px';
    button.onclick=()=>{viewState={...viewState,zoom:Math.max(0,Math.min(22,viewState.zoom+delta))};deck.setProps({viewState});};
    controls.appendChild(button);
  }
  const fit=document.createElement('button');fit.textContent='Fit paths';fit.setAttribute('aria-label','Fit walking paths');
  fit.style.cssText='background:white;border:1px solid #bbb;padding:4px 8px';
  fit.onclick=()=>{const fitted=new WebMercatorViewport({width:root.clientWidth,height:root.clientHeight}).fitBounds([[bounds[0][1],bounds[0][0]],[bounds[1][1],bounds[1][0]]],{padding:80});viewState={...viewState,longitude:fitted.longitude,latitude:fitted.latitude,zoom:fitted.zoom,pitch:0,bearing:0};deck.setProps({viewState});};
  controls.appendChild(fit);
  root.appendChild(controls);
  let animationFrame = null;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  function draw(now) {
    animationFrame=null;
    display=motion.sample(now);
    deck.setProps({layers:layers()});
    if (display.animating) animationFrame=requestAnimationFrame(draw);
  }
  function update() {
    if (animationFrame !== null) cancelAnimationFrame(animationFrame);
    draw(performance.now());
  }
  function updateFrame() {
    motion.setFrame(model.get('frame'), reducedMotion.matches ? 0 : model.get('animation_ms'), performance.now());
    update();
  }
  function settle() {motion.settle();update();}
  function playbackChanged() {if (!model.get('playing')) settle();}
  function preferenceChanged() {if (reducedMotion.matches) settle();}
  model.on('change:frame',updateFrame);
  model.on('change:playing',playbackChanged);
  model.on('change:stations',update);
  model.on('change:locations',update);
  reducedMotion.addEventListener('change',preferenceChanged);
  return ()=>{
    if (animationFrame !== null) cancelAnimationFrame(animationFrame);
    model.off('change:frame',updateFrame);
    model.off('change:playing',playbackChanged);
    model.off('change:stations',update);
    model.off('change:locations',update);
    reducedMotion.removeEventListener('change',preferenceChanged);
    deck.finalize();root.remove();
  };
}};
