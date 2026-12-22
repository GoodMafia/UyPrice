"""Optional. Regenerate the reference subset using 'pip install osmium==4.4.0'.
Usage: python landmarks.py uzbekistan-latest.osm.pbf new.csv
OSM database © OpenStreetMap contributors, ODbL 1.0.
"""
import sys,csv,osmium
from pathlib import Path
def extract(filename):
    fs=osmium.FileProcessor(filename).with_locations().with_areas()
    fs=fs.with_filter(osmium.filter.TagFilter(('railway','station'),('shop','mall'),('leisure','park'),('station','subway')))
    for o in fs:
        t=o.tags
        name=t.get('name:ru') or t.get('name') or t.get('name:uz')
        if not name: continue
        if t.get('station')=='subway' or (t.get('railway')=='station' and t.get('subway')=='yes'):k='metro'
        elif t.get('shop')=='mall':k='mall'
        elif t.get('leisure')=='park':k='park'
        else:continue
        if o.is_node():
            lat,lon=o.location.lat,o.location.lon
            ref='node/'+str(o.id)
        elif o.is_area():
            ref=('way/' if o.from_way() else 'relation/')+str(o.orig_id())
            coords=[(p.lat,p.lon) for r in o.outer_rings() for p in r if p.location.valid()]
            if not coords:continue
            lat,lon=[(min(v)+max(v))/2 for v in zip(*coords)]
        else:continue
        if 41.15<=lat<=41.46 and 69.05<=lon<=69.50:
            yield k,name,round(lat,6),round(lon,6),ref
if __name__=='__main__':
    rows=sorted(extract(sys.argv[1]))
    with Path(sys.argv[2]).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['kind','name','lat','lon','osm']);w.writerows(rows)
