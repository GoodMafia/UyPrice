"""UyPrice 8 shared benchmark: platform-by-platform prediction, with one shared GroupKFold partition.
All models use only shared features. Separate per-source data retain cross-posts
for source-specific evaluation; MIXED deduplicates across platforms as well.
"""
import json, math, os
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold
from sklearn.ensemble import RandomForestRegressor
from catboost import CatBoostRegressor
from xgboost import XGBRegressor
from refresh import MAX_PRICE_M2, MIN_PRICE_M2, ORIGINS, audit_refresh, load_refresh, olx_price_usd
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'
SEED=20261217
RATE=12103.8
SOURCES=['OLX','Uytoping','Qayoda','MIXED']
PROFILE=['district','rooms','area','floor','total_floors']
COL=['source','id','page_id','origin',*PROFILE,'price_usd','market','house_type','repairs']
ALGS=['linear','cat','rf','xgb']

def read(name):return pd.read_csv(DATA/name,encoding='utf-8-sig',low_memory=False)
def write(df,name):df.to_csv(DATA/name,index=False,encoding='utf-8-sig')
def dump(obj,name):
    (DATA/name).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf-8')

def near_dedup(d,columns):
    keep=[]; prices={}
    for idx,row in d.iterrows():
        key=tuple(row[c] for c in columns)
        p=row.price_usd
        prev=prices.setdefault(key,[])
        if any(max(p,a)/min(p,a)<=1.02 for a in prev):continue
        keep.append(idx);prev.append(p)
    return d.loc[keep].copy()

def prepare(include_refresh=True):
    old=read('olx_original.csv').assign(source='OLX',page_id='',origin='OLX_old')
    other=read('additional.csv').assign(id='',origin='v3_snapshot')
    raw=read('olx_new_raw.csv')
    unique=raw.drop_duplicates('id',keep='first').copy()
    # Preserve fixed conversion convention for compatibility with archived data.
    unique['price_usd']=olx_price_usd(unique,RATE)
    unique=unique.assign(source='OLX',page_id=unique.page_url,origin='OLX_new')
    # Newer snapshot supersedes old exact ad IDs only if valid.
    for a in [old,other,unique]:
        for c in COL:
            if c not in a:a[c]=''
    refresh=load_refresh(DATA,COL,RATE) if include_refresh else []
    d=pd.concat([*refresh,unique[COL],old[COL],other[COL]],ignore_index=True)
    zones=sorted(other.district.dropna().unique())
    for c in ['rooms','area','floor','total_floors','price_usd']:
        d[c]=pd.to_numeric(d[c],errors='coerce')
    ok=(d.district.isin(zones)&d.rooms.between(1,5)&d.area.between(20,300)&d.total_floors.between(1,30)&d.floor.between(1,25)&(d.floor<=d.total_floors)&d.price_usd.gt(0)&np.isfinite(d.price_usd))
    for c in ['rooms','floor','total_floors']:ok&=d[c]%1==0
    exclude=read('exclusions.csv')
    bad=set(exclude.loc[exclude.source.eq('OLX'),'id'])
    ambiguous=d.source.eq('OLX') & d.id.isin(bad)
    conflict=pd.Series(False,index=d.index)
    if refresh:
        disputed=d.loc[d.source.eq('OLX') & d.district_evidence.eq('unresolved_district_conflict'),'id']
        conflict=d.source.eq('OLX') & d.id.isin(disputed.dropna())
    new_rows=d.origin.isin(ORIGINS.values())
    bad_price=new_rows & ~d.price_usd.div(d.area).between(MIN_PRICE_M2,MAX_PRICE_M2)
    bad_id=d.origin.eq(ORIGINS['OLX']) & d.id.isna()
    rejected=pd.DataFrame({'non_domain':~ok,'manual_excluded':ambiguous,'district_conflict':conflict,
                           'price_m2':bad_price,'invalid_id':bad_id})
    valid=d.loc[~rejected.any(axis=1)].copy()
    for c in ['rooms','floor','total_floors']:valid[c]=valid[c].astype(int)
    valid['area']=valid.area.round(2);valid['price_usd']=valid.price_usd.round(2)
    # Valid refresh rows come first. Blank IDs in the archives do not identify ads.
    identified=valid.loc[valid.id.notna() & valid.id.ne('')]
    repeated=identified.index[identified.duplicated(['source','id'])]
    valid=valid.drop(index=repeated)
    if refresh:
        linked=valid.loc[valid._listing_url.notna() & valid._listing_url.ne('')]
        repeated_url=linked.index[linked.duplicated(['source','_listing_url'])]
        valid=valid.drop(index=repeated_url)
        # Early Uytoping exports lack IDs. Match on the original location and
        # every property field before the usual within-source price filter.
        old_area_matches=0
        moved=valid.loc[valid.origin.eq(ORIGINS['Uytoping']) &
                        valid.reported_district.fillna('').ne('') &
                        valid.district.ne(valid.reported_district)]
        for row in moved.itertuples():
            seen=(valid.origin.eq('v3_snapshot') & valid.source.eq(row.source) &
                  valid.district.eq(row.reported_district) &
                  valid.price_usd.between(row.price_usd/1.02,row.price_usd*1.02))
            for key in PROFILE[1:]:
                seen &= valid[key].eq(getattr(row,key))
            valid.loc[seen,'district']=row.district
            old_area_matches+=int(seen.sum())
    separate=near_dedup(valid,['source']+PROFILE)
    original_index=separate.index
    separate=separate[COL].reset_index(drop=True)
    separate.insert(0,'sample_id',np.arange(1,len(separate)+1))
    separate['group_id']=separate.groupby(PROFILE).ngroup()
    separate['fold']=0
    for fold,(tr,te) in enumerate(GroupKFold(n_splits=5).split(separate,groups=separate.group_id),1):
        assert not set(separate.group_id.iloc[tr])&set(separate.group_id.iloc[te])
        separate.loc[te,'fold']=fold
    # Prefer richer OLX rows then Qayoda then Uytoping for near-duplicates. Keep
    # genuine distinct-profile-price observations. Mixed selection never changes fold.
    mixed=near_dedup(separate.assign(priority=separate.source.map({'OLX':0,'Qayoda':1,'Uytoping':2})).sort_values(['priority','sample_id']),PROFILE).drop(columns='priority')
    separate['in_mixed']=separate.sample_id.isin(mixed.sample_id)
    separate['price_m2']=(separate.price_usd/separate.area).round(2)
    stats=dict(new_page_rows=len(raw),new_unique_ids=len(raw.drop_duplicates('id')),new_valid_before_profile_dedup=int(valid.origin.eq('OLX_new').sum()),
               non_domain=int((~ok).sum()),manual_excluded=int((ok & ambiguous).sum()),old_olx=len(old),superseded_id=len(repeated),within_source_removed=len(valid)-len(separate),
               cross_source_removed=len(separate)-len(mixed),combined=len(mixed),
               source_counts={k:int((separate.source==k).sum()) for k in SOURCES[:3]},
               origins={str(k):int(v) for k,v in separate.origin.value_counts().items()},
               collection_pages=int(read('olx_collection.csv').status.eq('ok').sum()),districts=zones)
    if refresh:
        status=rejected.idxmax(axis=1).where(rejected.any(axis=1),'duplicate_profile')
        status.loc[repeated]='duplicate_id'
        status.loc[repeated_url]='duplicate_url'
        status.loc[original_index]='kept'
        stats['refresh']=audit_refresh(d,status,original_index[mixed.index])
        stats['legacy_district_matches']=old_area_matches
    return separate,stats

def matrix(d,zones):
    m={'bias':np.ones(len(d)),'log_area':np.log(d.area),'rooms':d.rooms,'first':(d.floor==1),'last':(d.floor==d.total_floors)&(d.total_floors>1),'level':d.floor/d.total_floors,'log_height':np.log(d.total_floors)}
    for zone in zones:
        if zone!='Чиланзарский район':m['district:'+zone]=d.district.eq(zone)
    return pd.DataFrame(m,index=d.index).astype(float)

def model(tag):
    if tag=='cat':return CatBoostRegressor(iterations=250,depth=5,learning_rate=.06,random_seed=SEED,verbose=False,thread_count=2,allow_writing_files=False)
    if tag=='rf':return RandomForestRegressor(n_estimators=200,min_samples_leaf=3,max_features=1.,n_jobs=2,random_state=SEED)
    if tag=='xgb':return XGBRegressor(n_estimators=220,max_depth=4,learning_rate=.05,tree_method='hist',random_state=SEED,n_jobs=2)
    raise ValueError(tag)
def fit_predict(tag,x,y,xx,export=False):
    if tag=='linear':
        b=np.linalg.lstsq(x,np.log(y),rcond=None)[0]
        return np.exp(xx@b),b.tolist() if export else None
    reg=model(tag).fit(x,np.log(y))
    if export and tag=='cat':
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'tree.json';reg.save_model(str(out),format='json');j=json.loads(out.read_text())
        trees=[]
        for tree in j['oblivious_trees']:
            assert all(s['split_type']=='FloatFeature' for s in tree['splits'])
            trees.append([[[s['float_feature_index'],s['border']] for s in tree['splits']],tree['leaf_values']])
        details=dict(scale=j['scale_and_bias'][0],bias=j['scale_and_bias'][1][0],trees=trees)
    else:details=None
    return np.exp(reg.predict(xx)),details

def metrics(y,p):
    ape=100*abs(p-y)/y
    return dict(n=len(y),mdape=round(float(np.median(ape)),4),mae=round(float(np.mean(abs(p-y))),2),
                under20=round(float(100*np.mean(ape<=20)),4))

# Uytoping is reserved for lookup and evaluation. The standalone
# predictor for that source is a frozen, pre-existing v7 export.
TRAIN_SOURCES=['OLX','Qayoda','MIXED']

def eligible(rows):
    return rows.source.ne('Uytoping').to_numpy()

def run():
    d,stats=prepare()
    print('DATA',json.dumps(stats,ensure_ascii=False),flush=True)
    m=matrix(d,stats['districts']);X=m.to_numpy();y=d.price_usd.to_numpy()
    masks={k:(d.source.eq(k).to_numpy() if k!='MIXED' else d.in_mixed.to_numpy()) for k in SOURCES}
    out=d[['sample_id','source','group_id','fold','in_mixed','price_usd']].copy()
    # Every model sees exactly the same held-out records (all source-specific
    # rows). No possible same-profile matches are allowed across train and test.
    models={};results=[];fold_counts=[];bands={}
    for train in TRAIN_SOURCES:
        mask=masks[train];fitting=mask & eligible(d);models[train]={};bands[train]={}
        for tag in ALGS:
            pred=np.full(len(d),np.nan)
            for k in range(1,6):
                tr=fitting & d.fold.ne(k).to_numpy();te=d.fold.eq(k).to_numpy()
                assert not set(d.group_id[tr])&set(d.group_id[te])
                if tag=='linear':
                    fold_counts.append(dict(train=train,fold=k,n_train=int(tr.sum()),**{('test_'+s):int((te&masks[s]).sum()) for s in SOURCES}))
                pred[te],_=fit_predict(tag,X[tr],y[tr],X[te])
            assert np.isfinite(pred).all() and (pred>0).all()
            out[train+'_'+tag]=pred.round(5)
            for test in SOURCES:
                te=masks[test];results.append(dict(algorithm=tag,train=train,test=test,**metrics(y[te],pred[te])))
            if tag in ('linear','cat'):
                model_pred,params=fit_predict(tag,X[fitting],y[fitting],X[mask],export=True)
                models[train][tag]=params
                # Site interval refers to same-source OOF ratios; mixed uses pooled dedup rows.
                bands[train][tag]=np.quantile(y[mask]/pred[mask],[.1,.9]).tolist()
                # Check full fit's numeric stability using a sample of real inputs in tests.
                out.loc[mask,train+'_'+tag+'_full']=model_pred.round(6)
            print('DONE',train,tag,flush=True)
    # Same held-out OLX cases for old-vs-expanded comparison. Ensure no overlap
    # by property profile or old ad ID, including ads with edited attributes.
    ref=read('olx_original.csv')
    ref=ref.loc[ref.district.isin(stats['districts'])&ref.rooms.between(1,5)&ref.area.between(20,300)&ref.floor.between(1,25)&ref.total_floors.between(1,30)&(ref.floor<=ref.total_floors)&ref.price_usd.gt(0)].copy()
    ref['area']=ref.area.round(2)
    for col in ['rooms','floor','total_floors']:ref[col]=ref[col].astype(int)
    ref=near_dedup(ref,PROFILE)
    rx=matrix(ref,stats['districts']).to_numpy()
    def keys(frame):return list(frame[PROFILE].itertuples(index=False,name=None))
    rkeys=keys(ref);ry=ref.price_usd.to_numpy()
    old_results=[]
    for tag in ['linear','cat']:
        pred=np.full(len(d),np.nan)
        for k in range(1,6):
            held=d.loc[d.fold.eq(k)]
            keys_out=set(keys(held));ids_out=set(held.loc[held.source.eq('OLX'),'id'].dropna())
            tr=np.array([key not in keys_out and rid not in ids_out for key,rid in zip(rkeys,ref.id)])
            te=(d.fold.eq(k)&d.source.eq('OLX')).to_numpy()
            pred[te],_=fit_predict(tag,rx[tr],ry[tr],X[te])
        te=masks['OLX']
        old_results.append({'algorithm':tag,'before':metrics(y[te],pred[te]),
            'after':metrics(y[te],out.loc[te,'OLX_'+tag].to_numpy())})
        out['old_OLX_'+tag]=pred
    stats['old_reference']=len(ref)
    for source in SOURCES:
        part=d.loc[masks[source]].copy()
        write(part,'MIXED.csv' if source=='MIXED' else source.upper()+'.csv')
    write(out,'predictions.csv');write(pd.DataFrame(results),'metrics.csv');write(pd.DataFrame(fold_counts),'fold_counts.csv')
    report={'stats':stats,'sources':SOURCES,'training_counts':{k:int((masks[k]&eligible(d)).sum()) for k in TRAIN_SOURCES},'algorithms':ALGS,'features':list(m),'results':results,'old_comparison':old_results,'bands':bands,'rate':RATE}
    dump(report,'report.json')
    dump(models,'models.json')
    # All source-specific support counts computed from independently cleaned rows.
    dump([ [stats['districts'].index(r.district),int(r.rooms),float(r.area),int(r.floor),int(r.total_floors),float(r.price_usd),SOURCES.index(r.source),bool(r.in_mixed)] for r in d.itertuples()],'listings.json')
    print(pd.DataFrame(results).query('algorithm=="cat"').pivot(index='train',columns='test',values='mdape').to_string(),flush=True)
if __name__=='__main__':run()
