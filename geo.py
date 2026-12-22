"""Paired, spatially grouped cross-validation. Uses only bundled snapshots."""
import json
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from study import DATA,read,dump,write,metrics,matrix,PROFILE
KIND=['metro','mall','park','center']
ALPHA=3.0
def read_json(key):return json.loads((DATA/key).read_text(encoding='utf8'))
def inside(lat,lon,ring):
    hit=False
    for (x,y),(u,v) in zip(ring,ring[1:]):
        if (y>lat)!=(v>lat) and lon<(u-x)*(lat-y)/(v-y)+x:hit=not hit
    return hit
def district(lat,lon,boundaries):
    return next((z for z,g in boundaries.items() if any(inside(lat,lon,r) for r in g['parts'])),None)
def km(lat,lon,phi,lam):
    a,b,c,d=map(np.radians,[lat,lon,phi,lam])
    h=np.sin((c-a)/2)**2+np.cos(a)*np.cos(c)*np.sin((d-b)/2)**2
    return 12742*np.arcsin(np.sqrt(np.clip(h,0,1)))
def add_distances(d,poi):
    for k in KIND:
        s=poi[poi.kind.eq(k)] if k!='center' else poi[poi.name.eq('Сквер Амира Тимура')]
        dist=km(d.lat.to_numpy()[:,None],d.lon.to_numpy()[:,None],s.lat.to_numpy(),s.lon.to_numpy())
        d[k+'_km']=dist.min(axis=1)
        d[k+'_name']=s.name.to_numpy()[dist.argmin(axis=1)]
    return d
def inputs(d,zones,geo):
    x=matrix(d,[]).drop(columns='bias')
    for z in zones:x['district:'+z.removesuffix(' район')]=(d.district==z).astype(float)
    if geo:
        for k in KIND:x[k]=np.log1p(d[k+'_km'])
    return x
def fit(x,y,test):
    # Estimate all means and scales on training rows only. Keep the 0/1 flags.
    continuous=['log_area','rooms','level','log_height']+[k for k in KIND if k in x]
    center=x.mean()*0
    scale=center+1
    center[continuous]=x[continuous].mean()
    scale[continuous]=x[continuous].std(ddof=0).replace(0,1)
    reg=Ridge(alpha=ALPHA,solver='svd').fit((x-center)/scale,np.log(y))
    b=reg.coef_/scale
    bias=float(reg.intercept_-b@center)
    pred=np.exp(reg.predict((test-center)/scale))
    np.testing.assert_allclose(np.exp(test@b+bias),pred)
    return pred,{'bias':bias,**b.to_dict()}
def run():
    poi=read('poi.csv')
    bounds=read_json('districts.json')
    d=read('geo_sample.csv').merge(read('OLX.csv')[['sample_id',*PROFILE,'price_usd']],on='sample_id',validate='one_to_one')
    assert not d.duplicated(['lat','lon']).any() and not d.duplicated(PROFILE).any()
    assert all(district(r.lat,r.lon,bounds)==r.district for r in d.itertuples())
    add_distances(d,poi)
    d['tile']=np.floor(d.lat*111.2).astype(int).astype(str)+'_'+np.floor(d.lon*83.5).astype(int).astype(str)
    d['block']=0
    for i,(tr,te) in enumerate(GroupKFold(5).split(d,groups=d.tile),1):
        assert set(d.tile.iloc[tr]).isdisjoint(d.tile.iloc[te])
        d.loc[te,'block']=i
    result={}
    y=d.price_usd.to_numpy()
    for tag in ['control','location']:
        x=inputs(d,list(bounds),tag=='location')
        pred=np.empty(len(d))
        for block in range(1,6):
            te=d.block.eq(block)
            pred[te],_=fit(x[~te],y[~te],x[te])
        full,b=fit(x,y,x)
        result[tag]=dict(coef=b,score=metrics(y,pred))
        print(tag,result[tag]['score'])
        d[tag+'_oof']=pred
        d[tag+'_full']=full
    result.update(tiles=d.tile.nunique(),alpha=ALPHA,points=poi.values.tolist(),zones={k.removesuffix(' район'):v['parts'] for k,v in bounds.items()},
        limits={str(r):[float(g.area.min()),float(g.area.max())] for r,g in d.groupby('rooms')},
        maxHeight=int(d.total_floors.max()),maxFloor=int(d.floor.max()),counts={z.removesuffix(' район'):int((d.district==z).sum()) for z in bounds},
        examples={},ranges={k:[float(d[k+'_km'].min()),float(d[k+'_km'].max())] for k in KIND})
    for z,g in d.groupby('district'):
        row=g.loc[((g.lat-g.lat.median())**2+(g.lon-g.lon.median())**2).idxmin()]
        result['examples'][z.removesuffix(' район')]=[float(row.lat),float(row.lon)]
    write(d,'geo_predictions.csv')
    dump(result,'geo.json')
    print(result['limits'],result['counts'],result['tiles'])
if __name__=='__main__':run()
