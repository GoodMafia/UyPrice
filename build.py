"""Combine the calculator, model and numeric comparables into one offline page."""
from pathlib import Path
import csv, json, base64, html, re, gzip

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
DATA = ROOT / "data"

def read(path):
    return path.read_text(encoding="utf-8-sig")

def pack(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",",":"),allow_nan=False).replace("<","\\u003c")

import numpy as np
import pandas as pd
from study import metrics, SOURCES
def read_json(name):return json.loads(read(DATA/name))
def atlas():
    asset=DATA/'atlas.json.gz'
    if (DATA/'atlas.json').exists():
        raise ValueError('Uncompressed atlas.json is a staging file. Run clip_atlas.py first.')
    content=asset.read_bytes()
    return content,json.loads(gzip.decompress(content))

def listing_links():
    # Only direct public listing URLs previously present in source tables.
    # Strip queries/fragments; no contact fields or invented links.
    from urllib.parse import urlsplit,urlunsplit
    specs=[('OLX_refresh','OLX','refresh/olx_raw.csv',('olx.uz','www.olx.uz'),('/d/obyavlenie/','/d/uk/obyavlenie/')),
      ('OLX_new','OLX','olx_new_raw.csv',('olx.uz','www.olx.uz'),('/d/obyavlenie/','/d/uk/obyavlenie/')),
      ('Qayoda_refresh','Qayoda','refresh/qayoda.csv',('qayoda.uz','www.qayoda.uz'),('/ru/obyavlenie/',)),
      ('Uytoping_refresh','Uytoping','refresh/uytoping_raw.csv',('uytoping.uz','www.uytoping.uz'),('/listing/',))]
    out={}
    for origin,source,file,hosts,prefixes in specs:
        frame=pd.read_csv(DATA/file,dtype={'id':'string'}).dropna(subset=['id','url'])
        for r in frame.itertuples():
            try:
                u=urlsplit(r.url)
                if u.scheme=='https' and u.netloc in hosts and u.path.startswith(prefixes):
                    out.setdefault((source,origin,str(r.id)),urlunsplit((u.scheme,u.netloc,u.path,'','')))
            except ValueError:continue
    return out
def payload():
    study=read_json('report.json')
    simple=read_json('models.json')
    rich=read_json('details.json')
    preds=pd.read_csv(DATA/'predictions.csv').set_index('sample_id')
    def short(s):return s.removesuffix(' район')
    names=[short(s) for s in study['stats']['districts']]
    sets={}
    urls=listing_links();links={}
    for src in SOURCES:
        d=pd.read_csv(DATA/(src.upper()+'.csv'),dtype={'id':'string'}).set_index('sample_id')
        rows=[[names.index(short(r.district)),int(r.rooms),float(r.area),int(r.floor),int(r.total_floors),float(r.price_usd),SOURCES.index(r.source)] for r in d.itertuples()]
        obs=d.price_usd.to_numpy()
        info=dict(used=len(d),zones=d.district.nunique())
        limits={str(n):[float(g.area.min()),float(g.area.max())] for n,g in d.groupby('rooms')}
        sets[src]={'listings':rows,'sampleIds':[int(i) for i in d.index]}
        for r in d.itertuples():
            url=urls.get((r.source,r.origin,str(r.id)))
            if url:links[str(r.Index)]=url
        if src=='Uytoping':
            cached=read_json('refresh/uytoping_v7.json')
            cached['model']['stats']=info
            sets[src]['base']=cached
            continue
        for detailed in ([False,True] if src in rich else [False]):
            mode='extra' if detailed else 'base'
            fields=list(map(short,rich[src]['features'] if detailed else study['features']))
            p=pd.read_csv(DATA/('details_'+src+'.csv')).set_index('sample_id') if detailed else preds
            packset={}
            for tag in ['linear','cat']:
                pred=p.loc[d.index,tag if detailed else src+'_'+tag].to_numpy()
                ratios=obs/pred
                hist,edges=np.histogram(ratios,bins=48,range=(0.42,1.78))
                by_zone={}
                for z in sorted(d.district.unique()):
                    m=(d.district==z).to_numpy()
                    by_zone[short(z)]=metrics(obs[m],pred[m])
                weights=rich[src][tag]['model'] if detailed else simple[src][tag]
                entry=dict(district_metrics=by_zone,score=metrics(obs,pred),hist=hist.tolist(),edges=edges.tolist(),
                           factors=np.quantile(ratios,[.1,.9]).tolist())
                if tag=='linear':
                    entry.update(coef=dict(zip(fields,weights)),stats=info,rate=study['rate'],limits=limits,
                        maxHeight=int(d.total_floors.max()),maxFloor=int(d.floor.max()),detailed=detailed)
                else:entry.update(features=fields,**weights)
                packset['model' if tag=='linear' else 'cat']=entry
            sets[src][mode]=packset
    geo_rows=pd.read_csv(DATA/'geo_predictions.csv')
    ratios=geo_rows.price_usd/geo_rows.location_oof
    location_examples=[[round(r.lat,3),round(r.lon,3),names.index(short(r.district)),int(r.rooms),float(r.area),int(r.floor),int(r.total_floors),float(r.price_usd),int(r.sample_id)] for r in geo_rows.itertuples()]
    return dict(districts=names,sets=sets,study=study,geo=read_json('geo.json'),
                geoRange=np.quantile(ratios,[.1,.9]).tolist(),geoComparables=location_examples,
                freshness=freshness(),links=links)

def freshness():
    """Last successful capture, not posting date or proof of current availability."""
    from datetime import datetime
    result={}
    for source,date,rows in [('OLX','collected_at','rows'),('Uytoping','fetched_at_utc','cards'),('Qayoda','retrieved_utc','cards_parsed')]:
        log=pd.read_csv(DATA/'refresh'/(source.lower()+'_pages.csv'))
        dates=pd.to_datetime(log.loc[log.status.eq('ok') & log[rows].gt(0),date],utc=True,errors='coerce').dropna()
        result[source]=dates.max().isoformat() if len(dates) else None
    result['OSM']=atlas()[1].get('replication_timestamp')
    return result
def main():
    obj=payload()
    link_gz=gzip.compress(pack(obj.pop("links")).encode("utf8"),compresslevel=9,mtime=0)
    css = read(SRC / 'style.css')
    licenses=[read(p) for p in sorted((SRC/"licenses").glob("*"))]
    css=css.replace("@@photo@@","data:image/webp;base64,"+base64.b64encode((SRC/"residence.webp").read_bytes()).decode())
    for font in ("inter","interbold","manrope"):
        font_data=base64.b64encode((SRC/"fonts"/(font+".ttf")).read_bytes()).decode()
        css=css.replace("@@"+font+"@@","data:font/ttf;base64,"+font_data)
        licenses.append(read(SRC/"fonts"/((font if font!="interbold" else "inter")+"-OFL.txt")))
    doc=read(SRC/"index.html")
    atlas_gz,_=atlas()
    parts={"css":css,"engine":read(SRC/"engine.js"),
           "payload":pack(obj),"reportcss":read(SRC/"report-document.css"),
           "app":read(SRC/"app.js").replace("/*GEO_JS*/",read(SRC/"geo.js")+"\n"+read(SRC/"geo-map.js")).replace("/*REPORT_JS*/",read(SRC/"report.js")),"licenses":html.escape("\n\n".join(licenses))}
    for key,value in parts.items():
        assert doc.count("@@"+key+"@@")==1
        doc=doc.replace("@@"+key+"@@",value)
    assert doc.count("@@atlas@@")==1
    assert doc.count("@@links@@")==1
    web=doc.replace("@@atlas@@","").replace("@@links@@","")
    offline=doc.replace("@@atlas@@",base64.b64encode(atlas_gz).decode()).replace("@@links@@",base64.b64encode(link_gz).decode())
    assert not re.search(r"@@[a-z]+@@",web)
    assets=ROOT/"dist"/"assets"
    assets.mkdir(exist_ok=True,parents=True)
    (assets/"atlas.json.gz").write_bytes(atlas_gz)
    (assets/"links.json.gz").write_bytes(link_gz)
    (ROOT/"dist"/"index.html").write_text(web,encoding="utf-8")
    (ROOT/"offline").mkdir(exist_ok=True)
    (ROOT/"offline"/"UyPrice.html").write_text(offline,encoding="utf-8")
    print(f"Web: {len(web.encode())//1024} KiB; lazy atlas: {len(atlas_gz)//1024} KiB; lazy links: {len(link_gz)//1024} KiB; offline: {len(offline.encode())//1024} KiB")

if __name__=="__main__":
    main()
