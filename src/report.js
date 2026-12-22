// Product-facing evidence. All prices are archived asking prices, never sale prices.
let reportLinks={},reportLinkPromise=null,reportLinkState='unloaded',reportLoading=false;
async function ensureReportLinks(){
 if(reportLinkState==='ready')return;
 if(reportLinkPromise)return reportLinkPromise;
 reportLinkPromise=(async()=>{
   const el=$('reportLinks');
   let bytes;
   if(el.textContent.trim())bytes=Uint8Array.from(atob(el.textContent.trim()),c=>c.charCodeAt(0));
   else{
     const resp=await fetch(el.dataset.src);if(!resp.ok)throw Error('Link archive unavailable');
     bytes=new Uint8Array(await resp.arrayBuffer());
   }
   const txt=bytes[0]===31&&bytes[1]===139?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text():new TextDecoder().decode(bytes);
   reportLinks=JSON.parse(txt);reportLinkState='ready';
 })();
 try{await reportLinkPromise;}catch{reportLinkState='unavailable';reportLinks={};}finally{reportLinkPromise=null;}
}
const median=values=>{
 if(!values.length)return null;
 const sorted=[...values].sort((a,b)=>a-b),m=Math.floor(sorted.length/2);
 return sorted.length%2?sorted[m]:(sorted[m-1]+sorted[m])/2;
};
function rangeText(price,factors){return factors.map(f=>money(price*f)).join(' – ');}
const archiveCaution=()=>t('Цены предложения из архивной выборки; фактические суммы сделок и доступность квартир неизвестны.','Archived asking prices; actual sale prices and listing availability are unknown.');
const uncertainty=()=>t('Границы по 10-му и 90-му процентилям отношения цены объявления к прогнозу на проверочных данных. Для отдельной квартиры попадание не гарантировано.','Range from the 10th and 90th percentiles of held-out price/prediction ratios. It does not guarantee the price of a specific apartment.');
const formatCapture=v=>v?new Intl.DateTimeFormat(t('ru-RU','en-GB'),{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Tashkent'}).format(new Date(v)):t('нет даты','date unknown');
function captureAge(v){
 if(!v)return t('дата неизвестна','unknown date');
 const days=Math.max(0,Math.floor((Date.now()-Date.parse(v))/864e5));
 return days>7?t('снимку '+days+' дн. · проверь актуальность',days+' days old · check freshness'):t('снимку '+days+' дн.',days+' days old');
}
function updateFreshness(){
 const root=$('freshness'), selected=view===3?['OLX','OSM']:src==='MIXED'?['OLX','Qayoda','Uytoping']:[src];
 // On the method screen the same dates are available alongside research controls.
 const target=view===2?$('methodSources'):$('sourceHost').parentElement;
 if(root.parentElement!==target)target.append(root);
 const map={OLX:'OLX',Qayoda:'QAYODA',Uytoping:'UYTOPING',OSM:'OSM'};
 const dated=selected.map(k=>payload.freshness[k]).filter(Boolean).sort((a,b)=>Date.parse(a)-Date.parse(b));
 $('freshnessTitle').textContent=t('Архив данных','Data snapshot')+' · '+(dated.length?formatCapture(dated[0]).split(',')[0]:t('дата неизвестна','unknown date'));
 const body=$('freshnessBody');body.replaceChildren();
 for(const key of ['OLX','Qayoda','Uytoping','OSM']){
  const line=document.createElement('div');line.className='snapshot-line';
  const name=document.createElement('b'),value=document.createElement('span');name.textContent=map[key];
  const date=payload.freshness[key];value.textContent=formatCapture(date)+' · '+captureAge(date);
  if(!date||Date.now()-Date.parse(date)>7*864e5)value.className='snapshot-old';
  line.append(name,value);body.append(line);
 }
 const note=document.createElement('p');note.textContent=t('Время последнего успешного сбора строк, Ташкент (UTC+5). В выборке также есть более старые записи. Карта OSM датируется своим снимком. Uytoping — параметры модели v7; свежие строки используются для аналогов. Автообновление не подключено.','Latest successful collection of rows, Tashkent (UTC+5). The archive also includes older records. OSM has its own snapshot date. Uytoping uses v7 model parameters; newer rows are for comparison. Automatic refresh is not configured.');body.append(note);
}
function updateProductLabels(){
 $('reportLabel').textContent=t('Отчёт','Report');
 $('reportMainButton').textContent=t('Сформировать отчёт','Create report');
 $('researchNavTitle').textContent=t('Исследование','Research');
 $('modelSummary').textContent=t('Выбрать модель оценки','Choose estimation model');
 $('distributionSummary').textContent=t('Распределение ошибок','Error distribution');
 $('geoResearchSummary').textContent=t('Проверка геомодели','Geographic model validation');
 $('rangePlain').textContent=uncertainty()+' '+archiveCaution();
 $('geoRangeLabel').textContent=t('Ориентировочный диапазон','Indicative range');
 $('geoRangeNote').textContent=uncertainty()+' '+archiveCaution();
 $('decisionTitle').textContent=t('Сравнение с архивом объявлений','Compare with listing archive');
 $('askingLabel').textContent=t('Цена объявления для сравнения, USD (необязательно)','Asking price to compare, USD (optional)');
 $('askingPrice').placeholder=t('Например 75000','E.g. 75000');
}
function nearbyComparables(a,b){
 return payload.geoComparables.filter(r=>r[2]===districts.indexOf(x.district)&&r[3]===x.rooms&&Math.abs(r[4]-x.area)<=10)
   .map(r=>({source:'OLX',rooms:r[3],area:r[4],floor:r[5],height:r[6],price:r[7],link:reportLinks[r[8]],km:distance(a,b,r[0],r[1])}))
   .filter(r=>r.km<=2).sort((a,b)=>a.km-b.km||Math.abs(a.area-x.area)-Math.abs(b.area-x.area));
}
function commonRows(matches){
 return view===3?matches:matches.map(r=>({source:engine.sources[r[6]],rooms:r[1],area:r[2],floor:r[3],height:r[4],price:r[5],link:reportLinks[sets[src].sampleIds[sets[src].listings.indexOf(r)]]}));
}
const matchRule=()=>view===3?t('OLX, тот же район, до 2 км по прямой от метки, столько же комнат, площадь ±10 м². Координаты и границы приблизительные; район в тексте карточки может отличаться.','OLX, same district, within 2 km straight-line distance, same room count, area ±10 m². Coordinates and boundaries are approximate; the listing title may identify a different district.'):t('Тот же район, столько же комнат, площадь ±10 м². Точный адрес, этажность и отделка могут отличаться.','Same district, same room count, area ±10 m². Exact address, building height and finish may differ.');
function rowsForTable(rows){return rows.slice(0,5).map(r=>[r.source,r.rooms,areaStr(r.area),r.floor+' / '+r.height,...(view===3?[digits(r.km,1)+t(' км',' km')]:[]),money(r.price/r.area,true,true),money(r.price,false,true)]);}
function compareTable(rows,withLinks=false){
 const outer=table([t('Источник','Source'),t('Комн.','Rooms'),t('Площадь','Area'),t('Этаж','Floor'),...(view===3?[t('До точки','From pin')]:[]),t('За м²','Per m²'),t('Цена','Price')],rowsForTable(rows));
 if(withLinks)Array.from(outer.querySelectorAll('tbody tr')).forEach((tr,i)=>{
  const href=rows[i].link;
  if(!href)return;
  const cell=tr.cells[0],a=document.createElement('a');a.textContent=cell.textContent;
  a.href=href;a.target='_blank';a.rel='noopener noreferrer';a.title=t('Исходная ссылка из архива','Archived source link');
  cell.replaceChildren(a);
 });
 return outer;
}
let decision=null,askingRoute=null;
function updateDecision(price,matches){
 const root=$('decisionPanel');root.hidden=view===2||view===1||!Number.isFinite(price)||price<=0;
 decision=null;
 if(root.hidden)return;
 const route=view===3?'geo':'standard';
 if(askingRoute!==route){$('askingPrice').value='';askingRoute=route;}
 const rows=commonRows(matches),m=median(rows.map(r=>r.price/r.area)),reliable=rows.length>=5;
 decision={price,rows,m,reliable,factors:view===3?payload.geoRange:active().factors};
 $('decisionSummary').textContent=digits(rows.length)+' '+adWord(rows.length)+(reliable?t(' · медиана ',' · median ')+money(m,true,true)+' / '+tr('sqm'):t(' · выборка слишком мала для опорной медианы',' · too few for a reference median'));
 $('decisionNote').textContent=matchRule()+' '+archiveCaution();
 $('decisionRows').replaceChildren();
 if(view===3&&rows.length)$('decisionRows').append(compareTable(rows));
 updateAsking();
}
function updateAsking(){
 const e=$('askingComparison');e.textContent='';
 if(!decision)return;
 const input=$('askingPrice');if(!input.value)return;
 const val=input.valueAsNumber;
 if(!Number.isFinite(val)||val<=0||!input.checkValidity()){e.textContent=t('Введи положительную цену в USD.','Enter a positive USD price.');return;}
 const {price,factors,m,reliable}=decision;
 const [lo,hi]=factors.map(f=>f*price);
 let msg=val<lo?t('Ниже ориентировочного диапазона модели.','Below the indicative model range.'):val>hi?t('Выше ориентировочного диапазона модели.','Above the indicative model range.'):t('В пределах ориентировочного диапазона модели.','Within the indicative model range.');
 if(reliable){
  const delta=(val/x.area/m-1)*100;
  msg+=' '+t('Цена за м² относительно медианы аналогов: ','Price per m² relative to matched median: ')+(delta>=0?'+':'−')+digits(Math.abs(delta),1)+'%.';
 }
 e.textContent=msg+' '+t('Сравнение не подтверждает, что объект выгодный или завышен: условия сделки, состояние и время продажи неизвестны.','This comparison does not establish a bargain or overpricing: transaction terms, condition and time to sell are unknown.');
}
$('askingPrice').oninput=updateAsking;
$('reportMainButton').onclick=()=>openReport();
function reportElement(tag,content,root){
 const e=document.createElement(tag);e.textContent=content;if(root)root.append(e);return e;
}
function statCard(root,label,value){
 const cell=document.createElement('div');reportElement('span',label,cell);reportElement('strong',value,cell);root.append(cell);
}
function downloadReport(sheet){
 // The report is a small, independent HTML document. No model, atlas or raw data
 // travels with it. Any original source links are passive until clicked.
 const css=$('reportCss').textContent;
 const caption=t('Печать / PDF','Print / PDF');
 const markup='<!DOCTYPE html><html lang="'+(lang?'en':'ru')+'"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>UyPrice · '+t('Отчёт','Report')+'</title><style>'+css+'</style></head><body><div class="report-doc-actions"><button type="button" onclick="window.print()">'+caption+'</button></div>'+sheet.outerHTML+'</body></html>';
 const url=URL.createObjectURL(new Blob([markup],{type:'text/html;charset=utf-8'}));
 const a=document.createElement('a');
 const date=new Intl.DateTimeFormat('en-CA',{year:'numeric',month:'2-digit',day:'2-digit',timeZone:'Asia/Tashkent'}).format(new Date()).replace(/[^0-9-]/g,'');
 a.href=url;a.download='UyPrice-report-'+date+'.html';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
async function openReport(){
 if($('printButton').disabled||view===2||reportLoading)return;
 const context=()=>JSON.stringify([view,src,kind,lang,sum,x,view===3?coord('latitude'):null,view===3?coord('longitude'):null]);
 const started=context();reportLoading=true;
 $('reportMainButton').textContent=t('Готовим отчёт…','Preparing report…');
 try{await ensureReportLinks();}finally{reportLoading=false;$('reportMainButton').textContent=t('Сформировать отчёт','Create report');}
 if(started!==context()||$('printButton').disabled||view===2)return;
 const isGeo=view===3, a=isGeo?coord('latitude'):null,b=isGeo?coord('longitude'):null, near=isGeo?locate(a,b):[];
 const price=isGeo?ridge(geo.location.coef,x,near):engine.predict(x,kind);
 if(!Number.isFinite(price)||price<=0)return;
 const factors=isGeo?payload.geoRange:active().factors,rows=commonRows(isGeo?nearbyComparables(a,b):engine.similar(x));
 const sheet=document.createElement('section');sheet.className='report-sheet';
 reportElement('div','UYPRICE · '+t('ТАШКЕНТ','TASHKENT'),sheet).className='report-kicker';
 const title=reportElement('h2',t('Отчёт об оценке квартиры','Apartment estimate report'),sheet);title.id='reportTitle';
 reportElement('p',[local(x.district),areaStr(x.area),roomCount(),tr('floor')+' '+x.floor+'/'+x.height,...(!isGeo&&rich?[tr(x.isNew?'new':'used'),local(x.repair),local(x.house)]:[])].join(' · '),sheet).className='report-meta';
 reportElement('p',t('Составлен ','Created ')+formatCapture(new Date().toISOString()),sheet).className='report-meta';
 const hero=document.createElement('div');hero.className='report-result';sheet.append(hero);
 reportElement('p',t('Ориентировочный диапазон цен предложения','Indicative asking-price range'),hero);
 reportElement('h3',rangeText(price,factors),hero);
 reportElement('strong',t('Прогноз модели ','Model prediction ')+money(price,false,true),hero);
 const m=rows.length>=5?median(rows.map(r=>r.price/r.area)):null;
 const stats=document.createElement('div');stats.className='report-grid';sheet.append(stats);
 statCard(stats,t('Прогноз за м²','Estimate per m²'),money(price/x.area,true,true));
 statCard(stats,t('Медиана аналогов за м²','Matched median per m²'),m===null?'—':money(m,true,true));
 statCard(stats,t('Найдено аналогов','Matched listings'),digits(rows.length));
 reportElement('h4',t('На чём основан расчёт','Basis for the estimate'),sheet);
 const method=isGeo?'OLX · Ridge · '+t('район + расстояния','district + distances'):src.toUpperCase()+' · '+modelName()+modelVersion();
 const inputs=t('Район, площадь, число комнат, этаж и этажность','District, area, rooms, floor and storeys');
 reportElement('p',method+'. '+inputs+(isGeo?t('; расстояния по прямой до ориентиров.','; straight-line distances to landmarks.'):rich?t('; дополнительно тип дома, ремонт и рынок.','; also construction, finish and market segment.'):'.'),sheet);
 if(isGeo){
  reportElement('p',(example?t('Демонстрационная точка района. ','District example point. '):'')+near.map(p=>p.name+' · '+digits(p.km,2)+t(' км',' km')).join(' · '),sheet);
  reportElement('p',t('В отчёт не включены координаты выбранной точки.','The selected point coordinates are omitted from the report.'),sheet);
 }
 if(m!==null){
  const delta=(price/x.area/m-1)*100;
  reportElement('p',t('Прогноз за м² отличается от медианы аналогов на ','The model estimate per m² differs from the matched median by ')+(delta>=0?'+':'−')+digits(Math.abs(delta),1)+'%. '+t('Это сравнение цен, не оценка причинной надбавки.','This is a descriptive price comparison, not a causal premium.'),sheet);
 }
 const validAsk=decision&&$('askingPrice').value&&$('askingPrice').checkValidity()&&$('askingPrice').valueAsNumber>0;
 if(validAsk)reportElement('p',t('Введённая цена: ','Entered asking price: ')+digits($('askingPrice').valueAsNumber,0)+' USD. '+$('askingComparison').textContent,sheet);
 reportElement('h4',t('Сопоставимые предложения','Comparable asking prices'),sheet);
 reportElement('p',matchRule()+(m===null?t(' Меньше пяти аналогов: медиана не показывается.',' Fewer than five matches: the median is not shown.'):'')+(rows.length>5?t(' В таблице пять наиболее близких аналогов.',' The five closest matches are shown.'):'') ,sheet);
 if(rows.length)sheet.append(compareTable(rows,true));
 const footer=document.createElement('div');footer.className='report-footnote';sheet.append(footer);
 reportElement('p',t('Снимки источников: ','Source captures: ')+(isGeo?['OLX','OSM']:src==='MIXED'?['OLX','Qayoda','Uytoping']:[src]).map(k=>k+' '+formatCapture(payload.freshness[k])).join(' · '),footer);
 reportElement('p',uncertainty()+' '+archiveCaution(),footer);
 if(rows.some(r=>r.link))reportElement('p',t('Ссылки из архива ведут на исходные объявления, если страницы ещё доступны.','Archive links open source listings if the pages remain available.'),footer);
 if(reportLinkState!=='ready')reportElement('p',t('Архив ссылок недоступен; числовая оценка сохранена.','Link archive unavailable; numerical estimate is preserved.'),footer);
 if(!isGeo&&src==='Uytoping')reportElement('p',t('Модель Uytoping v7; более свежие строки — только для подбора аналогов.','Uytoping v7 model; newer rows are for comparisons only.'),footer);
 const controls=document.createElement('div');controls.className='report-actions';
 const add=(text,fn)=>{let button=reportElement('button',text,controls);button.type='button';button.onclick=fn;return button;};
 const dialog=$('reportDialog');
 add(t('Скачать HTML','Download HTML'),()=>downloadReport(sheet));
 add(t('Печать / PDF','Print / PDF'),()=>{
  const print=document.createElement('div');print.id='reportPrint';print.append(sheet.cloneNode(true));document.body.append(print);document.body.classList.add('print-report');
  // Keep the report in the print DOM until the browser has finished printing.
  const cleanup=()=>{document.body.classList.remove('print-report');print.remove();};
  window.addEventListener('afterprint',cleanup,{once:true});
  try{window.print();}catch(e){cleanup();throw e;}
 });
 const copy=add(t('Копировать текст','Copy text'),async()=>{
  const content=sheet.innerText;
  try{await navigator.clipboard.writeText(content);copy.textContent=t('Скопировано','Copied');}
  catch{const area=document.createElement('textarea');area.value=content;area.readOnly=true;area.setAttribute('aria-label',t('Выделенный текст отчёта','Selected report text'));$('reportContent').append(area);area.select();copy.textContent=t('Выделено для копирования','Selected for copying');}
 });
 add(t('Закрыть','Close'),()=>dialog.close());
 $('reportContent').replaceChildren(controls,sheet);dialog.showModal();
}
