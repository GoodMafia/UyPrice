"""Trim the atlas to the modelled city and a small surrounding margin."""
import json,gzip,numpy as np,shapely
from pathlib import Path
from shapely.geometry import Polygon
from shapely.ops import unary_union
p=Path('data/atlas.json')
d=json.loads(p.read_text());geo=json.loads(Path('data/geo.json').read_text())
shape=unary_union([Polygon(r).buffer(0) for rings in geo['zones'].values() for r in rings]).buffer(.004)
shapely.prepare(shape)
for k in ('roads','buildings','places','addresses','water','green'):
 rows=d[k];xy=[]
 for r in rows:
  if k=='places':x,y=r[1:3]
  elif k=='addresses':x,y=r[:2]
  else:
   c=r[4] if k=='roads' else r[1] if k=='water' else r
   # middle vertex adequate for local roads; retain all nearby buildings.
   i=(len(c)//4)*2;x,y=c[i:i+2]
  xy.append((69+x/1e5,41.1+y/1e5))
 a=np.array(xy)
 mask=shapely.contains_xy(shape,a[:,0],a[:,1]);d[k]=[r for r,ok in zip(rows,mask) if ok]
 print(k,len(rows),'->',len(d[k]),flush=True)
# Keep only the compressed canonical source after successful clipping.
compressed=gzip.compress(json.dumps(d,ensure_ascii=False,separators=(',',':')).encode('utf8'),compresslevel=9,mtime=0)
dest=p.with_suffix('.json.gz')
temporary=dest.with_suffix('.tmp')
temporary.write_bytes(compressed)
temporary.replace(dest)
p.unlink()
