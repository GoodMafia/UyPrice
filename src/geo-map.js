// Detailed offline vector atlas, based on a local OSM snapshot.
// Price predictions use the original model and geographic data.
const atlas={ready:false,mode:'scheme',loading:false,loadError:false,request:0,last:null,seq:0,message:null};
const pointOk=(a,b)=>Number.isFinite(a)&&Number.isFinite(b)&&!!zoneFor(a,b);
function labelPoint(name,rings){
  const p=geo.examples[name];if(p&&zoneFor(...p)===name)return p;
  const r=[...rings].sort((a,b)=>b.length-a.length)[0];
  const mean=r.reduce((acc,[b,a])=>[acc[0]+a/r.length,acc[1]+b/r.length],[0,0]);
  if(zoneFor(...mean)===name)return mean;
  return null;
}
const districtLabels=Object.entries(geo.zones).map(([n,r])=>[n,labelPoint(n,r)]).filter(x=>x[1]);
function labelScheme(xy,z,near){
  const placed=[];
  const add=(name,a,b,cls,offset=0)=>{
    const [u,v]=xy(a,b);const yy=v+offset, width=name.length*5.8+12;
    if(u-width/2<2||u+width/2>538||yy<12||yy>230)return;
    if(placed.some(p=>Math.abs(p[0]-u)<(p[2]+width)/2&&Math.abs(p[1]-yy)<15))return;
    const n=document.createElementNS('http://www.w3.org/2000/svg','text');
    n.setAttribute('x',u);n.setAttribute('y',yy);n.setAttribute('text-anchor','middle');n.setAttribute('class',cls);n.textContent=name;map.append(n);
    placed.push([u,yy,width]);
  };
  if(z&&zoom>1)near.forEach(p=>add(p.name,p.lat,p.lon,'schemePoi',-9));
  districtLabels.slice().sort((a,b)=>Number(b[0]===z)-Number(a[0]===z)).forEach(([n,[a,b]])=>add(local(n),a,b,'schemeLabel',14));
}
function atlasMessage(ru,en){atlas.message=ru?[ru,en]:null;$('addressMessage').hidden=!ru;$('addressMessage').textContent=ru?t(ru,en):'';}
function closeResults(){$('addressResults').hidden=true;$('addressResults').replaceChildren();}
const canvas=$('streetCanvas'),ctx=canvas.getContext('2d');
let atlasData, tiles, searchIndex, center=[22000,20000], scale=.060,w=0,h=0,raf=0, selected=null,selectedNear=[],pointer=null;
const Q=(a,b)=>[(b-69)*1e5,(a-41.1)*1e5];
const unQ=(x,y)=>[y/1e5+41.1,x/1e5+69];
const clamp=(a,b,c)=>Math.max(b,Math.min(c,a));
const screen=(x,y)=>[w/2+(x-center[0])*scale*.75,h/2-(y-center[1])*scale];
const world=(x,y)=>[center[0]+(x-w/2)/(scale*.75),center[1]-(y-h/2)/scale];
function nameOf(a){return lang?(a[0]||a[2]||a[1]):(a[1]||a[0]||a[2]);}
let atlasPromise;
async function initializeAtlas(){
 if(atlas.ready)return;
 if(atlasPromise)return atlasPromise;
 atlas.loading=true;atlas.loadError=false;mapUI();
 atlasPromise=(async()=>{
   const el=$('mapData');
   let bytes;
   if(el.textContent.trim())bytes=Uint8Array.from(atob(el.textContent.trim()),c=>c.charCodeAt(0));
   else {
     const resp=await fetch(el.dataset.src);
     if(!resp.ok)throw new Error('Atlas HTTP '+resp.status);
     bytes=new Uint8Array(await resp.arrayBuffer());
   }
   const json=bytes[0]===31&&bytes[1]===139
      ?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text()
      :new TextDecoder().decode(bytes);
   atlasData=JSON.parse(json);
 tiles=new Map();
 const insert=(type,row,coords)=>{
  let x0=Infinity,y0=Infinity,x1=-Infinity,y1=-Infinity;
  for(let i=0;i<(type==='address'?2:coords.length);i+=2){x0=Math.min(x0,coords[i]);x1=Math.max(x1,coords[i]);y0=Math.min(y0,coords[i+1]);y1=Math.max(y1,coords[i+1]);}
  const obj={type,row,coords,x0,y0,x1,y1};
  for(let i=Math.floor(x0/2000);i<=Math.floor(x1/2000);i++)for(let j=Math.floor(y0/2000);j<=Math.floor(y1/2000);j++){
   const key=i+','+j;if(!tiles.has(key))tiles.set(key,[]);tiles.get(key).push(obj);
  }
 };
 for(const r of atlasData.roads)insert('road',r,r[4]);
 for(const r of atlasData.buildings)insert('building',r,r);
 for(const r of atlasData.green)insert('green',r,r);
 for(const r of atlasData.water)insert('water',r,r[1]);
 for(const r of atlasData.places)insert('place',r,[r[1],r[2]]);
 for(const r of atlasData.addresses)insert('address',r,r);
 $('mapData').textContent='';
 atlas.ready=true;
 })();
 try{await atlasPromise;}catch(err){atlasData=null;atlas.loadError=true;throw err;}
 finally{atlas.loading=false;atlasPromise=null;mapUI();}
}
function visibleObjects(){
 const [x0,y1]=world(-20,-20),[x1,y0]=world(w+20,h+20),out=new Set();
 for(let i=Math.floor(x0/2000);i<=Math.floor(x1/2000);i++)for(let j=Math.floor(y0/2000);j<=Math.floor(y1/2000);j++)for(const v of tiles.get(i+','+j)||[]){
   if((scale>.13||v.type!=='building')&&(scale>.37||v.type!=='address')&&v.x0<=x1&&v.x1>=x0&&v.y0<=y1&&v.y1>=y0)out.add(v);
 }
 return [...out];
}
function path(coords){
 ctx.beginPath();for(let i=0;i<coords.length;i+=2){const [x,y]=screen(coords[i],coords[i+1]);i?ctx.lineTo(x,y):ctx.moveTo(x,y);}
}
function paintAtlas(){
 raf=0;if(atlas.mode!=='street'||view!==3||!atlasData)return;
 const rect=canvas.getBoundingClientRect();w=rect.width;h=rect.height;if(w<20||h<20)return;
 const dpr=Math.min(devicePixelRatio||1,2),cw=Math.round(w*dpr),ch=Math.round(h*dpr);
 if(canvas.width!==cw||canvas.height!==ch){canvas.width=cw;canvas.height=ch;}
 ctx.setTransform(dpr,0,0,dpr,0,0);ctx.fillStyle='#f1f2ec';ctx.fillRect(0,0,w,h);ctx.lineJoin='round';ctx.lineCap='round';
 const objects=visibleObjects(),roads=[[],[],[],[],[]],buildings=[],places=[],greens=[],water=[],addresses=[];
 for(const item of objects){
  if(item.type==='road')roads[item.row[0]].push(item);
  else if(item.type==='building')buildings.push(item);
  else if(item.type==='place')places.push(item);
  else if(item.type==='address')addresses.push(item);
  else if(item.type==='green')greens.push(item);
  else water.push(item);
 }
 ctx.fillStyle='#dfebd6';for(const v of greens){path(v.coords);ctx.fill();}
 for(const v of water){path(v.coords);ctx.fillStyle='#b9dcf3';ctx.strokeStyle='#9bc8e6';ctx.lineWidth=v.row[0]?1:2;v.row[0]?ctx.fill():ctx.stroke();}
 if(scale>.13){ctx.fillStyle='#dce0db';ctx.strokeStyle='#cbd1cb';ctx.lineWidth=.7;for(const v of buildings){path(v.coords);ctx.fill();ctx.stroke();}}
 for(const [n,rings] of Object.entries(geo.zones)){
  ctx.strokeStyle=n===selected?.z?'#799dbf':'#a3b4c2';ctx.lineWidth=n===selected?.z?1.6:1;ctx.setLineDash([4,4]);
  for(const ring of rings){const c=ring.flatMap(([b,a])=>Q(a,b));path(c);ctx.stroke();}
 }
 ctx.setLineDash([]);
 const widths=[scale>.15?6.5:4.6,scale>.15?5.5:3.1,scale>.15?4.2:2.1,scale>.15?3.3:1.3,scale>.22?2.2:.7];
 for(let i=4;i>=0;i--){
  if(i===4&&scale<.11||i===3&&scale<.035||i===2&&scale<.019)continue;
  ctx.strokeStyle=i===0?'#dbc395':i===1?'#d8d6bf':'#d7d9d4';ctx.lineWidth=widths[i]+1.5;
  for(const v of roads[i]){path(v.coords);ctx.stroke();}
  ctx.strokeStyle=i===0?'#fff0cd':i===1?'#fff9e9':'#ffffff';ctx.lineWidth=widths[i];
  for(const v of roads[i]){path(v.coords);ctx.stroke();}
 }
 // Declutter labels: reserve a bounding rectangle before drawing.
 const used=[];const fits=(x,y,width,height=13)=>{
   if(x-width/2<6||x+width/2>w-7||y-height/2<6||y+height/2>h-25)return false;
   if(used.some(p=>Math.abs(p.x-x)<(p.width+width)/2+3&&Math.abs(p.y-y)<(p.height+height)/2+3))return false;
   used.push({x,y,width,height});return true;
 };
 function label(name,x,y,color='#465466',size=11,weight=500,angle=0){
  if(!name)return false;ctx.font=weight+' '+size+'px Inter,Arial,sans-serif';
  const width=ctx.measureText(name).width+5,bbx=Math.abs(Math.cos(angle))*width+Math.abs(Math.sin(angle))*(size+4),bby=Math.abs(Math.sin(angle))*width+Math.abs(Math.cos(angle))*(size+4);
  if(!fits(x,y,bbx,bby))return false;
  ctx.save();ctx.translate(x,y);ctx.rotate(angle);ctx.textAlign='center';ctx.textBaseline='middle';ctx.lineWidth=3.4;ctx.strokeStyle='#fafbf8';ctx.strokeText(name,0,0);ctx.fillStyle=color;ctx.fillText(name,0,0);ctx.restore();return true;
 }
 if(selected){
  const [px,py]=screen(...Q(selected.a,selected.b));fits(px,py,26,26);
  selectedNear.forEach((p,i)=>{
   const [x,y]=screen(...Q(p.lat,p.lon));
   if(i<3){ctx.strokeStyle=colors[i];ctx.lineWidth=1.4;ctx.setLineDash([4,4]);ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(x,y);ctx.stroke();ctx.setLineDash([]);}
   if(x>=0&&x<=w&&y>=0&&y<=h){ctx.fillStyle=colors[i];ctx.beginPath();ctx.arc(x,y,5,0,2*Math.PI);ctx.fill();ctx.strokeStyle='white';ctx.lineWidth=1.5;ctx.stroke();label(p.name,x,y-12,colors[i],10,600);}
  });
 }
 for(const [name,[a,b]] of districtLabels){const [x,y]=screen(...Q(a,b));if(scale<.125)label(local(name),x,y,'#2c5474',12,700);}
 // Draw OSM features with locally stored names (metro, malls, parks, quarters).
 for(const v of places){
   const [type,qx,qy,...ns]=v.row;if(type===4&&scale<.14||type===3&&scale<.055||type===2&&scale<.06)continue;
   const [x,y]=screen(qx,qy);const col=type<3?colors[type]:'#5b7382';
   if(x<0||x>w||y<0||y>h)continue;
   if(type<3){ctx.fillStyle=col;ctx.beginPath();ctx.arc(x,y,3,0,Math.PI*2);ctx.fill();}
   label(nameOf(ns),x,y-8,col,type===3?10:10,600);
 }
 const drawn=new Set();
 for(let k=0;k<=3;k++){
   if(scale<[.027,.055,.09,.15][k])continue;
   for(const v of roads[k]){
     const name=nameOf(v.row.slice(1,4));if(!name||drawn.has(name))continue;
     let best=null;for(let i=2;i<v.coords.length;i+=2){
       const [x1,y1]=screen(v.coords[i-2],v.coords[i-1]),[x2,y2]=screen(v.coords[i],v.coords[i+1]);
       const x=(x1+x2)/2,y=(y1+y2)/2,len=Math.hypot(x2-x1,y2-y1);
       // Prefer a long visible segment; shorter ways can still be labelled horizontally.
       if(x<20||x>w-20||y<20||y>h-30)continue;
       if(!best||len>best.len)best={x,y,len,angle:Math.atan2(y2-y1,x2-x1)};
     }
     if(!best)continue;let angle=best.angle;if(angle>Math.PI/2)angle-=Math.PI;if(angle<-Math.PI/2)angle+=Math.PI;
     if(label(name,best.x,best.y,'#52616a',10,500,best.len>20?angle:0))drawn.add(name);
   }
 }
 for(const v of addresses){
   const [x,y]=screen(v.row[0],v.row[1]);label(v.row[3],x,y,'#657078',10,500);
 }
 if(selected){const [x,y]=screen(...Q(selected.a,selected.b));ctx.fillStyle='#ec521e';ctx.beginPath();ctx.arc(x,y,10,0,Math.PI*2);ctx.fill();ctx.strokeStyle='white';ctx.lineWidth=3;ctx.stroke();ctx.fillStyle='#fff';ctx.beginPath();ctx.arc(x,y,2.7,0,Math.PI*2);ctx.fill();}
 // Scale in metres based on latitude; north is up.
 const metresPerPixel=1.112/scale,dist=[50,100,200,500,1000,2000,5000].filter(m=>m/metresPerPixel<103).at(-1)||50,px=dist/metresPerPixel;
 ctx.fillStyle='#ffffffdf';ctx.fillRect(8,h-31,Math.max(px+12,68),23);ctx.strokeStyle='#48647b';ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(14,h-19);ctx.lineTo(14,h-15);ctx.lineTo(14+px,h-15);ctx.lineTo(14+px,h-19);ctx.stroke();ctx.font='10px Inter,Arial';ctx.fillStyle='#48647b';ctx.textAlign='left';ctx.textBaseline='alphabetic';ctx.fillText(dist>=1000?(dist/1000)+t(' км',' km'):dist+t(' м',' m'),14,h-20);
}
function renderAtlas(){if(!raf)raf=requestAnimationFrame(paintAtlas);}
function zoomAtlas(factor,x=w/2,y=h/2){const old=world(x,y);scale=clamp(scale*factor,.018,1.55);const now=world(x,y);center[0]+=old[0]-now[0];center[1]+=old[1]-now[1];renderAtlas();}
function mapUI(){
 $('streetMode').textContent=t('Карта улиц','Street map');$('schemeMode').textContent=t('Схема','Diagram');
 $('mapModes').setAttribute('aria-label',t('Вид карты','Map view'));
 $('streetMode').setAttribute('aria-pressed',String(atlas.mode==='street'));$('schemeMode').setAttribute('aria-pressed',String(atlas.mode==='scheme'));
 $('streetMap').hidden=atlas.mode!=='street';map.toggleAttribute('hidden',atlas.mode==='street');$('schemeZoom').hidden=atlas.mode==='street';
 $('centerMap').hidden=atlas.mode!=='street';$('centerMap').textContent=t('К метке','Center pin');
 $('atlasPlus').setAttribute('aria-label',t('Приблизить','Zoom in'));$('atlasMinus').setAttribute('aria-label',t('Отдалить','Zoom out'));
 canvas.setAttribute('aria-label',t('Подробная карта Ташкента. Нажми, чтобы выбрать точку. Стрелки перемещают карту, плюс и минус меняют масштаб.','Detailed Tashkent map. Click to choose a point. Arrow keys pan; plus and minus zoom.'));
 $('addressLabel').textContent=t('Поиск по адресу','Find an address');$('address').placeholder=t('Улица и дом или ориентир','Street and number or landmark');$('addressGo').textContent=t('Найти','Find');
 $('onlineSearch').textContent=t('Искать онлайн (Photon)','Search online (Photon)');
 $('externalMap').textContent=t('Открыть в Google Maps','Open Google Maps');$('mapState').dataset.state='offline';$('mapState').textContent=atlas.loading?t('Загружаем карту…','Loading map…'):atlas.loadError?t('Карта недоступна','Map unavailable'):atlas.ready?t('Карта OSM загружена','OSM map loaded'):t('Схема · OSM','Diagram · OSM');
 $('streetMode').disabled=atlas.loading;$('addressGo').disabled=atlas.loading;
 $('mapHint').textContent=atlas.mode==='street'?t('Нажми для оценки. Перетаскивай карту, увеличивай колесом или кнопками.','Click to estimate. Drag to pan; use the wheel or buttons to zoom.'):t('Схема районов и ближайших объектов.','Diagram of districts and nearby landmarks.');
 const labels=[t('Метро','Metro'),t('ТЦ / ТРЦ','Mall'),t('Парк','Park'),t('Центр','Center')];
 $('mapLegend').replaceChildren(...labels.map((n,i)=>{const item=document.createElement('span');item.style.setProperty('--dot',colors[i]);item.textContent=n;return item;}));
 if(atlas.message)$('addressMessage').textContent=t(...atlas.message);
}
async function showStreet(){
 const token=++atlas.request;
 try{await initializeAtlas();if(token!==atlas.request)return;atlas.mode='street';mapUI();renderAtlas();}
 catch(e){if(token!==atlas.request)return;atlas.mode='scheme';mapUI();atlasMessage('Не удалось загрузить карту улиц. Схема работает; попробуй снова или открой автономный HTML.','Street map could not load. The diagram still works; retry or use the offline HTML.');}
}
function showScheme(){atlas.request++;atlas.mode='scheme';mapUI();}
function zoomToPin(){if(selected){center=Q(selected.a,selected.b);scale=Math.max(scale,.19);renderAtlas();}}
function choosePoint(a,b,focus){
 if(!focus)resetAddress();
 if(!pointOk(a,b)){atlasMessage('Точка находится за пределами районов Ташкента в нашей модели. Выбери другую.','This point is outside the modelled Tashkent districts. Choose another location.');return false;}
 setPoint(a,b);zoom=2;draw();if(focus){showStreet();center=Q(a,b);scale=Math.max(scale,.5);renderAtlas();}return true;
}
function syncAtlas(a,b,z,near){
 $('externalMap').hidden=!z;
 if(z)$('externalMap').href='https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(a+','+b);
 const changed=!atlas.last||atlas.last[0]!==b||atlas.last[1]!==a;
 if(z){selected={a,b,z};selectedNear=near;if(changed){const [x,y]=screen(...Q(a,b));if(!atlas.last||x<20||x>w-20||y<20||y>h-20)center=Q(a,b);}atlas.last=[b,a];}
 else {selected=null;selectedNear=[];atlas.last=null;}
 mapUI();if(atlas.ready)renderAtlas();
}
$('streetMode').onclick=showStreet;$('schemeMode').onclick=showScheme;$('centerMap').onclick=zoomToPin;
$('atlasPlus').onclick=()=>zoomAtlas(1.65);$('atlasMinus').onclick=()=>zoomAtlas(1/1.65);
new ResizeObserver(()=>renderAtlas()).observe($('streetMap'));
canvas.addEventListener('wheel',e=>{e.preventDefault();const r=canvas.getBoundingClientRect();zoomAtlas(Math.exp(-clamp(e.deltaY,-100,100)*.004),e.clientX-r.left,e.clientY-r.top);},{passive:false});
canvas.onpointerdown=e=>{if(e.button!==0)return;canvas.setPointerCapture(e.pointerId);pointer={x:e.clientX,y:e.clientY,origin:[...center],moved:false};};
canvas.onpointermove=e=>{if(!pointer)return;const dx=e.clientX-pointer.x,dy=e.clientY-pointer.y;if(Math.hypot(dx,dy)>5)pointer.moved=true;if(pointer.moved){center=[clamp(pointer.origin[0]-dx/(scale*.75),7000,55000),clamp(pointer.origin[1]+dy/scale,2000,39000)];renderAtlas();}};
canvas.onpointerup=e=>{if(!pointer)return;const moved=pointer.moved;pointer=null;if(!moved){const r=canvas.getBoundingClientRect();choosePoint(...unQ(...world(e.clientX-r.left,e.clientY-r.top)),false);}};
canvas.onpointercancel=()=>pointer=null;
canvas.onkeydown=e=>{const keys=['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','+','-','=','Enter'];if(!keys.includes(e.key))return;e.preventDefault();if(e.key==='+'||e.key==='=')zoomAtlas(1.5);else if(e.key==='-')zoomAtlas(1/1.5);else if(e.key==='Enter')choosePoint(...unQ(...center),false);else {center[0]+=((e.key==='ArrowRight')-(e.key==='ArrowLeft'))*65/(scale*.75);center[1]+=((e.key==='ArrowUp')-(e.key==='ArrowDown'))*65/scale;renderAtlas();}};
const norm=s=>s.toLowerCase().normalize('NFKD').replace(/[ʻʼ’'`\u0300-\u036f]/g,'').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
function createIndex(){
 if(searchIndex)return;
 searchIndex=[];const roads=new Map();
 function add(ns,x,y,type,number=''){
   const variants=[...new Set(ns.filter(Boolean))];if(!variants.length)return;
   const [a,b]=unQ(x,y);
   searchIndex.push({variants,text:norm(variants.join(' ')),a,b,type,number});
 }
 for(const [tier,...v] of atlasData.roads){
   const ns=v.slice(0,3),c=v[3];if(!ns.some(Boolean))continue;
   const key=norm(ns.find(Boolean));const mid=Math.floor(c.length/4)*2;
   if(!roads.has(key)||roads.get(key)[0]<c.length)roads.set(key,[c.length,ns,c[mid],c[mid+1]]);
 }
 for(const [len,ns,x,y] of roads.values())add(ns,x,y,'street');
 for(const [type,x,y,...ns] of atlasData.places)add(ns,x,y,'place');
 for(const [x,y,street,num] of atlasData.addresses){const found=roads.get(norm(street));add([street,...(found?found[1]:[])],x,y,'address',num);}
 for(const [name,[a,b]] of districtLabels)add([name,translations[name]],...Q(a,b),'district');
}
function localFind(q){
 createIndex();const query=norm(q),tokens=query.split(' '),nums=tokens.filter(x=>/^\d+[a-zа-я]?$/i.test(x)),words=tokens.filter(x=>!nums.includes(x)&&!['ташкент','tashkent','toshkent','ул','улица','street','kochasi','дом','house'].includes(x));
 if(!words.length)return [];
 const matches=[];for(const s of searchIndex){
  if(!words.every(v=>s.text.includes(v)))continue;
  if(nums.length&&(!s.number||!nums.includes(norm(s.number))))continue;
  if(!pointOk(s.a,s.b))continue;
  const score=(s.variants.some(v=>norm(v)===words.join(' '))?20:0)+(s.type==='street'?7:s.type==='place'?5:0)+(nums.length&&s.number?100:0);
  matches.push([score,s]);
 }
 matches.sort((a,b)=>b[0]-a[0]);
 const seen=new Set();return matches.filter(([_,s])=>{const k=s.variants[0]+s.number;if(seen.has(k))return false;seen.add(k);return true;}).slice(0,10).map(([_,s])=>({
  geometry:{type:'Point',coordinates:[s.b,s.a]},properties:{name:(lang?s.variants[0]:s.variants[1])||s.variants[0],street:s.type==='address'?s.variants[0]:'',housenumber:s.number,kind:s.type}
 }));
}
function displayAddresses(list,online=false){
 const box=$('addressResults');box.replaceChildren();$('onlineSearch').hidden=online;
 if(!list.length){atlasMessage(online?'Онлайн-поиск не нашёл адрес. Попробуй другое написание или ориентир.':'В локальном справочнике нет совпадений. Попробуй другое написание или онлайн-поиск.',online?'No online matches. Try another spelling or landmark.':'No local matches. Try another spelling or online search.');return;}
 const title=document.createElement('div');title.className='detail resultsTitle';title.textContent=online?t('Результаты Photon','Photon results'):t('Результаты OpenStreetMap','OpenStreetMap results');box.append(title);
 for(const f of list){
  const p=f.properties||{},[b,a]=f.geometry.coordinates,button=document.createElement('button');button.type='button';button.className='addressResult';
  const head=document.createElement('strong'),sub=document.createElement('span');
  head.textContent=p.housenumber?[p.street||p.name,p.housenumber].filter(Boolean).join(', '):p.name||p.street||local(zoneFor(a,b));
  const hint=p.kind==='street'?t('Улица · примерная точка','Street · approximate point'):p.kind==='address'||p.housenumber?t('Адрес дома','House address'):t('Ориентир','Landmark');
  sub.textContent=[hint,local(zoneFor(a,b)),a.toFixed(5)+', '+b.toFixed(5)].filter(Boolean).join(' · ');button.append(head,sub);
  button.onclick=()=>{closeResults();$('onlineSearch').hidden=true;$('address').value=head.textContent;choosePoint(a,b,true);atlasMessage('Метка установлена. Проверь расположение дома на карте: адресные данные могут быть неполными.','Pin placed. Verify the building on the map; address data may be incomplete.');};box.append(button);
 }
 box.hidden=false;atlasMessage(null);
}
$('address').addEventListener('input',()=>{atlas.seq++;closeResults();atlasMessage(null);$('onlineSearch').hidden=true;$('addressGo').disabled=false;});
$('address').addEventListener('keydown',e=>{if(e.key==='Escape')closeResults();});
$('addressForm').onsubmit=async e=>{
 e.preventDefault();closeResults();const q=$('address').value.trim();atlas.seq++;$('onlineSearch').hidden=true;
 const pair=q.match(/^([+-]?\d+(?:\.\d+)?)\s*[,;\s]\s*([+-]?\d+(?:\.\d+)?)$/);
 if(pair){if(choosePoint(Number(pair[1]),Number(pair[2]),true))atlasMessage('Метка установлена по координатам.','Pin placed from coordinates.');return;}
 if(q.length<3){atlasMessage('Введи не менее трёх символов.','Enter at least three characters.');return;}
 const token=atlas.seq;
 try{await initializeAtlas();if(token===atlas.seq)displayAddresses(localFind(q));}
 catch(e){if(token===atlas.seq){atlasMessage('Локальная карта недоступна. Можно повторить или искать онлайн.','Local map unavailable. Retry or search online.');$('onlineSearch').hidden=false;}}
};
$('onlineSearch').onclick=async()=>{
 const q=$('address').value.trim(),token=++atlas.seq;
 closeResults();atlasMessage('Ищем адрес…','Searching…');$('onlineSearch').disabled=true;
 try{
  const params=new URLSearchParams({q:q+' Tashkent',bbox:'69.02,41.09,69.61,41.52',limit:'8',lat:'41.30',lon:'69.27'});
  const result=await fetch('https://photon.komoot.io/api/?'+params,{signal:AbortSignal.timeout(12000),referrerPolicy:'no-referrer'});
  if(!result.ok)throw Error('Search unavailable');
  const data=await result.json();if(token!==atlas.seq)return;
  displayAddresses((data.features||[]).filter(f=>f.geometry?.type==='Point'&&pointOk(f.geometry.coordinates[1],f.geometry.coordinates[0])),true);
 }catch(e){if(token===atlas.seq)atlasMessage('Онлайн-поиск недоступен. Используй локальную карту или координаты.','Online search unavailable. Use the local map or coordinates.');}
 finally{$('onlineSearch').disabled=false;}
};
