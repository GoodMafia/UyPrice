"""Эксперименты UyPrice. Полный запуск из корня проекта: python study/experiments.py
Все результаты получены по ценам объявлений. Отложенные квартиры исключены из обучения.
"""
from pathlib import Path
import json,sys,tempfile
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold
from sklearn.ensemble import RandomForestRegressor
from catboost import CatBoostRegressor
from xgboost import XGBRegressor

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ml.train import prepare, matrix, fit, summarize, DATA, GROUP
OUT=ROOT/"study"
SEED=20261217

def get_distance(d):
    """Attach the old rounded distance using the pre-cleaning OLX row number."""
    raw=pd.read_csv(DATA/"olx.csv")
    geo=pd.read_csv(DATA/"geo_olx.csv")
    assert (geo.olx_row.to_numpy()==np.arange(1,len(raw)+1)).all()
    raw["district"]=raw.district.str.removesuffix(" район")
    raw["area"]=raw.area.round(2)
    raw["price_usd"]=raw.price_usd.round(2)
    keys=list(raw.columns)
    lookup=pd.concat([raw,geo],axis=1).drop_duplicates(keys)
    link=d.merge(lookup, how="left",on=keys,sort=False,validate="many_to_one")
    assert link.dist_center_km.notna().equals(d.source.eq("OLX"))
    return link,geo

def split_predictions(x,y,splits,rich,train_mask):
    """Folds identical across all models. Optionally include fewer training sources."""
    out=np.full(len(y),np.nan)
    for train,test in splits:
        train=train[train_mask[train]]
        test=test[rich[test]]
        out[test]=np.exp(x[test] @ fit(x[train],y[train]))
    return out[rich]

def gap(y,one,many):
    # Positive = including extra sources increased MdAPE on the OLX test cases.
    return float(100*(np.median(np.abs(many-y)/y)-np.median(np.abs(one-y)/y)))

def uncertainty(y,olx,pool,groups):
    """Paired resampling of OLX profiles. Predictions held fixed, no refits."""
    _, inverse=np.unique(groups,return_inverse=True)
    clusters=[np.where(inverse==k)[0] for k in range(inverse.max()+1)]
    rng=np.random.default_rng(SEED)
    result=[]
    for _ in range(5000):
        idx=np.concatenate([clusters[i] for i in rng.integers(len(clusters),size=len(clusters))])
        result.append(gap(y[idx],olx[idx],pool[idx]))
    return np.round(np.quantile(result,[.025,.5,.975]),3).tolist()

def models():
    # No tuning on the test cases. All algorithms see the same numeric columns.
    return {
        'rf':RandomForestRegressor(n_estimators=200,max_features=1.,min_samples_leaf=3,random_state=SEED,n_jobs=1),
        'xgb':XGBRegressor(n_estimators=220,max_depth=4,learning_rate=.05,tree_method="hist",random_state=SEED,n_jobs=1),
        'cat':CatBoostRegressor(iterations=250,depth=5,learning_rate=.06,random_seed=SEED,verbose=False,thread_count=1,allow_writing_files=False)
    }

def tree_parameters(X, y):
    """Export the parameters needed by the same offline JS engine."""
    final=models()['cat'].fit(X.to_numpy(),np.log(y))
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'cat.json'
        final.save_model(str(path),format='json')
        raw=json.loads(path.read_text(encoding='utf-8'))
    trees=[]
    for tree in raw['oblivious_trees']:
        cuts=tree['splits'] or []
        assert all(s['split_type']=='FloatFeature' for s in cuts)
        trees.append([[[s['float_feature_index'],s['border']] for s in cuts],tree['leaf_values']])
    return dict(features=list(X),scale=raw['scale_and_bias'][0],bias=raw['scale_and_bias'][1][0],trees=trees)

def export_model(d,X,y,rich,cv_cat):
    """Package full and OLX-only controls for later independent comparisons."""
    ref = dict(coef=dict(zip(X.columns,fit(X.to_numpy()[rich],y[rich]).round(12).tolist())),
               cat=tree_parameters(X.loc[rich], y[rich]))
    (ROOT/'holdout/olx_reference.json').write_text(json.dumps(ref,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf-8')
    ratios=y[rich]/cv_cat[rich]
    edges=np.linspace(.35,1.75,41)
    out=dict(**tree_parameters(X,y),edges=edges.round(6).tolist(),hist=np.histogram(ratios,edges)[0].tolist(),
        factors=np.quantile(ratios,[.1,.9]).round(6).tolist(),district_metrics={
        name:summarize(y[ix],cv_cat[ix]) for name,ix in d.groupby("district").indices.items()})
    (DATA/'catboost.json').write_text(json.dumps(out,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf-8')
    frame=pd.DataFrame({'sample_id':np.arange(1,len(d)+1),'price_usd':y,'cat_oof_usd':cv_cat.round(5),
        'cat_abs_error_pct':(100*np.abs(y-cv_cat)/y).round(6)})
    frame.to_csv(OUT/'catboost_oof.csv',index=False)

def run():
    d,stats=prepare()
    link,geo=get_distance(d)
    y=d.price_usd.to_numpy()
    ids=d.groupby(GROUP).ngroup().to_numpy()
    rich=d.source.eq("OLX").to_numpy()
    all_rows=np.ones(len(d),bool)
    X=matrix(d)
    full=X.to_numpy()
    splits=list(GroupKFold(n_splits=5).split(full,groups=ids))
    baseline=pd.read_csv(DATA/"evaluation.csv")
    for k,(a,b) in enumerate(splits,1):
        assert (baseline.fold.iloc[b]==k).all()
        assert not set(ids[a]) & set(ids[b])
    common=X[[c for c in X if not c.startswith(("repairs:","house_type:")) and c!='new']]
    no_source=X[[c for c in X if not c.startswith("src:")]]
    no_district=X[[c for c in X if not c.startswith("district:")]]
    plus_geo=np.column_stack([full,link.dist_center_km])
    preds={}
    for tag, x, mask in [
        ("olx",full,rich),("pool",full,all_rows),
        ("olx_q",full,~d.source.eq('Uytoping').to_numpy()),
        ("olx_u",full,~d.source.eq('Qayoda').to_numpy()),
        ("olx_common",common.to_numpy(),rich),("pool_common",common.to_numpy(),all_rows),
        ("olx_dist",plus_geo,rich),("olx_nodistrict",no_district.to_numpy(),rich),
        ("olx_onlydistance",np.column_stack([no_district,link.dist_center_km]),rich),
        ("pool_nosource",no_source.to_numpy(),all_rows),
        ("pool_nodistrict",no_district.to_numpy(),all_rows)
    ]:
        preds[tag]=split_predictions(x,y,splits,rich,mask)
    yi=y[rich]
    for key,col in [('pool','oof_usd'),('olx','olx_only_oof_usd')]:
        np.testing.assert_allclose(preds[key],baseline.loc[rich,col],atol=.00006)
    # Same five folds and same OLX cases for all 3 tree-based methods.
    tree_all={}
    for label,mask in [('olx',rich),('pool',all_rows)]:
        buffers={name:np.full(len(d),np.nan) for name in models()}
        for a,b in splits:
            train=a[mask[a]]
            test=b[mask[b]]
            for name,reg in models().items():
                reg.fit(full[train],np.log(y[train]))
                buffers[name][test]=np.exp(reg.predict(full[test]))
        for name,p in buffers.items():
            preds[label+"_"+name]=p[rich]
            if label=="pool":tree_all[name]=summarize(y,p)
            if label=="pool" and name=='cat': export_model(d,X,y,rich,p)
    assert all(np.isfinite(p).all() for p in preds.values())
    metrics={key:summarize(yi,p) for key,p in preds.items()}
    audit=baseline.loc[rich,["sample_id","district","fold","price_usd"]].copy()
    audit["profile_id"]=ids[rich]+1
    for name,p in preds.items():
        audit[name]=p.round(5)
    audit.to_csv(OUT/"olx_predictions.csv",index=False,encoding="utf-8-sig")
    by_fold=[]
    for fold in range(1,6):
        mask=(audit.fold==fold).to_numpy()
        by_fold.append([fold,int(mask.sum()),*[summarize(yi[mask],preds[tag][mask])['mdape'] for tag in ['olx','pool']]])
    # Sensitivity to a different selection of folds, with group identities preserved.
    repeats=[]
    cat_runs=[]
    for i in range(50):
        cv=list(GroupKFold(n_splits=5,shuffle=True,random_state=SEED+i).split(full,groups=ids))
        a,b=[split_predictions(full,y,cv,rich,m) for m in [rich,all_rows]]
        repeats.append([SEED+i,100*np.median(np.abs(a-yi)/yi),100*np.median(np.abs(b-yi)/yi),gap(yi,a,b)])
        if i<10:
            p=np.zeros(len(y))
            for itrain,itest in cv:
                m=models()['cat'].fit(full[itrain],np.log(y[itrain]))
                p[itest]=np.exp(m.predict(full[itest]))
            cat_runs.append([SEED+i,100*np.median(np.abs(p[rich]-yi)/yi),gap(yi,b,p[rich])])
    cat_re=pd.DataFrame(cat_runs,columns=['seed','cat_mdape','cat_minus_linear_pp'])
    cat_re.round(7).to_csv(OUT/"cat_splits.csv",index=False)
    re=pd.DataFrame(repeats,columns=['seed','olx_mdape','pool_mdape','delta_pp'])
    re.round(7).to_csv(OUT/"repeated_splits.csv",index=False)
    dif=np.abs(yi-preds['pool'])-np.abs(yi-preds['olx'])
    # Focus on district spread. Describe mix, no causal interpretation.
    frame=baseline.copy()
    frame['ppm']=y/d.area
    frame['tall']=d.total_floors>16
    frame['rich']=rich
    def summarize_part(z):
        return pd.Series(dict(n=len(z),olx=int(z.rich.sum()),p25=z.ppm.quantile(.25),
            median=z.ppm.median(),p75=z.ppm.quantile(.75),p90_p10=z.ppm.quantile(.9)/z.ppm.quantile(.1),
            high_pct=100*z.tall.mean(),mdape=z.abs_error_pct.median()))
    zones=frame.groupby("district").apply(summarize_part,include_groups=False).sort_values("mdape")
    zones.round(4).to_csv(OUT/"districts.csv",encoding="utf-8-sig")
    # Rows with identical location/size/rooms/floors stay together.
    # Additional stress test: group matching layouts even across different districts.
    broad=d.groupby(GROUP[1:]).ngroup().to_numpy()
    cv2=list(GroupKFold(n_splits=5).split(full,groups=broad))
    broad_scores=[summarize(yi,split_predictions(full,y,cv2,rich,m))['mdape'] for m in [rich,all_rows]]
    data=dict(seed=SEED,metrics=metrics,other_all=tree_all,by_fold=by_fold,profiles=int(len(np.unique(ids))),
        olx_profiles=int(len(np.unique(ids[rich]))),better=int((dif<0).sum()),worse=int((dif>0).sum()),
        paired_interval=uncertainty(yi,preds['olx'],preds['pool'],ids[rich]),
        cat_minus_linear_interval=uncertainty(yi,preds['pool'],preds['pool_cat'],ids[rich]),
        cat_wins=int((cat_re.cat_minus_linear_pp<0).sum()),
        cat_splits=int(len(cat_re)),
        cat_median_gap=round(float(cat_re.cat_minus_linear_pp.median()),4),
        cat_old_vs_new=uncertainty(yi,preds['olx_cat'],preds['pool_cat'],ids[rich]),
        cat_better=int((np.abs(yi-preds['pool_cat'])<np.abs(yi-preds['pool'])).sum()),
        delta_pp=round(gap(yi,preds['olx'],preds['pool']),4),
        n_worse_splits=int((re.delta_pp>0).sum()),n_better_splits=int((re.delta_pp<0).sum()),
        repeat_delta=np.round(re.delta_pp.quantile([0,.1,.5,.9,1]).to_numpy(),4).tolist(),
        repeat_medians=[float(round(re[c].median(),3)) for c in ['olx_mdape','pool_mdape']],
        broad_scores=broad_scores,
        geo_unique=int(geo.coordinate_group.nunique()),geo_rows=int(len(geo)),geo_cross=int((geo.district_count>1).sum()),
        district_rank_correlation=round(float(zones.mdape.rank().corr(zones.p90_p10.rank())),3),
        raw_above40=int((pd.read_csv(DATA/"additional.csv").total_floors>40).sum()))
    (OUT/"summary.json").write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2))

if __name__=="__main__":
    run()
