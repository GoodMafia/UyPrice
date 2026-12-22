"""Verify fold invariants, saved metrics and final JS predictor consistency."""
from pathlib import Path
import json,math
import numpy as np,pandas as pd
from study import prepare,matrix,metrics,SOURCES,ALGS,PROFILE,TRAIN_SOURCES,eligible
ROOT=Path(__file__).resolve().parent
data=ROOT/'data'
report=json.loads((data/'report.json').read_text(encoding='utf8'))
p=pd.read_csv(data/'predictions.csv')
d,stats=prepare()
assert stats=={k:v for k,v in report['stats'].items() if k!='old_reference'}
assert d.groupby('group_id').fold.nunique().eq(1).all()
assert len(p)==len(d) and p.sample_id.equals(d.sample_id)
assert len(report['results'])==48
assert len({(r['algorithm'],r['train'],r['test']) for r in report['results']})==48
for result in report['results']:
    q=p[p['in_mixed']] if result['test']=='MIXED' else p[p.source.eq(result['test'])]
    v=metrics(q.price_usd.to_numpy(),q[result['train']+'_'+result['algorithm']].to_numpy())
    assert v['n']==result['n']
    assert abs(v['mdape']-result['mdape'])<=.00011
    assert abs(v['mae']-result['mae'])<=.011
    assert v['under20']==result['under20']
for s in SOURCES:
    observed=pd.read_csv(data/(s.upper()+'.csv'))
    mask=(d.in_mixed if s=='MIXED' else d.source.eq(s))
    assert observed.sample_id.tolist()==d.loc[mask,'sample_id'].tolist()
print('Data, source memberships, all 48 metrics and profile splits verified.')
# Recompute exported trees and linear predictions by directly evaluating the saved parameters.
M=json.loads((data/'models.json').read_text(encoding='utf8'));X=matrix(d,stats['districts']).to_numpy()
for s in TRAIN_SOURCES:
    mask=(d.in_mixed if s=='MIXED' else d.source.eq(s)).to_numpy()
    assert int((mask & eligible(d)).sum())==report['training_counts'][s]
    for k in range(1,6):
        folds=pd.read_csv(data/'fold_counts.csv')
        sub=folds[folds.train.eq(s)&folds.fold.eq(k)]
        assert int((mask & eligible(d) & d.fold.ne(k)).sum())==sub.n_train.item()
    xx=X[mask]
    linear=np.exp(xx @ np.array(M[s]['linear']))
    np.testing.assert_allclose(linear,p.loc[mask,s+'_linear_full'],atol=.000002,rtol=1e-9)
    t=M[s]['cat'];v=xx.astype(np.float32);z=np.full(len(xx),t['bias'])
    for splits,leaves in t['trees']:
        leaf=np.zeros(len(xx),int)
        for k,(j,thr) in enumerate(splits):leaf|=(v[:,j]>thr).astype(int)<<k
        z+=t['scale']*np.array(leaves)[leaf]
    np.testing.assert_allclose(np.exp(z),p.loc[mask,s+'_cat_full'],atol=.000002,rtol=1e-9)
print('Saved full models match Python predictions on all eligible source rows.')

from details import extended
from geo import inputs,add_distances,district,read_json,read,fit
rich=read_json('details.json')
for s in ['OLX','MIXED']:
    r=read(s+'.csv')
    a=read('details_'+s+'.csv')
    assert a.sample_id.equals(r.sample_id)
    assert a.fold.equals(r.fold)
    x=extended(r,report['stats']['districts'])
    assert x.columns.tolist()==rich[s]['features']
    for tag in ['linear','cat']:
        exp=rich[s][tag]
        assert metrics(r.price_usd.to_numpy(),a[tag].to_numpy())==exp['score']
        if tag=='linear':pred=np.exp(x.to_numpy()@np.array(exp['model']))
        else:
            t=exp['model'];v=x.to_numpy(dtype=np.float32)
            z=np.full(len(v),t['bias'])
            for splits,leaves in t['trees']:
                indices=np.zeros(len(v),int)
                for k,(j,thr) in enumerate(splits):indices|=(v[:,j]>thr).astype(int)<<k
                z+=t['scale']*np.array(leaves)[indices]
            pred=np.exp(z)
        np.testing.assert_allclose(pred,a[tag+'_full'],rtol=1e-9)
print('Detailed models and held-out scores verified.')
g=read_json('geo.json')
borders=read_json('districts.json')
geo_rows=read('geo_predictions.csv')
assert geo_rows.groupby('tile').block.nunique().eq(1).all()
assert not geo_rows.duplicated(['lat','lon']).any()
assert not geo_rows.duplicated(PROFILE).any()
for row in geo_rows.itertuples():assert district(row.lat,row.lon,borders)==row.district
updated=add_distances(geo_rows.copy(),read('poi.csv'))
np.testing.assert_allclose(updated.filter(like='_km'),geo_rows.filter(like='_km'))
for tag in ('location','control'):
    x=inputs(geo_rows,list(borders),tag=='location')
    coef=g[tag]['coef']
    actual=geo_rows.price_usd.to_numpy()
    pred=np.exp(coef['bias']+x@np.array([coef[k] for k in x]))
    np.testing.assert_allclose(pred,geo_rows[tag+'_full'],rtol=1e-9)
    oof=geo_rows[tag+'_oof'].to_numpy()
    assert metrics(actual,oof)==g[tag]['score']
    for k in range(1,6):
        te=geo_rows.block.eq(k)
        recalculated,_=fit(x[~te],actual[~te],x[te])
        np.testing.assert_allclose(recalculated,oof[te],rtol=1e-9)
print('Geographic groups, distances, both fitted models and five validation folds verified.')
if (ROOT/'dist/index.html').exists():
    import re
    embedded=json.loads(re.search(r'<script type="application/json" id="payload">(.*?)</script>',(ROOT/'dist/index.html').read_text(encoding='utf8'),re.S)[1])
    assert embedded['geo']==g and embedded['study']==report
    for s in SOURCES:
        v=embedded['sets'][s]
        assert len(v['listings'])==len(read(s.upper()+'.csv'))
        if s=='Uytoping':
            cached=read_json('refresh/uytoping_v7.json')
            cached['model']['stats']={'used':len(v['listings']),'zones':len(set(r[0] for r in v['listings']))}
            assert v['base']==cached
            continue
        for mode in ['base','extra']:
            if mode not in v:continue
            pair=v[mode]
            assert pair['cat']['trees']==(M[s]['cat'] if mode=='base' else rich[s]['cat']['model'])['trees']
            assert list(pair['model']['coef'].values())==(M[s]['linear'] if mode=='base' else rich[s]['linear']['model'])
    print('The compiled HTML contains the verified parameters.')

# Coverage, reconciliation, and model eligibility must agree with the files shown in the app.
from audit_coverage import build_coverage
before,_=prepare(include_refresh=False)
coverage=read("coverage.csv")
pd.testing.assert_frame_equal(coverage,build_coverage(before,d,stats["districts"]))
assert len(coverage)==4*12*6
for source in SOURCES:
    obs=read(source.upper()+".csv")
    assert not obs.duplicated(["source","id"])[obs.id.notna()].any()
    for _,g0 in obs.groupby(PROFILE):
        prices=np.sort(g0.price_usd.to_numpy())
        if len(prices)>1:assert np.all(prices[1:]/prices[:-1]>1.02)
    if (ROOT/'dist/index.html').exists():
        values=np.array(embedded["sets"][source]["listings"])
        exp=np.column_stack((obs.district.map(stats["districts"].index),obs[PROFILE[1:]],obs.price_usd,obs.source.map(SOURCES.index)))
        np.testing.assert_allclose(values,exp)
olx=read("OLX.csv")
audit=read("refresh/district_audit.csv")
unresolved=audit.district_evidence.eq("unresolved_district_conflict")
assert not set(audit.loc[unresolved,'id']) & set(olx.id.astype(str))
geo_keys=geo_rows[['sample_id']].merge(olx[['sample_id','id']],validate='one_to_one')
assert 66963176 not in set(geo_keys.id)
assert 'Uytoping' not in report['training_counts']
for source in ['OLX','Uytoping']:
    raw=read('refresh/'+source.lower()+'_raw.csv')
    corrected=read('refresh/'+source.lower()+'.csv')
    assert (raw.id==corrected.id).all()
    assert (raw.district.fillna('')==corrected.reported_district.fillna('')).all()
    idx=corrected.reported_district.fillna('')!=corrected.district.fillna('')
    changes=audit[audit.source.eq(source)&audit.changed.eq('yes')]
    assert set(changes.id)==set(corrected.loc[idx,'id'].astype(str))
    u=changes[changes.district_evidence.str.contains('unique_pin')]
    assert u.border_m.ge(100).all() and not u.duplicated(['lat','lon']).any()
    for r in u.itertuples():assert district(r.lat,r.lon,borders)==r.district
print("All 288 coverage counts, listing values, district decisions and duplicate checks verified.")

# v9: verify the same data is used in both builds, and atlas is deferred.
import gzip, base64
from build import freshness
web=(ROOT/'dist/index.html').read_text(encoding='utf8')
offline=(ROOT/'offline/UyPrice.html').read_text(encoding='utf8')
def script(doc,id):
    return re.search(r'<script\b[^>]*\bid="'+id+r'"[^>]*>(.*?)</script>',doc,re.S)[1]
assert script(web,'mapData') == ''
asset=(ROOT/'dist/assets/atlas.json.gz').read_bytes()
assert base64.b64decode(script(offline,'mapData'),validate=True)==asset
assert asset==(data/'atlas.json.gz').read_bytes()
assert isinstance(json.loads(gzip.decompress(asset))['roads'],list)
assert script(web,'payload')==script(offline,'payload')
v9=json.loads(script(web,'payload'))
np.testing.assert_allclose(v9['geoRange'],np.quantile(geo_rows.price_usd/geo_rows.location_oof,[.1,.9]))
assert len(v9['geoComparables'])==len(geo_rows)
assert v9['freshness']==freshness()
assert len(web.encode('utf8'))<5*1024*1024
assert 'data-src="assets/atlas.json.gz"' in web
print("v9 lazy atlas, offline parity, source timestamps, geo interval and page size verified.")

# Archived source links: same sample id and approved direct URL as source inputs.
from build import listing_links
urls=listing_links()
link_asset=(ROOT/'dist/assets/links.json.gz').read_bytes()
assert script(web,'reportLinks')==''
assert base64.b64decode(script(offline,'reportLinks'),validate=True)==link_asset
links=json.loads(gzip.decompress(link_asset))
expected_link_ids=set()
for source in SOURCES:
    frame=pd.read_csv(data/(source.upper()+'.csv'),dtype={'id':'string'})
    assert v9['sets'][source]['sampleIds']==frame.sample_id.tolist()
    for r in frame.itertuples():
        expected=urls.get((r.source,r.origin,str(r.id)))
        assert links.get(str(r.sample_id))==expected
        if expected:expected_link_ids.add(str(r.sample_id))
assert set(links)==expected_link_ids
assert [r[-1] for r in v9['geoComparables']]==geo_rows.sample_id.tolist()
print("v10 direct archive link provenance and sample identity verified.")
