"""Rebuild the UyPrice regression and diagnostics offline. Run from any directory."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
# The input snapshot uses one exchange rate. It is not a live quote.
UZS_PER_USD = 12103.8
BASE = {"district":"Чиланзарский", "repairs":"Средний", "house_type":"Кирпичный"}
GROUP = ["district","rooms","area","floor","total_floors"]
COLUMNS = ["source", "page_id", *GROUP, "price_usd","market","repairs","house_type"]


def prepare():
    original = pd.read_csv(DATA / "olx.csv").assign(source="OLX", page_id=0)
    other = pd.read_csv(DATA / "additional.csv")
    sources = pd.read_csv(DATA / "sources.csv")
    assert not sources.page_id.duplicated().any()
    assert (other.source == other.page_id.map(sources.set_index("page_id").source)).all()
    rows = pd.concat([original, other], ignore_index=True)[COLUMNS]
    rows["district"] = rows.district.str.replace(" район", "", regex=False)
    for c in ["area","price_usd","rooms","floor","total_floors"]:
        rows[c] = pd.to_numeric(rows[c], errors="coerce")
    ok = (
        rows.district.notna() & rows.area.between(20,300)
        & rows.rooms.between(1,8) & rows.total_floors.between(1,30)
        & rows.floor.ge(1) & rows.floor.le(rows.total_floors)
        & rows.price_usd.gt(0) & np.isfinite(rows.price_usd)
    )
    for k in ("rooms", "floor", "total_floors"):
        ok &= rows[k] % 1 == 0
    frame = rows.loc[ok].copy()
    # Keep richer records first. Similarity is only a heuristic, not a property ID.
    for k in ("rooms","floor","total_floors","page_id"):
        frame[k] = frame[k].astype(int)
    frame.area = frame.area.round(2)
    frame.price_usd = frame.price_usd.round(2)
    exact = frame.drop_duplicates(GROUP+["price_usd"])
    seen = {}
    kept = []
    for i, item in exact.iterrows():
        key = tuple(item[k] for k in GROUP)
        prices = seen.setdefault(key, [])
        price = item.price_usd
        if any(max(p,price) / min(p,price) <= 1.02 for p in prices):
            continue
        kept.append(i)
        prices.append(price)
    d = exact.loc[kept].reset_index(drop=True)
    stats = dict(initial=len(original),added=len(other),pages=other.page_id.nunique(),
                 total=len(rows),invalid=int((~ok).sum()),exact=len(frame)-len(exact),
                 close=len(exact)-len(d),used=len(d),sources=d.source.value_counts().to_dict())
    return d, stats


def matrix(d, original_only=False):
    """The reference prediction targets OLX. New sources have their own intercepts.
    Only OLX supplies market, construction and renovation labels.
    """
    cols = {"bias": np.ones(len(d)), "log_area": np.log(d.area),
            "rooms": d.rooms, "first": d.floor == 1,
            "last": (d.floor==d.total_floors) & (d.total_floors>1)}
    if not original_only:
        cols.update(log_height=np.log(d.total_floors), level=d.floor/d.total_floors)
        for source in ("Qayoda", "Uytoping"):
            cols["src:"+source] = d.source.eq(source)
    full = d.source.eq("OLX")
    cols["new"] = full & d.market.eq("Новостройки")
    for key, ref in BASE.items():
        for value in sorted(d[key].dropna().unique()):
            if value != ref:
                matched = d[key].eq(value)
                cols[key+":"+value] = matched if key=="district" else matched & full
    return pd.DataFrame(cols,index=d.index).astype(float)


def fit(x,y):
    return np.linalg.lstsq(x,np.log(y),rcond=None)[0]


def summarize(y,p):
    e = np.abs(y-p)
    return {"n":len(y),"mdape":round(float(100*np.median(e/y)),2),
            "mae":round(float(np.mean(e)),2),"under20":round(float(100*np.mean(e/y<=0.2)),2)}


def train(write=True):
    d,stats=prepare()
    y=d.price_usd.to_numpy()
    rich=d.source.eq("OLX").to_numpy()
    X=matrix(d)
    x=X.to_numpy()
    x0=matrix(d,True).to_numpy()
    groups=d.groupby(GROUP).ngroup().to_numpy()
    # No identical apartment profile appears on both sides of a split.
    pred=np.zeros(len(d))
    restricted=np.zeros(len(d))
    m5=np.zeros(len(d))
    simple=np.zeros(len(d))
    folds=np.zeros(len(d),int)
    for i,(a,b) in enumerate(GroupKFold(n_splits=5).split(x,groups=groups),start=1):
        assert not set(groups[a]) & set(groups[b])
        folds[b]=i
        pred[b]=np.exp(x[b] @ fit(x[a],y[a]))
        a0=a[rich[a]]
        b0=b[rich[b]]
        restricted[b0]=np.exp(x[b0] @ fit(x[a0],y[a0]))
        m5[b0]=np.exp(x0[b0] @ fit(x0[a0],y[a0]))
        simple[b0]=np.median(y[a0]/d.area.to_numpy()[a0])*d.area.to_numpy()[b0]
    assert np.isfinite(pred).all() and np.all(pred>0) and np.all(folds>0)
    # Compare only the same detailed records. The other rows have fewer inputs.
    metrics={"expanded":summarize(y[rich],pred[rich]),"baseline":summarize(y[rich],simple[rich]),
             "restricted":summarize(y[rich],restricted[rich]),
             "previous":summarize(y[rich],m5[rich]),"all":summarize(y,pred)}
    # An empirical scale of historical error, not a guaranteed prediction interval.
    ratio=y[rich]/pred[rich]
    qs=np.quantile(ratio,[.1,.9])
    bins=np.linspace(.35,1.75,41)
    hist=np.histogram(ratio,bins=bins)[0].tolist()
    coef=dict(zip(X.columns,fit(x,y).round(12).tolist()))
    district_metrics = {name:summarize(y[ids],pred[ids]) for name,ids in d.groupby("district").indices.items()}
    out=dict(version=3,prepared="2026-12-17",rate=UZS_PER_USD,stats=stats,metrics=metrics,coef=coef,
             maxHeight=int(d.total_floors.max()),maxFloor=int(d.floor.max()),
             district_metrics=district_metrics,
             factors=qs.round(6).tolist(),hist=hist,edges=bins.round(6).tolist(),
             limits={int(r):list(map(float,[sub.area.min(),sub.area.max()])) for r,sub in d.groupby("rooms")})
    if write:
        (DATA/"model.json").write_text(json.dumps(out,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
        clean=d.copy()
        clean.insert(0,"sample_id",np.arange(1,len(clean)+1))
        clean["district"]=clean.district+" район"
        clean["page_id"]=clean.page_id.replace(0,"")
        clean["source_page"]=d.page_id.map(pd.read_csv(DATA/"sources.csv").set_index("page_id").page_url)
        clean["price_m2"]=(d.price_usd/d.area).round(2)
        clean["first_floor"]=(d.floor == 1).astype(int)
        clean["last_floor"]=((d.floor==d.total_floors) & (d.total_floors>1)).astype(int)
        clean["floor_share"]=(d.floor/d.total_floors).round(6)
        clean["fold"]=folds
        clean.to_csv(DATA/"tashkent_expanded.csv", encoding="utf-8-sig",index=False)
        # Kept out of training data. Each prediction is from the other four folds.
        audit=clean[["sample_id","source","district","fold","price_usd"]].copy()
        audit["oof_usd"]=pred.round(4)
        audit["abs_error_usd"]=np.abs(pred-y).round(4)
        audit["abs_error_pct"]=(100*np.abs(pred-y)/y).round(6)
        for tag,values in [("m5",m5),("olx_only",restricted),("baseline",simple)]:
            audit[tag+"_oof_usd"]=np.where(rich,values.round(4),np.nan)
        audit.to_csv(DATA/"evaluation.csv",encoding="utf-8-sig",index=False)
    return out,d


if __name__=="__main__":
    model,_=train()
    print(json.dumps({k:model[k] for k in ["stats","metrics","factors","coef"]},indent=2,ensure_ascii=False))
