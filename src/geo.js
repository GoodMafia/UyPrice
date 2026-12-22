// Independent state for the geographic experiment. All calculations stay local.
let mainX=x,geoX={...initial},zoom=1,frame,example=true;
const types=['metro','mall','park','center'];
const colors=['#1957dd','#a350ae','#07856d','#c76b0f'];
const map=$('cityMap');
const rad=n=>Math.PI*n/180;
function distance(a,b,c,d){
  const h=Math.sin(rad(c-a)/2)**2+Math.cos(rad(a))*Math.cos(rad(c))*Math.sin(rad(d-b)/2)**2;
  return 12742*Math.asin(Math.sqrt(Math.min(1,h)));
}
function contains(a,b,ring){
  let hit=false;
  for(let i=1;i<ring.length;i++){
    const [u,v]=ring[i-1],[r,s]=ring[i];
    if((v>a)!==(s>a)&&b<(r-u)*(a-v)/(s-v)+u)hit=!hit;
  }
  return hit;
}
const zoneFor=(a,b)=>Object.keys(geo.zones).find(z=>geo.zones[z].some(r=>contains(a,b,r)));
function locate(a,b){
  return types.map(kind=>{
    let best;
    for(const [tag,name,lat,lon] of geo.points){
      if(kind==='center'?name!=='Сквер Амира Тимура':kind!==tag)continue;
      const km=distance(a,b,lat,lon);
      if(!best||km<best.km)best={name,lat,lon,km};
    }
    return best;
  });
}
function ridge(coef,flat,near){
  const f={bias:1,log_area:Math.log(flat.area),rooms:flat.rooms,first:+(flat.floor===1),
    last:+(flat.floor===flat.height&&flat.height>1),level:flat.floor/flat.height,log_height:Math.log(flat.height),['district:'+flat.district]:1};
  types.forEach((k,i)=>f[k]=Math.log1p(near[i].km));
  return Math.exp(Object.entries(coef).reduce((acc,[name,b])=>acc+b*(f[name]||0),0));
}
function setPoint(a,b,isExample=false){
  example=isExample;
  $('latitude').value=a==null?'':a.toFixed(5);
  $('longitude').value=b==null?'':b.toFixed(5);
}
function geoExample(){setPoint(...(geo.examples[x.district]||[null,null]),true);zoom=1;}
geoExample();
function renderMap(a,b,z,near){
  const scale=zoom===1?8.15:zoom===2?17:zoom===3?34:66;
  const cx=zoom===1||!z?69.295:b,cy=zoom===1||!z?41.294:a;
  frame={cx,cy,scale};
  const xy=(lat,lon)=>[270+(lon-cx)*83.5*scale,132.5-(lat-cy)*111.2*scale];
  let s='';
  for(const [name,polys] of Object.entries(geo.zones)){
    const path=polys.map(ring=>'M'+ring.map(([lon,lat])=>xy(lat,lon).map(v=>v.toFixed(1)).join(',')).join('L')+'Z').join(' ');
    s+='<path d="'+path+'" stroke="white" stroke-width="1.7" fill="'+(name===z?'#b2d1ff':geo.counts[name]?'#d5e3f3':'#e0e5ec')+'"/>';
  }
  if(z){
    const [u,v]=xy(a,b);
    near.forEach(({lat,lon},i)=>{
      const [r,h]=xy(lat,lon);
      if(i<3)s+='<path d="M'+u+' '+v+'L'+r+' '+h+'" fill="none" stroke="'+colors[i]+'" stroke-width="1.7" stroke-dasharray="3,2"/>';
    });
  }
  for(const [type,name,lat,lon] of geo.points){
    const i=types.indexOf(type), [u,v]=xy(lat,lon);
    const chosen=z&&near[i].name===name&&near[i].lat===lat;
    if(u<0||u>540||v<0||v>265)continue;
    s+='<circle cx="'+u+'" cy="'+v+'" r="'+(chosen?4.5:zoom+1.1)+'" fill="'+colors[i]+'" stroke="#fff" stroke-width=".8" opacity="'+(chosen?1:.74)+'"/>';
  }
  if(z){
    const [u,v]=xy(a,b);
    s+='<g transform="translate('+u+' '+v+')"><path d="M0,0 C-2,-4 -10,-11 -10,-16 A10,10 0 1 1 10,-16 C10,-11 2,-4 0,0Z" fill="#132b54" stroke="#fff" stroke-width="1.6"/><circle cy="-16" r="3.7" fill="white"/></g>';
  }
  const n=zoom===1?5:zoom===2?3:1;
  s+='<path d="M14 245v4h'+(scale*n)+'v-4" stroke="#4d6587" stroke-width="1.5" fill="none"/><text x="14" y="240" font-size="11" fill="#29476b">'+n+t(' км',' km')+'</text>';
  map.innerHTML=s;
  labelScheme(xy,z,near);
  map.setAttribute('aria-label',t('Схема Ташкента. Нажми или перемещай точку стрелками.','Tashkent. Click or use arrow keys to move the pin.'));
  $('plusMap').disabled=zoom===4||!z;$('minusMap').disabled=zoom===1;
  $('plusMap').setAttribute('aria-label',t('Приблизить','Zoom in'));$('minusMap').setAttribute('aria-label',t('Отдалить','Zoom out'));
}
const coord=id=>{const str=$(id).value.trim().replace(',','.');return str?Number(str):NaN;};
map.onclick=e=>{
  resetAddress();
  const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(map.getScreenCTM().inverse());
  const {cx,cy,scale}=frame;
  setPoint(cy-(p.y-132.5)/(111.2*scale),cx+(p.x-270)/(83.5*scale));draw();
};
map.onkeydown=e=>{
  if(!['ArrowUp','ArrowLeft','ArrowRight','ArrowDown'].includes(e.key))return;
  e.preventDefault();
  resetAddress();
  const lat=coord('latitude'),lon=coord('longitude');
  setPoint((Number.isFinite(lat)?lat:frame.cy)+.001*((e.key==='ArrowUp')-(e.key==='ArrowDown')),
    (Number.isFinite(lon)?lon:frame.cx)+.001*((e.key==='ArrowRight')-(e.key==='ArrowLeft')));draw();
};
$('plusMap').onclick=()=>{zoom=Math.min(4,zoom+1);draw();};
$('minusMap').onclick=()=>{zoom=Math.max(1,zoom-1);draw();};
$('sample').onclick=()=>{geoExample();draw();};
for(const id of ['latitude','longitude'])$(id).oninput=()=>{example=false;draw();};
function drawGeo(){
  $('calculation').hidden=$('examples').hidden=true;
  const a=coord('latitude'),b=coord('longitude');
  const z=zoneFor(a,b), near=z?locate(a,b):[];
  if(!z)zoom=1;
  if(z){x.district=z;$('district').value=z;}
  $('geoTitle').textContent=z?local(z):tr('city');
  $('geoBadge').textContent='OLX · '+geo.location.score.n;
  const [lo,hi]=bounds();
  const err=!z?(example?t('В этом районе нет проверенных точек. Выбери другой район.','No examples here. Select another district.'):t('Нужна точка внутри границ Ташкента. Проверь широту и долготу.','Choose a point within Tashkent. Check latitude and longitude.')):
    !geo.counts[z]?t('В районе нет обучающих примеров.','No training cases in this district.'):
    x.area<lo||x.area>hi?t('Площадь для этой группы от ','Area for this room count is ')+lo+'–'+hi+' '+tr('sqm'):
    !Number.isInteger(x.height)||x.height<1||x.height>geo.maxHeight?tr('height')+' · 1–'+geo.maxHeight:
    !Number.isInteger(x.floor)||x.floor<1||x.floor>floorLimit()?tr('floor')+' · 1–'+floorLimit():'';
  for(const id of ['area','floor','height'])$(id).removeAttribute('aria-invalid');
  $('notice').hidden=!err;$('notice').textContent=err;
  const ev=$('evidence');
  ev.hidden=!z;ev.classList.toggle('warn',!!z&&geo.counts[z]<10);
  ev.textContent=z?t('В геовыборке по району ','District sample size · ')+geo.counts[z]+(geo.counts[z]<10?t('. Мало данных.','. Limited data.'):''):'';
  $('printButton').disabled=!!err;
  $('printParams').textContent=err?'':[local(z),areaStr(x.area),roomCount(),tr('floor')+' '+x.floor+'/'+x.height,a.toFixed(5),b.toFixed(5)].join(' • ');
  const outside=z&&types.some((k,i)=>near[i].km<geo.ranges[k][0]||near[i].km>geo.ranges[k][1]);
  if(outside){ev.classList.add('warn');ev.textContent+=t(' Одно из расстояний выходит за пределы обучающих данных.',' At least one distance is outside the training range.');}
  const price=err?null:ridge(geo.location.coef,x,near);
  $('geoPrice').textContent=money(price,false,true);
  $('geoRangeValue').textContent=price?rangeText(price,payload.geoRange):'—';
  updateDecision(price,price?nearbyComparables(a,b):[]);
  $('bench').textContent=err?err:t('Без расстояний ','Without distances ')+money(ridge(geo.control.coef,x,near),false,true)+(example?t(' · пример точки',' · sample point'):'');
  renderMap(a,b,z,near);
  syncAtlas(a,b,z,near);
  const labels=[t('Метро','Metro'),t('ТЦ / ТРЦ','Mall'),t('Парк','Park'),t('Центр','Center')];
  $('nearest').replaceChildren();
  near.forEach((p,i)=>{
    const row=document.createElement('div');
    const lbl=document.createElement('span'),name=document.createElement('span'),km=document.createElement('b');
    lbl.style.setProperty('--dot',colors[i]);lbl.textContent=labels[i];name.textContent=p.name;
    km.textContent=digits(p.km,2)+t(' км',' km');
    row.append(lbl,name,km);$('nearest').append(row);
  });
  const body=$('geoStudy');body.replaceChildren();
  const add=(tag,v)=>{const e=document.createElement(tag);e.textContent=v;body.append(e);};
  add('h2',t('Что изменили расстояния','What distances changed'));
  const n=geo.location.score.n;
  const counted=m=>Math.round(m.score.under20*n/100);
  add('p',t('Сравнили две регрессии Ridge на одной выборке OLX из '+n+' объявлений. Объявления из одного квадрата со стороной около 1 км проверялись вместе. Цены на этой вкладке не зависят от источника в калькуляторе.',
    'Two Ridge regressions used the same '+n+' OLX listings. Listings in each roughly 1 km grid cell were held out together. The calculator source does not affect this tab.'));
  body.append(table([t('Модель','Model'),'MdAPE','MAE, $','≤ 20%'],[geo.control.score,geo.location.score].map((v,i)=>[i?t('Район и расстояния','District + distances'):t('Только район','District only'),digits(v.mdape,2)+'%',digits(v.mae),digits(v.under20,2)+'%'])));
  add('p',t('В пределах 20% без расстояний оказались '+counted(geo.control)+' из '+n+' прогнозов, с расстояниями — '+counted(geo.location)+'. Координаты приблизительные. Разница цен двух моделей не показывает стоимость близости к метро.',
    'Within 20% of the listing price, '+counted(geo.control)+' predictions without distances and '+counted(geo.location)+' with distances out of '+n+'. Coordinates are approximate. The price gap is not a causal metro premium.'));
  add('p',t('Расстояния по прямой до ближайших объектов из справочника. В нём 50 станций, 30 торговых центров и 50 парков и скверов. За центр взята станция «Сквер Амира Тимура». Контуры районов упрощены. Длина маршрута до входа может отличаться.',
    'Distances are straight lines to the closest catalogued points among 50 stations, 30 shopping centers and 50 parks or gardens. Amir Temur Square station is the central reference. Boundaries are simplified. Walking routes to entrances may differ.'));
}
