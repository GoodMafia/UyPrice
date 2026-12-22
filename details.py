"""Extra OLX attributes, fit on OLX or the deduplicated union. Run after study.py."""
import json
import numpy as np
import pandas as pd
from study import read,write,dump,fit_predict,metrics,matrix,DATA,eligible
def extended(d,zones):
    m=matrix(d,zones)
    m['new']=d.market.isin(['Новостройки','От застройщика']).astype(int)
    m['missing_market']=d.market.isna().astype(int)
    for key,baseline in [('repairs','Средний'),('house_type','Кирпичный')]:
        s=d[key].fillna('не указан')
        for value in sorted(set(s)-{baseline}):m[key+':'+value]=(s==value).astype(int)
    return m.astype(float)

def run():
    zones=json.loads((DATA/'report.json').read_text(encoding='utf8'))['stats']['districts']
    result={}
    for src in ['OLX','MIXED']:
        d=read(src+'.csv')
        fitting=eligible(d)
        m=extended(d,zones)
        X=m.to_numpy()
        y=d.price_usd.to_numpy()
        oof=d[['sample_id','fold','price_usd']].copy()
        out={'features':list(m)}
        for tag in ['linear','cat']:
            pred=np.empty(len(d))
            for k in range(1,6):
                held=(d.fold==k).to_numpy()
                assert set(d.group_id[held]).isdisjoint(d.group_id[~held])
                tr=fitting & ~held
                pred[held],_=fit_predict(tag,X[tr],y[tr],X[held])
            full,weights=fit_predict(tag,X[fitting],y[fitting],X,True)
            oof[tag]=pred
            oof[tag+'_full']=full
            out[tag]=dict(model=weights,score=metrics(y,pred))
            print(src,tag,out[tag]['score'])
        write(oof,'details_'+src+'.csv')
        result[src]=out
    dump(result,'details.json')
if __name__=='__main__':run()
