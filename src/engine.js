/* All calculations use dollars before rounding. Data stays on the device. */
function makeEngine(payload) {
  const {model, listings, districts, cat} = payload;
  const beta=model.coef;
  const sources=['OLX','Uytoping','Qayoda'];
  const groups=districts.map(()=>[]);
  const heights=Array(model.maxHeight+1).fill(0);
  const floors=Array(model.maxFloor+1).fill(0);
  for(const row of listings) {
    groups[row[0]].push(row);
    floors[row[3]]++; heights[row[4]]++;
  }
  const districtSize = id => groups[id].length;
  function check(x) {
    if(!districts.includes(x.district)||!districtSize(districts.indexOf(x.district)))return 'district';
    if(model.district_metrics && !Object.hasOwn(model.district_metrics,x.district))return 'modelDistrict';
    if(!Number.isInteger(x.rooms)||!model.limits[x.rooms])return 'rooms';
    const [lo,hi]=model.limits[x.rooms];
    if(!Number.isFinite(x.area)||x.area<lo||x.area>hi)return 'area';
    if(!Number.isInteger(x.height)||x.height<1||x.height>model.maxHeight)return 'height';
    if(!Number.isInteger(x.floor)||x.floor<1||x.floor>x.height||x.floor>model.maxFloor)return 'floor';
    if(typeof x.isNew!=='boolean')return 'market';
    if(model.detailed&&x.house!=='Кирпичный'&&!Object.hasOwn(beta,'house_type:'+x.house))return 'house';
    if(model.detailed&&x.repair!=='Средний'&&!Object.hasOwn(beta,'repairs:'+x.repair))return 'repair';
    return '';
  }
  // Missing indicator columns are zero. Missing market is zero for an explicit market value.
  function features(x) {
    return {bias:1,log_area:Math.log(x.area),rooms:x.rooms,first:Number(x.floor===1),
       last:Number(x.floor===x.height&&x.height>1),level:x.floor/x.height,
       log_height:Math.log(x.height),new:Number(x.isNew),['district:'+x.district]:1,
       ['house_type:'+x.house]:1,['repairs:'+x.repair]:1};
  }
  function components(x) {
    return Object.entries(features(x)).filter(([name])=>Object.hasOwn(beta,name))
      .map(([name,value])=>({name,value,weight:beta[name],term:value*beta[name]}));
  }
  function linearLog(x){
    return components(x).reduce((sum,c)=>sum+c.term,0);
  }
  // CatBoost symmetric trees. A depth contributes one bit to the leaf index.
  function treeLog(x) {
    const f=features(x);
    const vector=cat.features.map(k=>Math.fround(f[k]||0));
    let total=0;
    for(const [splits,leaves] of cat.trees){
      let index=0;
      for(let k=0;k<splits.length;k++){
        const [feature,threshold]=splits[k];
        if(vector[feature]>threshold)index|=1<<k;
      }
      total+=leaves[index];
    }
    return cat.bias+cat.scale*total;
  }
  function predict(x,kind='linear') {
    if(check(x))return null;
    if(kind==='linear')return Math.exp(linearLog(x));
    if(kind==='cat')return Math.exp(treeLog(x));
    throw Error('Unsupported model');
  }
  function similar(x) {
    const pool=groups[districts.indexOf(x.district)]||[];
    return pool.filter(r=>r[1]===x.rooms && Math.abs(r[2]-x.area)<=10+1e-9)
        .sort((a,b)=>Math.abs(a[2]-x.area)-Math.abs(b[2]-x.area)
        || Math.abs(a[3]-x.floor)-Math.abs(b[3]-x.floor)
        || Math.abs(a[4]-x.height)-Math.abs(b[4]-x.height)||a[5]-b[5]);
  }
  function support(x,matches=similar(x)) {
    if(check(x))return null;
    const zone=groups[districts.indexOf(x.district)];
    const height=heights[x.height],floor=floors[x.floor];
    const districtHeight=zone.filter(r=>r[4]===x.height).length;
    const same=matches.filter(r=>r[4]===x.height).length;
    const rich=zone.filter(r=>r[6]===0).length;
    const weak=x.height>16||height<20||floor<10||matches.length<5||!districtHeight||(model.detailed&&!rich);
    return {height,floor,districtHeight,same,rich,weak};
  }
  function rank(x,kind='linear') {
    if(check(x))return [];
    return districts.map((district,id)=>{
      const item={...x,district};
      return {district,id,n:districtSize(id),price:predict(item,kind),weak:support(item)?.weak};
    }).filter(r=>r.n>0 && r.price!==null).sort((a,b)=>b.price-a.price);
  }
  return {check,components,predict,similar,rank,districtSize,sources,support,treeLog,linearLog};
}
if(typeof module!=='undefined' && module.exports) module.exports=makeEngine;
