(()=>{
'use strict';
const $=id=>document.getElementById(id);
const payload=JSON.parse($('payload').textContent);
const {districts,study,sets,geo}=payload;
const sourceOrder=['MIXED','OLX','Uytoping','Qayoda'];
const trainingSources=['OLX','Qayoda','MIXED'];
const coverageSources=['OLX','Uytoping','Qayoda','MIXED'];
const roomFilters=[0,1,2,3,4,5];
const coverage=Object.fromEntries(coverageSources.map(source=>{
  const counts=districts.map(()=>roomFilters.map(()=>0));
  for(const [district,rooms] of sets[source].listings){
    counts[district][0]++;
    counts[district][rooms]++;
  }
  return [source,counts];
}));
const coverageCount=(source,district,rooms=0)=>coverage[source][districts.indexOf(district)]?.[rooms]??0;
let coverageRooms=0;
let src='MIXED',model,cat,engine,stats,rich;
function activate(){
  const data=sets[src];rich=!!data.extra&&$('extra').checked;
  ({model,cat}=rich?data.extra:data.base);
  engine=makeEngine({districts,model,cat,listings:data.listings});
  stats=model.stats;
}
activate();
let kind='cat';
const active=()=>kind==='cat'?cat:model;
const modelName=()=>kind==='cat'?'CatBoost':t('Линейная регрессия','Linear regression');
const modelHasDistrict=district=>src!=='Uytoping'||Object.hasOwn(active().district_metrics,district);
const modelVersion=()=>src==='Uytoping'?' v7':'';
const limits=()=>view===3?geo:model;
const floorLimit=()=>Math.min(limits().maxFloor,Number.isInteger(x.height)&&x.height>0?x.height:limits().maxFloor);


const dict={
  geoTab:['Карта','Map'],src:['Источник данных','Data source'],
  goMap:['На карте','On map'],applyDistrict:['В калькулятор','Use in calculator'],
  nearby:['Рядом с квартирой','Nearby places'], similar:['Похожие объявления','Similar listings'],errorLabel:['Медианная ошибка в районе','District median error'],
  byMatch:['По сходству','Best match'],byLow:['Сначала дешевле','Price, low to high'],byHigh:['Сначала дороже','Price, high to low'],byMeter:['По цене за м²','Price per m²'],
  result:['К результату','See result'],
  extra:['Дополнительные параметры','More property details'],
  noRich:['В этой выборке есть только основные параметры квартиры.','Only basic apartment attributes are recorded in this sample.'],
  point:['Точка на карте','Map point'],sample:['Пример для района','District example'],
  lat:['Широта','Latitude'],lon:['Долгота','Longitude'],
  geoLabel:['Оценка с учётом локации · Ridge','Location estimate · Ridge'],
  geoHint:['Выбери адрес или точку на карте. Район определится автоматически. При выборе района откроется пример. Расчёт цены выполняется локально. Подробная карта и обычный поиск работают без интернета. Только при нажатии «Искать онлайн» адрес передаётся Photon. Номер квартиры не нужен.','Search an address or pick a point on the map. The district updates automatically. Selecting a district loads an example. The price calculation stays local. The detailed map and standard search are offline. Only choosing “Search online” sends the address to Photon. No apartment number is needed.'],
  city:['Ташкент','Tashkent'],calc:['Оценка','Estimate'],districts:['Районы','Districts'],
  method:['Модели','Models'],pdf:['Сохранить PDF','Save PDF'],inputs:['Параметры квартиры','Apartment details'],
  reset:['Сбросить','Reset'],district:['Район','District'],rooms:['Количество комнат','Rooms, including living room'],
  area:['Общая площадь','Floor area'],sqm:['м²','m²'],floor:['Этаж','Floor'],height:['Этажей в доме','Storeys'],
  market:['Тип жилья','Market'],used:['Вторичное','Resale'],new:['Новостройка','New build'],
  house:['Тип дома','Construction'],repair:['Ремонт','Condition'],ask:['Оценка цены объявления','Estimated asking price'],
  spread:['Диапазон стоимости','Estimated price range'],compare:['Сравнить районы','Compare districts'],sameFlat:['Цена по районам','Price by district'],
  how:['Как это работает','How it works'],prev:['Назад','Previous'],next:['Далее','Next'],close:['Понятно','Got it'],
  rangeHelp:[
    'Метка показывает текущую оценку. Оранжевые столбики соответствуют центральным 80% отношений цены объявления к прогнозу на проверочных данных. Мы умножили оценку на 10-й и 90-й процентили этих отношений, чтобы получить границы диапазона.',
    'The marker shows your estimate. The orange bars represent the central 80% of held-out asking price to prediction ratios. We multiplied your estimate by the 10th and 90th percentiles of these ratios to find the range.'],
  disclosure:['Учебный проект. Все цены относятся к объявлениям. Суммы сделок неизвестны.','Educational project. Only asking prices are available. Sale prices are unknown.'],
  titles:[['Оценка квартиры','Apartment estimate'],['Сравнение районов','Compare districts'],['Как работают модели','How the models work'],['Оценка на карте','Map estimate']]
};
const translations={
  'Алмазарский':'Olmazor','Бектемирский':'Bektemir','Мирабадский':'Mirobod','Мирзо-Улугбекский':'Mirzo Ulugbek',
  'Сергелийский':'Sergeli','Учтепинский':'Uchtepa','Чиланзарский':'Chilonzor','Шайхантахурский':'Shaykhontohur',
  'Юнусабадский':'Yunusobod','Яккасарайский':'Yakkasaroy','Яшнабадский':'Yashnobod','Янгихаётский':'Yangihayot',
  'Кирпичный':'Brick','Монолитный':'Cast concrete','Панельный':'Precast panels','Блочный':'Block',
  'не указан':'Unspecified','Средний':'Standard','Евроремонт':'Modern finish','Авторский проект':'Designer',
  'Требует ремонта':'Needs repair','Предчистовая отделка':'Pre-finished','Черновая отделка':'Unfinished'
};
const houseOptions=['Кирпичный','Монолитный','Панельный','Блочный','не указан'];
const repairOptions=['Средний','Евроремонт','Авторский проект','Требует ремонта','Предчистовая отделка','Черновая отделка','не указан'];
const initial={district:'Чиланзарский',area:60,rooms:2,floor:4,height:9,isNew:false,house:'Кирпичный',repair:'Средний'};
let x={...initial}, lang=0, sum=false, view=0, page=0;
const t=(ru,en)=>lang?en:ru, tr=key=>dict[key][lang];
const shortRu={'не указан':'Не указан','Черновая отделка':'Черновая','Предчистовая отделка':'Предчистовая'};
const local=key=>lang?(translations[key]||key):(shortRu[key]||key);
const roomCount=()=>x.rooms+t(' комн.',x.rooms===1?' room':' rooms');
const digits=(n,d=0)=>n.toLocaleString(t('ru-RU','en-US'),{maximumFractionDigits:d,minimumFractionDigits:d});
const number=n=>digits(n,Number.isInteger(n)?0:1);
const adWord=n=>lang?(n===1?'listing':'listings'):({one:'объявление',few:'объявления',many:'объявлений'})[new Intl.PluralRules('ru').select(n)];
const areaStr=a=>number(a)+' '+tr('sqm');
const money=(amount,perM=false,raw=false)=>{
  if(amount==null)return '—';
  if(sum){
    const n=amount*model.rate/1e6;
    return digits(n,perM?1:0)+t(' млн сум','M UZS');
  }
  const scale=raw?1:(perM?10:1000);
  const v=digits(Math.round(amount/scale)*scale);
  return t(v+' $','$'+v);
};
const unit=()=>sum?'UZS':'USD';
function select(el,values,key){
  el.replaceChildren(...values.map(k=>new Option(local(k),k)));
  el.value=key;
}
function press(id,index) {
  [...$(id).children].forEach((b,i)=>b.setAttribute('aria-pressed',String(i===index)));
}
function staticText(){
  document.documentElement.lang=t('ru','en');
  document.title='UyPrice · '+t('Квартиры Ташкента','Apartments in Tashkent');
  document.querySelectorAll('[data-l]').forEach(el=>el.textContent=tr(el.dataset.l));
  $('sorting').setAttribute('aria-label',t('Сортировка объявлений','Sort listings'));
  $('closeHelp').setAttribute('aria-label',tr('close'));
  $('models').setAttribute('aria-label',t('Выбор модели','Select a model'));
  $('linearName').textContent=t('Регрессия','Linear regression');
  $('mathTitle').textContent=t('Как получилась эта цена?','How was this estimate calculated?');
  $('lang').lastElementChild.textContent=t('EN','RU');
  $('lang').setAttribute('aria-label',t('Switch to English','Перейти на русский'));
  $('printButton').setAttribute('aria-label',t('Краткий отчёт','Quick report'));updateProductLabels();
  $('explain').setAttribute('aria-label',t('Откуда взялся диапазон','About this range'));
  $('navigation').setAttribute('aria-label',t('Навигация','Navigation'));
  $('areaRange').setAttribute('aria-label',tr('area'));
  $('rank').setAttribute('aria-label',tr('districts'));
  document.querySelectorAll('[data-step]').forEach(b=>{
    b.setAttribute('aria-label',(b.dataset.step==='1'?t('Увеличить','Increase'):t('Уменьшить','Decrease'))+' · '+tr(b.dataset.input));
  });
  select($('district'),districts,x.district);
  select($('repair'),repairOptions,x.repair);
  select($('house'),houseOptions,x.house);
  $('rangeTips').textContent=t('Высота столбиков показывает число примеров. График отражает ошибки модели на всей выборке. У конкретной квартиры цена может выйти за пределы диапазона.','Bar height shows the number of cases. This chart uses model errors across the dataset. A specific property can fall outside the range.');
  $('rate').textContent=t('Курс выборки · 1 $ = ','Sample rate · $1 = ')+digits(model.rate,1)+' UZS';
}
function bounds(){
  return (view===3?geo:model).limits[x.rooms];
}
function sliders(){
  const [lo,hi]=bounds();
  const value=Math.max(lo,Math.min(x.area||lo,hi));
  const slider=$('areaRange');
  slider.min=lo;slider.max=hi;slider.value=value;
  slider.style.setProperty('--pos',(100*(value-lo)/(hi-lo))+'%');
  slider.setAttribute('aria-valuetext',areaStr(value));
  $('minimum').textContent=areaStr(lo);$('maximum').textContent=areaStr(hi);
  $('area').min=lo;$('area').max=hi;
  $('floor').max=floorLimit();$('height').max=limits().maxHeight;
  document.querySelectorAll('[data-step]').forEach(b=>{
    const name=b.dataset.input;
    const max=name==='floor'?floorLimit():limits().maxHeight;
    b.disabled=b.dataset.step==='1'?x[name]>=max:x[name]<=1;
    if(!Number.isInteger(x[name])||x[name]>max||x[name]<1)b.disabled=false;
  });
}
function sync(){
  for(const k of ['district','area','floor','height','house','repair'])$(k).value=x[k];
  press('market',Number(x.isNew));press('rooms',x.rooms-1);press('currency',Number(sum));
  sliders();
}
function histogram(){
  const model=active();
  const chart=$('hist');
  const peak=Math.max(...model.hist);
  const [lo,hi]=model.factors;
  chart.replaceChildren();
  for(let i=0;i<model.hist.length;i++){
    const bar=document.createElement('b'),mid=(model.edges[i]+model.edges[i+1])/2;
    bar.style.height=Math.max(2,100*model.hist[i]/peak)+'%';
    bar.classList.toggle('mid',mid>=lo&&mid<=hi);
    chart.append(bar);
  }
  const mark=document.createElement('span');mark.className='mark';
  mark.style.left=100*(1-model.edges[0])/(model.edges.at(-1)-model.edges[0])+'%';
  $('rulerMid').style.left=mark.style.left;
  chart.append(mark);
}
const mixedButton=document.createElement('button');
mixedButton.type='button';mixedButton.className='outline mixedSuggestion';mixedButton.hidden=true;
$('notice').after(mixedButton);
mixedButton.onclick=()=>{
  setSource('MIXED');
  $('sources').querySelector('[aria-pressed="true"]').focus({preventScroll:true});
};
function validation(hasModelDistrict){
  const key=hasModelDistrict?engine.check(x):'modelDistrict';
  const districtExamples=coverageCount(src,x.district);
  const [lo,hi]=bounds();
  const msg={
    district:t('В выборке '+src+' по району «'+local(x.district)+'» — 0 объявлений.','The '+src+' sample has 0 listings in '+local(x.district)+'.'),
    modelDistrict:t('Модель Uytoping v7 охватывает '+digits(Object.keys(active().district_metrics).length)+' районов. Для района «'+local(x.district)+'» оценка недоступна.',
      'The Uytoping v7 model covers '+digits(Object.keys(active().district_metrics).length)+' districts. An estimate is unavailable for '+local(x.district)+'.'),
    area:t('Площадь для выбранного числа комнат должна быть от '+lo+' до '+hi+' м².','Area must be between '+lo+' and '+hi+' m² for this room count.'),
    height:t('Укажи этажность от 1 до '+limits().maxHeight+'. Для более высоких домов модель не проверена.','Enter 1 to '+limits().maxHeight+' storeys. Taller buildings are outside the model’s scope.'),
    floor:t('Укажи целый этаж от 1 до '+floorLimit()+'. '+(x.floor>limits().maxFloor?'Самый высокий этаж квартиры в выборке — '+limits().maxFloor+'-й.':'Этаж квартиры не может быть выше дома.'),'Enter a whole floor from 1 to '+floorLimit()+'. The highest apartment floor in the sample is '+limits().maxFloor+'.')
  };
  $('notice').hidden=!key;
  $('notice').textContent=key?msg[key]||t('Проверь параметры квартиры.','Check apartment details.'):'';
  if(key==='modelDistrict'&&districtExamples===0)$('notice').textContent+=' '+msg.district;
  const mixedDistrict=(key==='district'||key==='modelDistrict')&&coverageCount('MIXED',x.district)>0;
  const mixedRooms=coverageCount(src,x.district,x.rooms)===0&&coverageCount('MIXED',x.district,x.rooms)>0;
  mixedButton.hidden=src==='MIXED'||(!mixedDistrict&&!mixedRooms);
  mixedButton.textContent=t('Показать оценку MIXED','Show MIXED estimate');
  for(const id of ['floor','height','area'])$(id).setAttribute('aria-invalid',String(id===key));
  return !key;
}
function evidence(price,matches,roomExamples){
  const s=price?engine.support(x,matches):null, el=$('evidence');
  el.hidden=!s;$('caution').hidden=!s||(!s.weak&&roomExamples>=10);
  $('caution').textContent=t('Мало данных','Limited data');
  if(!s){el.textContent='';return;}
  el.classList.toggle('warn',s.weak||roomExamples<10);
  const notices=[];
  notices[0]=t('Объявления в '+x.height+'-этажных домах по городу — '+s.height+', в районе — '+s.districtHeight+'.',
     'Listings in '+x.height+'-storey buildings across the city — '+s.height+', in this district — '+s.districtHeight+'.');
  if(!s.height)notices.push(t('Для этой этажности нет примеров. Оценка приблизительная.','No examples at this height. Use caution.'));
  else if(x.height>16||s.height<20)notices.push(t('Такие дома редко встречаются в выборке.','This building height is rare in the sample.'));
  else if(!s.districtHeight)notices.push(t('Примеры для этой этажности есть в других районах.','Examples for this building height are available in other districts.'));
  if(s.floor<10)notices.push(t('На '+x.floor+'-м этаже по всему городу найдено '+s.floor+' '+adWord(s.floor)+'.','Only '+s.floor+' citywide listings on floor '+x.floor+'.'));
  if(rich&&!s.rich)notices.push(t('В этом районе нет строк OLX с полями отделки и типа дома.','No OLX records with finish and construction fields in this district.'));
  if(view===1&&matches.length<5)notices.push(t('Похожих объявлений меньше пяти.','Fewer than five similar listings.'));
  el.textContent=notices.join(' ');
}
function mathBody(){
  const root=$('mathBody');root.replaceChildren();
  const say=msg=>{const p=document.createElement('p');p.textContent=msg;root.append(p);};
  const support=engine.support(x);
  say(t('Расчёт ведётся в долларах. В заголовке цена округлена до тысячи долларов или миллиона сумов. Переключение валюты не меняет модель.',
        'The models use USD. The headline rounds to the nearest thousand dollars or million som. Changing the currency does not refit a model.'));
  const names={bias:t('Константа','Intercept'),log_area:t('Логарифм площади','Log area'),
    rooms:tr('rooms'),first:t('Первый этаж','First floor'),last:t('Последний этаж','Last floor'),
    level:t('Этаж / этажность','Floor / storeys'),log_height:t('Логарифм этажности','Log storeys'),new:tr('new')};
  const display=key=>names[key]||local(key.split(':')[1]);
  const z=engine.linearLog(x), w=engine.treeLog(x);
  const textLine=t('Регрессия суммирует вклады всех признаков. В таблице нулевые вклады пропущены. Базовые категории — Чиланзарский район, средний ремонт, кирпичный дом и вторичное жильё.','The regression adds the following terms. Zero terms are omitted. Its references are Chilonzor, standard finish, brick and resale.');
  say(rich?textLine:t('Каждое значение умножается на свой коэффициент. Базовый район — Чиланзарский. Нулевые слагаемые пропущены.','Each value is multiplied by its coefficient. The reference is Chilonzor. Zero terms are omitted.'));
  root.append(table([t('Признак','Input'),t('Значение','Value'),t('Коэфф.','Weight'),t('Вклад','Term')],
    engine.components(x).filter(c=>c.term!==0).map(c=>[display(c.name),digits(c.value,4),digits(c.weight,4),digits(c.term,4)])));
  say(t('Регрессия. Сумма без промежуточного округления равна ','Regression. The unrounded terms sum to ')+digits(z,6)+'. exp('+digits(z,6)+') ≈ '+money(Math.exp(z),false,true)+'.');
  say(t('CatBoost выбирает по одному значению в каждом из '+cat.trees.length+' деревьев. К базовому значению прибавляется их общий вклад. ',
        'CatBoost uses one value from each of '+cat.trees.length+' trees. Their aggregate contribution is added to a base value. ')+
      'exp('+digits(cat.bias,6)+(w>=cat.bias?' + ':' − ')+digits(Math.abs(w-cat.bias),6)+') ≈ '+money(Math.exp(w),false,true)+'.');
  const [l,h]=active().factors;
  const rangeSample=src==='Uytoping'?t(' из проверки Uytoping v7.',' from the Uytoping v7 evaluation.'):t(' из проверки '+src+' v8.',' from the '+src+' v8 evaluation.');
  say(modelName()+t(' использует множители ',' uses range multipliers of ')+digits(l,3)+t(' и ',' and ')+digits(h,3)+t(' для границ диапазона. Множители получены на отложенных объявлениях',' based on held-out listings')+rangeSample);
  say(t('Среди похожих объявлений этажность совпадает у '+support.same+'. На выбранном этаже по городу найдено '+support.floor+' '+adWord(support.floor)+'. Эти числа описывают выборку для поиска аналогов.',
        support.same+' similar listings match the building height. There are '+support.floor+' citywide listings on this floor. These counts describe the sample used to find comparable listings.'));
}
function renderEstimate(price,matches,hasModelDistrict){
  const district=local(x.district);
  const roomExamples=coverageCount(src,x.district,x.rooms);
  $('ask').textContent=t('Оценка цены объявления','Estimated asking price');
  $('catPrice').textContent=money(price?engine.predict(x,'cat'):null);
  $('linearPrice').textContent=money(price?engine.predict(x,'linear'):null);
  press('models',Number(kind==='linear'));
  evidence(price,matches,roomExamples);
  const model=active();
  $('quote').textContent=money(price);
  $('quote').classList.toggle('compact',sum||price>=999500);
  $('priceSq').textContent=price?money(price/x.area,true)+' / '+tr('sqm'):hasModelDistrict?t('Проверь параметры','Check inputs'):t('Оценка недоступна','Estimate unavailable');
  $('placeLabel').textContent=district+t(' район','');
  const [lo,hi]=model.factors;
  $('rangeValue').textContent=price?money(price*lo)+' – '+money(price*hi):'—';
  $('hist').style.visibility=price?'visible':'hidden';
  $('explain').disabled=!price;
  const axis=v=>sum?digits(v*payload.study.rate/1e6,0):money(v);
  $('rulerLo').textContent=price?axis(price*model.edges[0]):'';
  $('rulerMid').textContent=price?axis(price):'';
  $('quickPrice').textContent=money(price);$('quickLabel').textContent=modelName();
  $('quickJump').disabled=!price; $('compareButton').disabled=!price; $('toListings').disabled=!price;
  $('models').setAttribute('data-size',sum?'wide':'normal');
  $('estimate').classList.toggle('noPrice',!price);
  $('rulerHi').textContent=price?axis(price*model.edges.at(-1)):'';
  const n=matches.length;
  const districtMetric=active().district_metrics[x.district];
  const error=price&&districtMetric?digits(districtMetric.mdape,2)+'%':'';
  $('districtError').textContent=error||'—';
  $('nMatches').textContent=price?digits(n):'—';
  const matchNotes=[];
  if(roomExamples<10){
    const count=digits(roomExamples)+' '+adWord(roomExamples);
    matchNotes.push(t('В выборке '+src+' для подбора аналогов по этому району и числу комнат — '+count+'. Сверить оценку по местным примерам сложнее.',
      'The '+src+' comparison sample has '+count+' for this district and room count. There is limited local evidence to check the estimate.'));
  }
  if(!n&&roomExamples>0)matchNotes.push(t('Среди '+digits(roomExamples)+' объявлений с таким числом комнат в районе нет совпадений по площади в пределах ±10 м².',
    'None of the '+digits(roomExamples)+' district listings with this room count match the area within ±10 m².'));
  else if(n>0&&n<5&&roomExamples>=10)matchNotes.push(t('Похожих квартир мало. Оценка менее надёжна.','Few close examples. Use this estimate with caution.'));
  $('matchText').hidden=!price||!matchNotes.length;
  $('matchText').textContent=matchNotes.join(' ');
  $('priceSq').title=price?money(price,false,true):'';
  $('hist').querySelectorAll('b').forEach((bar,i)=>{
    bar.title=price?(money(model.edges[i]*price,false,true)+' – '+money(model.edges[i+1]*price,false,true)+' · '+digits(model.hist[i])+' '+adWord(model.hist[i])):'';
  });
  updateQuick();
}
function renderRank(price,hasModelDistrict){
  $('rankUnit').textContent=(kind==='cat'?'CatBoost':t('Регрессия','Linear'))+' · '+unit();
  $('rankSub').textContent='';
  const chart=$('rank');chart.replaceChildren();
  if(!price){$('rankNote').textContent=hasModelDistrict?t('Проверь введённые параметры.','Check your inputs.'):'';return;}
  const sorted=engine.rank(x,kind).filter(item=>modelHasDistrict(item.district));
  $('rankSub').textContent=roomCount()+' · '+areaStr(x.area)+' · '+tr('floor')+' '+x.floor+'/'+x.height+t('. Звёздочкой отмечены районы с малым числом примеров.','. An asterisk marks limited data.');
  for(const item of sorted){
    const b=document.createElement('button');b.className='rankRow';b.type='button';
    b.setAttribute('aria-pressed',String(item.district===x.district));
    const fill=document.createElement('span');fill.className='track';fill.style.width=100*item.price/sorted[0].price+'%';
    const label=document.createElement('span');label.textContent=local(item.district)+(item.weak?' *':'');
    const tag=document.createElement('span');tag.textContent=money(item.price);
    b.append(fill,label,tag);
    b.addEventListener('click',()=>{
      x.district=item.district;page=0;$('district').value=x.district;draw();
      $('rank').querySelector('[aria-pressed="true"]').focus({preventScroll:true});
    });
    chart.append(b);
  }
  const selected=sorted.find(r=>r.district===x.district);
  const metric=active().district_metrics[x.district];
  $('rankNote').textContent=local(x.district)+' · '+selected.n+' '+adWord(selected.n)
    +(metric?t(' · медианная ошибка ',' · median absolute error ')+digits(metric.mdape,2)+'%':'');
}
function table(headers,rows,highlight=-1){
  const outer=$('tableBase').content.firstElementChild.cloneNode(true);const tbl=outer.querySelector('table');
  const head=tbl.createTHead().insertRow();
  for(const h of headers){const th=document.createElement('th');th.scope='col';th.textContent=h;head.append(th);}
  const body=tbl.createTBody();
  rows.forEach((row,i)=>{
    const tr=body.insertRow();if(i===highlight)tr.className='best';
    row.forEach((s,j)=>{const cell=tr.insertCell();cell.textContent=s;cell.dataset.label=headers[j];});
  });
  return outer;
}
const pageSize=5;
function comparables(matches,districtOnly){
  const key=$('sorting').value;
  if(key!=='match') matches=[...matches].sort((a,b)=>key==='low'?a[5]-b[5]:key==='high'?b[5]-a[5]:a[5]/a[2]-b[5]/b[2]);
  const count=matches.length;
  $('sorting').disabled=count<2;
  const pages=Math.ceil(count/pageSize);
  page=Math.max(0,Math.min(page,pages-1));
  $('exampleTitle').textContent=districtOnly?t('Объявления в районе','Listings in this district'):tr('similar');
  $('examples').classList.toggle('districtListings',districtOnly);
  $('exampleCount').textContent=digits(count);
  $('exampleIntro').textContent=local(x.district)+' · '+(districtOnly
    ?t('Все объявления Uytoping v8 в этом районе. Площадь и число комнат могут отличаться от выбранных.',
       'All Uytoping v8 listings in this district. Area and room count may differ from your selections.')
    :roomCount()+' · '+number(x.area-10)+'–'+areaStr(x.area+10)+t('. Этажность и отделка могут отличаться.','. Building heights and finishes may differ.'));
  $('table').replaceChildren();
  if(!count){
    const p=document.createElement('p');p.className='empty';
    p.textContent=t('Нет объявлений в этом районе с выбранным числом комнат и площадью в пределах ±10 м².',
      'No listings in this district match both the selected room count and the area within ±10 m².');
    $('table').append(p);
  }else{
    const headers=[t('Источник','Source'),t('Комнат','Rooms'),t('Площадь','Area'),t('Этаж','Floor'),t('За м²','Per m²'),t('Цена','Price')];
    const rows=matches.slice(page*pageSize,(page+1)*pageSize).map(r=>[engine.sources[r[6]],r[1],areaStr(r[2]),r[3]+' / '+r[4],money(r[5]/r[2],true,true),money(r[5],false,true)]);
    const listings=table(headers,rows);
    if(districtOnly)for(const [i,row] of Array.from(listings.querySelector('tbody').rows).entries()){
      const n=rows[i][1];
      row.cells[2].dataset.rooms=n+t(' комн.',n===1?' room':' rooms');
    }
    $('table').append(listings);
  }
  $('paging').hidden=pages<=1;
  $('prev').disabled=page<=0;$('next').disabled=page+1>=pages;
  $('page').textContent=(page+1)+' / '+pages;
}
function draw(){
  sliders();
  const lab=view===3;
  $('srcbar').hidden=lab;
  $('geoPanel').hidden=$('geoStudy').hidden=$('geoResearch').hidden=$('locationForm').hidden=!lab;
  $('models').hidden=$('methodLine').hidden=lab;
  $('goMap').hidden=lab;
  $('quick').hidden=true;
  $('sourceHost').hidden=lab;
  $('methodSources').hidden=view!==2;
  if(lab) $('geoEvidence').append($('evidence'));else $('work').append($('evidence'));
  const target=view===2?'methodSources':'sourceHost';
  if($('srcbar').parentElement!==$(target))$(target).append($('srcbar'));
  const modelTarget=view===1?'rankModels':view===2?'methodSources':'modelHost';
  if($('models').parentElement!==$(modelTarget))$(modelTarget).append($('models'));
  $('richBox').hidden=lab||!sets[src].extra;
  $('richFields').hidden=lab||!rich;
  $('noRich').hidden=lab||!!sets[src].extra;
  press('sources',sourceOrder.indexOf(src));
  $('srcInfo').textContent=digits(stats.used)+' '+adWord(stats.used);
  updateFreshness();
  $('printButton').hidden=view===2;
  if(lab){drawGeo();$('applyDistrict').disabled=!pointOk(coord('latitude'),coord('longitude'));return;}
  const hasModelDistrict=modelHasDistrict(x.district);
  const ok=validation(hasModelDistrict);
  const price=ok?engine.predict(x,kind):null;
  const matches=ok?engine.similar(x):[];
  renderEstimate(price,matches,hasModelDistrict);
  if(view===1)renderRank(price,hasModelDistrict);
  const districtOnly=!hasModelDistrict&&coverageCount(src,x.district)>0;
  $('examples').hidden=view===2||(!ok&&!districtOnly);
  updateDecision(ok?price:null,matches);
  if(districtOnly){
    const districtIndex=districts.indexOf(x.district);
    const listings=sets[src].listings.filter(row=>row[0]===districtIndex);
    listings.sort((a,b)=>Math.abs(a[2]-x.area)-Math.abs(b[2]-x.area));
    comparables(listings,true);
  }else if(ok)comparables(matches,false);
  $('calculation').hidden=!ok||view!==0;
  if(ok&&$('calculation').open)mathBody();
  $('basis').textContent=src.toUpperCase()+' · '+modelName()+modelVersion()+' · '+digits(stats.used)+' '+adWord(stats.used)+t(' для подбора аналогов',' for matching');
  $('printButton').disabled=!ok && view!==2;
  $('printParams').textContent=view===2?'':[src.toUpperCase(),modelName()+modelVersion(),local(x.district),areaStr(x.area),roomCount(),tr('floor')+' '+x.floor+'/'+x.height,...(rich?[tr(x.isNew?'new':'used'),local(x.house),local(x.repair)]:[])].join(' • ');
}
function coverageTable(){
  const panel=document.createElement('section');panel.className='panel coverage';
  const header=document.createElement('div');header.className='coverageHeader';
  const title=document.createElement('h2');title.textContent=t('Покрытие по районам','Coverage by district');
  const filters=document.createElement('div');filters.className='seg coverageFilters';
  filters.setAttribute('role','group');filters.setAttribute('aria-label',tr('rooms'));
  const outer=$('tableBase').content.firstElementChild.cloneNode(true);
  outer.tabIndex=0;outer.setAttribute('role','region');outer.setAttribute('aria-label',title.textContent);
  const tbl=outer.querySelector('table');
  const legend=document.createElement('div');legend.className='coverageLegend';
  for(const [mark,style,label] of [
    ['0','coverageZero',t('нет объявлений','no listings')],
    ['1–9','coverageFew',t('мало объявлений','few listings')]
  ]){
    const item=document.createElement('span'), badge=document.createElement('strong');
    badge.className=style;badge.textContent=mark;item.append(badge,' '+label);legend.append(item);
  }
  const hint=document.createElement('p');hint.className='coverageHint';
  hint.textContent=t('Объявления для подбора аналогов. MIXED объединяет все три площадки с удалением возможных повторов.',
    'Listings available for matching. MIXED combines all three sites and removes potential duplicates.');
  header.append(title,filters);panel.append(header,hint,legend,outer);
  const caption=tbl.createCaption();caption.className='sr-only';caption.textContent=title.textContent;
  const head=tbl.createTHead().insertRow();
  for(const source of ['',...coverageSources]){
    const th=document.createElement('th');th.scope='col';th.textContent=source||tr('district');
    if(source===src){th.className='coverageActive';th.setAttribute('aria-current','true');}
    head.append(th);
  }
  const body=tbl.createTBody(),foot=tbl.createTFoot();
  function addRow(row,label,counts,selected=false){
    const name=document.createElement('th');name.scope='row';name.textContent=label;row.append(name);
    if(selected){
      row.className='coverageSelected';
      const note=document.createElement('span');note.className='sr-only';
      note.textContent=t(' · выбранный район',' · selected district');name.append(note);
    }
    counts.forEach((n,i)=>{
      const cell=row.insertCell(),value=document.createElement('span');
      if(coverageSources[i]===src)cell.className='coverageActive';
      if(n===0)value.className='coverageZero';
      else if(n<10)value.className='coverageFew';
      value.textContent=digits(n);cell.append(value);
    });
  }
  function fill(){
    const totals=coverageSources.map(()=>0);
    body.replaceChildren();foot.replaceChildren();
    for(const district of districts){
      const counts=coverageSources.map((source,i)=>{
        const n=coverageCount(source,district,coverageRooms);totals[i]+=n;return n;
      });
      addRow(body.insertRow(),local(district),counts,district===x.district);
    }
    addRow(foot.insertRow(),t('Всего по городу','City total'),totals);
  }
  for(const rooms of roomFilters){
    const button=document.createElement('button');button.type='button';
    button.textContent=rooms||t('Все','All');
    button.setAttribute('aria-label',rooms?rooms+t(' комн.',rooms===1?' room':' rooms'):t('Все объявления','All listings'));
    button.onclick=()=>{coverageRooms=rooms;pressCoverage();fill();};
    filters.append(button);
  }
  function pressCoverage(){
    [...filters.children].forEach((button,i)=>button.setAttribute('aria-pressed',String(i===coverageRooms)));
  }
  pressCoverage();fill();return panel;
}
function method(){
  const m=$('methodView');m.replaceChildren();
  const overview=document.createElement('div');overview.className='metricRow';m.append(overview);
  for(const [label,val] of [[t('Объявлений для аналогов','Listings for matching'),digits(stats.used)],[t('Районов с аналогами','Districts with listings'),stats.zones],['MdAPE · '+modelName()+modelVersion(),digits(active().score.mdape,2)+'%']]){
    const tile=document.createElement('div'),num=document.createElement('span');num.className='metric';num.textContent=val;
    tile.append(num,label);overview.append(tile);
  }
  m.append(coverageTable());
  function block(title,...paragraphs){
    const s=document.createElement('div');s.className='panel';
    const h=document.createElement('h2');h.textContent=title;s.append(h);
    for(const paragraph of paragraphs){const p=document.createElement('p');p.textContent=paragraph;s.append(p);}
    m.append(s);return s;
  }
  const pct=z=>z?digits(z.mdape,2)+'%':'—';
  const modelSample=src==='Uytoping'?[
    t('Модели и метрики калькулятора Uytoping относятся к v7 ('+digits(active().score.n)+' объявлений, '+Object.keys(active().district_metrics).length+' районов). Объявления Uytoping v8 используются для подбора аналогов и проверки моделей из таблицы ниже.',
      'Uytoping calculator models and metrics are from v7 ('+digits(active().score.n)+' listings across '+Object.keys(active().district_metrics).length+' districts). Uytoping v8 listings are used for matching and for evaluating the models in the table below.')
  ]:[];
  const intro=block(src+modelVersion()+' · '+(rich?t('С дополнительными признаками','With extra features'):t('Базовые признаки','Common features')),
     ...modelSample,
     t('Цена в объявлении может отличаться от суммы сделки. Для всех площадок учтены площадь, число комнат, этаж, этажность и район. Только у OLX есть поля рынка, типа дома и ремонта. Их можно включить в OLX и MIXED.',
       'Asking prices may differ from sale prices. All sources use area, rooms, floor, storeys and district. Market, construction and finish fields are available on OLX only. They can be enabled for OLX and MIXED.'),
     t('MdAPE — медиана абсолютных ошибок в процентах от цены каждого объявления. MAE — средняя абсолютная ошибка в долларах. Последний столбец показывает долю прогнозов с ошибкой до 20% включительно.',
       'MdAPE is the median absolute percentage error. MAE is the mean absolute dollar error. The last column shows the share within 20% of the listing price.'));
  intro.append(table([t('Модель','Model'),'MdAPE','MAE, $','≤ 20%'],[cat.score,model.score].map((m,i)=>[i?$('linearName').textContent:'CatBoost',pct(m),digits(m.mae),digits(m.under20,1)+'%']),kind==='cat'?0:1));
  const comp=block(t('Влияние источника обучения','Effect of the training source'),
      t('Столбцы показывают источники обучения. Проверка для каждого столбца проведена на одних и тех же отложенных объявлениях '+src+' v8. Во всех моделях использованы базовые признаки. Меньший MdAPE означает меньшую ошибку.',
        'Columns show training sources. Each column uses the same held-out '+src+' v8 listings for evaluation. All models use common features. Lower MdAPE means lower error.'));
  const algs=['cat','linear','rf','xgb'];
  comp.append(table([t('Алгоритм','Algorithm'),...trainingSources],algs.map((alg,i)=>[['CatBoost',$('linearName').textContent,'Random Forest','XGBoost'][i],...trainingSources.map(z=>pct(study.results.find(r=>r.train===z&&r.algorithm===alg&&r.test===src)))])));
  block(t('Что именно проверялось','How we tested'),
    t('Для проверки v8 объявления разделили на пять частей. Объявления с одинаковыми районом, площадью, числом комнат, этажом и этажностью попали в одну часть. Каждую часть по очереди откладывали для проверки, а модель обучали на остальных.',
      'The v8 evaluation used five folds. Listings with the same district, area, room count, floor and storey count stayed in the same fold. Each fold was held out for evaluation while models were trained on the remaining folds.'),
    t('Для обучения MIXED использовали OLX и Qayoda. Проверочная выборка и выборка для подбора аналогов MIXED включают все три площадки. После проверки модели калькулятора v8 обучили на всех объявлениях соответствующих источников обучения.',
      'MIXED was trained on OLX and Qayoda. Its evaluation and matching samples include all three sites. After evaluation, the v8 calculator models were refitted on all listings from their respective training sources.'),
    t('Вкладка «Карта» использует отдельную выборку OLX с примерными координатами и разбиение по территории.',
      'The Map tab uses a separate OLX sample with approximate coordinates and geographic folds.'));
  const byArea=block(t('Ошибка по районам','Errors by district')+' · '+modelName()+modelVersion(),t('При небольшом числе объявлений медиана может сильно меняться.','Medians based on few listings may vary widely.'));
  const ordered=Object.entries(active().district_metrics).sort((a,b)=>a[1].mdape-b[1].mdape);
  byArea.append(table([tr('district'),t('Объявлений','Listings'),'MdAPE'], ordered.map(([d,z])=>[local(d),digits(z.n),pct(z)]),ordered.findIndex(([d])=>d===x.district)));
  const origin=block(t('Источники и очистка','Sources and cleaning'),
    t('Статичный снимок от 17–18 декабря 2026 года. Даты объявлений различаются. При объединении убрали '+study.stats.cross_source_removed+' возможных повторов с одинаковыми параметрами и ценами в пределах 2%. Правило может пропустить дубликаты или объединить разные квартиры.',
      'Static snapshot assembled on 17–18 December 2026. Listing dates vary. MIXED excludes '+study.stats.cross_source_removed+' potential duplicates matching on the core profile and within 2% in price. Some repeats or false matches may remain.'),
    t('Для части объявлений OLX и Uytoping район определили по тексту объявления и границам районов.',
      'Some OLX and Uytoping listings were assigned to districts using listing text and district boundaries.'));
  for(const [key,url] of [['OLX','https://www.olx.uz/nedvizhimost/kvartiry/prodazha/tashkent/'],['Qayoda','https://qayoda.uz/ru/prodazha/kvartiry/toshkent'],['Uytoping','https://uytoping.uz/toshkent/sale/apartments']]){
    const a=document.createElement('a');a.href=url;a.rel='noopener noreferrer';a.target='_blank';a.textContent=key+' · '+digits(study.stats.source_counts[key]);origin.append(a);
  }
  block(tr('spread'),tr('rangeHelp'),$('rangeTips').textContent);
}
function showView(scroll=false){
  const routes=['#estimate','#compare-view','#method','#geo'];
  const next=Math.max(0,routes.indexOf(location.hash));
  if(next===3 && view!==3){mainX=x;x=geoX;}
  if(next!==3 && view===3){geoX=x;x=mainX;}
  view=next;document.body.dataset.view=String(view);sync();
  $('heading').textContent=dict.titles[view][lang];
  histogram();
  $('work').hidden=view===2;
  $('methodView').hidden=view!==2;
  $('estimate').hidden=view!==0;
  $('rankPanel').hidden=view!==1;
  $('currency').hidden=view===2;
  [...$('navigation').querySelectorAll('a')].forEach((a,i)=>{if(a.getAttribute('href')===routes[view])a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
  $('researchNav').classList.toggle('activeResearch',view===1||view===2);
  $('researchNav').open=false;
  if(view===2)method();
  draw();
  if(scroll)window.scrollTo({top:0,behavior:'instant'});
}
function changeRoute(key){
  if(location.hash===key)showView(true);else location.hash=key;
}
window.addEventListener('hashchange',()=>showView(true));
for(const link of document.querySelectorAll('a[href^="#"]')){
  link.addEventListener('click',e=>{e.preventDefault();changeRoute(link.getAttribute('href'));});
}
$('compareButton').onclick=()=>changeRoute('#compare-view');
$('toQuote').onclick=()=>changeRoute('#estimate');
$('reset').onclick=()=>{x={...initial};page=0;if(view===3)geoExample();else {kind='cat';$('extra').checked=true;activate();$('sorting').value='match';}sync();histogram();draw();};
$('catButton').onclick=()=>{kind='cat';showView();};
$('linearButton').onclick=()=>{kind='linear';showView();};
$('calculation').ontoggle=()=>{if($('calculation').open&&modelHasDistrict(x.district)&&!engine.check(x))mathBody();};
$('lang').onclick=()=>{lang=1-lang;staticText();sync();showView();};
$('printButton').onclick=()=>openReport();
window.addEventListener('beforeprint',()=>{if(view===3)paintAtlas();});
window.addEventListener('afterprint',()=>{if(view===3)renderAtlas();});
$('explain').onclick=()=>$('help').showModal();
$('help').addEventListener('click',e=>{if(e.target===$('help') && e.target.getBoundingClientRect().top>e.clientY)$('help').close();});
function refresh(){page=0;sync();draw();}
for(const id of ['currency','market','rooms']){
  [...$(id).children].forEach((b,i)=>b.onclick=()=>{
    if(id==='currency'){sum=Boolean(i);press(id,i);draw();return;}
    if(id==='market')x.isNew=Boolean(i);
    if(id==='rooms'){
      x.rooms=i+1;
      const [lo,hi]=bounds();
      x.area=Math.max(lo,Math.min(hi,x.area||lo));
    }
    refresh();
  });
}
for(const id of ['district','house','repair']){
  $(id).onchange=()=>{x[id]=$(id).value;if(view===3&&id==='district')geoExample();refresh();};
}
for(const key of ['area','height','floor']){
  $(key).oninput=()=>{x[key]=Number($(key).value);page=0;draw();};
  $(key).onchange=()=>{
    if(key==='height'&&Number.isInteger(x.height)&&x.height>=1&&x.height<=limits().maxHeight&&x.floor>x.height){
      x.floor=x.height;$('floor').value=x.height;
    }
    draw();
  };
}
$('areaRange').oninput=e=>{x.area=Number(e.target.value);$('area').value=x.area;page=0;draw();};
for(const b of document.querySelectorAll('button[data-step]')){
  const name=b.dataset.input,step=Number(b.dataset.step);
  b.onclick=()=>{
    const max=name==='floor'?floorLimit():limits().maxHeight;
    x[name]=Math.min(max,Math.max(1,Math.round(x[name]+step)));
    if(name==='height'&&x.floor>x.height)x.floor=Math.min(x.height,limits().maxFloor);
    refresh();
  };
}
$('next').onclick=()=>{page++;draw();};
$('prev').onclick=()=>{page--;draw();};
function setSource(source){
  src=source;activate();page=0;showView();
}
[...$('sources').children].forEach((el,i)=>el.onclick=()=>setSource(sourceOrder[i]));
$('extra').onchange=()=>{activate();page=0;showView();};
/*GEO_JS*/
const compactUI=matchMedia('(max-width: 800px)');
function updateQuick(){
  if(view!==0||!compactUI.matches){$('quick').hidden=true;return;}
  const bottom=$('modelHost').getBoundingClientRect().bottom;
  $('quick').hidden=!(bottom<0&&$('priceAnalysis').getBoundingClientRect().top>innerHeight-150);
}
const pageScroll=el=>{el.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth',block:'start'});};
window.addEventListener('scroll',updateQuick,{passive:true});window.addEventListener('resize',updateQuick);
$('quickJump').onclick=()=>pageScroll($('priceAnalysis'));
$('toListings').onclick=()=>{pageScroll($('examples'));$('exampleTitle').focus({preventScroll:true});};
$('sorting').onchange=()=>{page=0;draw();};
$('goMap').onclick=()=>{
  const changed=x.district!==geoX.district;
  geoX={...x};
  if(changed||!pointOk(coord('latitude'),coord('longitude'))){setPoint(...(geo.examples[x.district]||[null,null]),true);zoom=1;resetAddress();}
  changeRoute('#geo');
};
$('applyDistrict').onclick=()=>{
  if(!pointOk(coord('latitude'),coord('longitude')))return;
  mainX={...mainX,area:x.area,rooms:x.rooms,district:x.district,height:x.height,floor:x.floor};
  page=0;changeRoute('#estimate');
};
function resetAddress(){atlas.seq++;$('address').value='';closeResults();$('onlineSearch').hidden=true;atlasMessage(null);}
$('sample').addEventListener('click',resetAddress);
$('reset').addEventListener('click',()=>{if(view===3)resetAddress();});
$('district').addEventListener('change',()=>{if(view===3)resetAddress();});
for(const id of ['latitude','longitude'])$(id).addEventListener('input',resetAddress);

/*REPORT_JS*/
staticText();showView();
})();
