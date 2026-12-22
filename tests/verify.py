"""Audit the saved sample, rerun cross-validation and check JS against Python."""
from pathlib import Path
import json
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ml.train import GROUP, DATA, train, matrix, fit  # noqa: E402
from study.experiments import models  # noqa: E402


def main():
    saved = json.loads((DATA / "model.json").read_text(encoding="utf-8"))
    model, frame = train(write=False)
    csv = pd.read_csv(DATA / "tashkent_expanded.csv")
    stats = model["stats"]
    assert saved["stats"] == stats and saved["metrics"] == model["metrics"]
    assert len(csv) == len(frame) == stats["used"]
    assert stats["initial"] + stats["added"] == stats["total"]
    assert stats["total"] - sum(stats[k] for k in ("invalid","exact","close")) == len(csv)
    assert csv.groupby(GROUP).fold.nunique().max() == 1
    assert set(csv.fold) == {1, 2, 3, 4, 5}
    assert not csv.duplicated(GROUP + ["price_usd"]).any()
    assert csv.loc[csv.source != "OLX","source_page"].str.startswith("https://").all()
    assert csv.loc[csv.source != "OLX",["house_type","market","repairs"]].isna().all().all()
    assert csv.district.nunique() == 12
    audit = pd.read_csv(DATA / "evaluation.csv")
    assert audit.sample_id.is_unique and audit.sample_id.equals(csv.sample_id)
    assert audit.fold.equals(csv.fold)
    for area,part in audit.groupby('district'):
        m = saved['district_metrics'][area.removesuffix(' район')]
        assert m['n'] == len(part)
        assert m['mdape'] == round(float(part.abs_error_pct.median()),2)
    err = 100*(audit.price_usd-audit.oof_usd).abs()/audit.price_usd
    np.testing.assert_allclose(audit.abs_error_pct, err, atol=2e-6)
    assert round(float(err.median()),2) == saved['metrics']['all']['mdape']
    subset = audit.loc[audit.source == 'OLX']
    for name,col in [('expanded','oof_usd'),('previous','m5_oof_usd'),
                     ('baseline','baseline_oof_usd'),('restricted','olx_only_oof_usd')]:
        score = 100*((subset.price_usd-subset[col]).abs()/subset.price_usd).median()
        assert round(float(score),2) == saved['metrics'][name]['mdape']
    assert csv.district.str.removesuffix(" район").equals(frame.district)
    np.testing.assert_allclose(csv[["area","floor","total_floors","price_usd"]],
                               frame[["area","floor","total_floors","price_usd"]])
    for _, group in frame.groupby(GROUP):
        if len(group) > 1:
            a = np.sort(group.price_usd.to_numpy())
            assert (a[1:]/a[:-1] > 1.02).all()
    assert model["coef"].keys() == saved["coef"].keys()
    np.testing.assert_allclose([model["coef"][k] for k in saved["coef"]],
                               list(saved["coef"].values()), atol=1e-9)
    print("Sample and grouped CV OK.", stats)

    html = (ROOT / "dist/index.html").read_text(encoding="utf-8")
    payload = json.loads(html.split('<script type="application/json" id="payload">')[1]
                          .split("</script>")[0])
    assert payload["model"] == saved
    assert payload["study"] == json.loads((ROOT/'study/summary.json').read_text(encoding='utf-8'))
    assert payload['cat'] == json.loads((DATA/'catboost.json').read_text(encoding='utf-8'))
    assert saved['maxHeight']==csv.total_floors.max()==30
    assert saved['maxFloor']==csv.floor.max()==25
    assert 'max="40"' not in html
    data=payload['study']
    cat_p=pd.read_csv(ROOT/'study/catboost_oof.csv')
    pairs=pd.read_csv(ROOT/'study/olx_predictions.csv')
    assert cat_p.sample_id.equals(csv.sample_id)
    assert set(pairs.sample_id)==set(csv.loc[csv.source=='OLX','sample_id'])
    np.testing.assert_allclose(cat_p.loc[csv.source=='OLX','cat_oof_usd'],pairs.pool_cat,rtol=1e-9)
    for name,val in data['metrics'].items():
        err=abs(pairs[name]-pairs.price_usd)
        assert abs(100*(err/pairs.price_usd).median()-val['mdape'])<.00501
        assert abs(err.mean()-val['mae'])<.00501
    assert round(float(cat_p.cat_abs_error_pct.median()),2)==data['other_all']['cat']['mdape']
    for area,idx in csv.groupby('district').indices.items():
        assert round(float(cat_p.iloc[idx].cat_abs_error_pct.median()),2)==payload['cat']['district_metrics'][area.removesuffix(' район')]['mdape']
    rep=pd.read_csv(ROOT/'study/repeated_splits.csv')
    assert len(rep)==50 and (rep.delta_pp>0).sum()==data['n_worse_splits']
    assert np.allclose(rep.pool_mdape-rep.olx_mdape,rep.delta_pp,atol=2e-7)
    assert len(payload["listings"]) == len(csv)
    assert len(payload["districts"]) == csv.district.nunique()
    assert "script src=" not in html and "fetch(" not in html
    for script in ("engine.js","app.js"):
        path = ROOT / "src" / script
        subprocess.run(["node","--check",str(path)],cwd=ROOT,check=True)
        assert path.read_text(encoding="utf-8") in html

    x = matrix(frame).to_numpy()
    expected = np.exp(x @ fit(x, frame.price_usd.to_numpy()))
    fitted = models()['cat'].fit(x, np.log(frame.price_usd.to_numpy()))
    tree_price = np.exp(fitted.predict(x))
    rich = frame.source.eq("OLX")
    examples = [dict(district=r.district, rooms=r.rooms, area=r.area, floor=r.floor,
                     height=r.total_floors, isNew=r.market=="Новостройки",
                     house=r.house_type, repair=r.repairs)
                for r in frame[rich].itertuples()]
    probe = r"""
const assert = require('node:assert/strict');
const {payload,examples} = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const engine = require('./src/engine.js')(payload);
const flat = {district:'Чиланзарский',area:60,rooms:2,floor:4,height:9,
              isNew:false,house:'Кирпичный',repair:'Средний'};
for(const change of [{floor:10},{floor:0},{floor:4.5},{height:41},{height:0},{height:31},
                     {height:40},{height:30,floor:26},{height:4.2},{repair:'x'},{house:'y'},
                     {area:0},{area:301},{area:NaN},{rooms:0},{district:'?'}]) {
    assert.equal(engine.predict({...flat,...change}),null);
    assert.equal(engine.predict({...flat,...change},'cat'),null);
    assert.deepEqual(engine.rank({...flat,...change},'cat'),[]);
}
assert.equal(engine.support({...flat,height:30}).height,1);
assert.equal(engine.support({...flat,height:30}).weak,true);
assert.equal(engine.support({...flat,height:29}).height,0);
assert.equal(engine.support({...flat,height:29}).weak,true);
assert.equal(engine.support({...flat,height:19}).weak,true);
assert.equal(engine.support(flat).same,22);
assert.equal(engine.support(flat).weak,false);
assert.equal(engine.support(flat).height,602);
assert.equal(engine.support({...flat,area:154}).weak,true);
assert.ok(engine.predict({...flat,height:30,floor:25},'cat')>0);
assert.equal(engine.rank(flat,'cat').length,12);
const ranked=engine.rank(flat);
assert.equal(ranked.length,12);
assert.ok(ranked.every((d,i)=>d.price>0 && (!i || d.price<=ranked[i-1].price)));
assert.equal(ranked.reduce((s,d)=>s+d.n,0),payload.listings.length);
const matches = engine.similar(flat);
assert.ok(matches.every(r=>payload.districts[r[0]]===flat.district &&
                          r[1]===flat.rooms && Math.abs(r[2]-flat.area)<=10));
assert.ok(matches.every((r,i)=>!i || Math.abs(r[2]-60)>=Math.abs(matches[i-1][2]-60)));
for(const d of payload.districts){
    for(const rooms of [1,2,3,4,5]){
        for(const area of payload.model.limits[rooms]){
            for(const kind of ['linear','cat']){
                const v=engine.predict({...flat,district:d,rooms,area},kind);
                assert.ok(v>0 && Number.isFinite(v));
            }
        }
    }
}
process.stdout.write(JSON.stringify({estimates:examples.map(s=>engine.predict(s)),
                 cat:examples.map(s=>engine.predict(s,'cat')),defaultCat:engine.predict(flat,'cat'),
                 n:matches.length, price:engine.predict(flat)}));
"""
    result = subprocess.run(["node","-e",probe],cwd=ROOT,check=True,encoding="utf-8",
                            capture_output=True,input=json.dumps(dict(payload=payload,examples=examples)))
    response = json.loads(result.stdout)
    np.testing.assert_allclose(response["estimates"],expected[rich],rtol=1e-9)
    np.testing.assert_allclose(response["cat"],tree_price[rich],rtol=1e-9)
    from holdout.check_new import PROBE
    ref=json.loads((ROOT/'holdout/olx_reference.json').read_text(encoding='utf-8'))
    control=subprocess.run(["node","-e",PROBE],cwd=ROOT,check=True,encoding="utf-8",
                           capture_output=True,input=json.dumps(dict(payload=payload,flats=examples,ref=ref)))
    z=pd.DataFrame(json.loads(control.stdout))
    xr=x[rich.to_numpy()]
    yr=frame.price_usd.to_numpy()[rich]
    np.testing.assert_allclose(z.olx_linear,np.exp(xr @ fit(xr,yr)),rtol=1e-9)
    np.testing.assert_allclose(z.olx_cat,np.exp(models()['cat'].fit(xr,np.log(yr)).predict(xr)),rtol=1e-9)
    np.testing.assert_allclose(z.linear,expected[rich],rtol=1e-9)
    np.testing.assert_allclose(z.cat,tree_price[rich],rtol=1e-9)
    print("Both OLX-only controls and pooled predictors are identical to Python.")
    print("CatBoost, grouped tests and both engines verified. Default CatBoost USD",response['defaultCat'])
    count = (frame.district.eq("Чиланзарский") & frame.rooms.eq(2) & frame.area.between(50,70)).sum()
    assert response["n"] == count
    print(f"JavaScript/Python parity OK on {len(examples)} OLX cases.")
    print(f"Default price in USD {response['price']:.2f}, {count} comparable listings.")


if __name__ == "__main__":
    main()
