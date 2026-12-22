"""Build a compact Tashkent vector atlas from an OpenStreetMap PBF.
Usage: pip install osmium; python extract_streets.py uz.osm.pbf
Output is derived OSM data under ODbL; keep source attribution.
"""
import osmium,sys,json,collections
from pathlib import Path
from math import floor
# Coordinate space: lon/lat in 1e-5 degrees relative to city origin.
BASE_LON,BASE_LAT=69.0,41.1
BBOX=(69.09,41.14,69.53,41.46)
ROAD={'motorway':0,'trunk':0,'primary':0,'motorway_link':1,'trunk_link':1,'primary_link':1,'secondary':1,'secondary_link':1,'tertiary':2,'tertiary_link':2,'residential':3,'living_street':3,'unclassified':3,'service':4,'pedestrian':4}
def inside(lon,lat):return BBOX[0]<=lon<=BBOX[2] and BBOX[1]<=lat<=BBOX[3]
def q(lon,lat):return [round((lon-BASE_LON)*100000),round((lat-BASE_LAT)*100000)]
def names(tags):
    # names and alternative Russian/Uzbek labels; no private contact data.
    return [tags.get(k,'').strip() for k in ('name','name:ru','name:uz')]
class Atlas(osmium.SimpleHandler):
 def __init__(self):
    super().__init__();self.roads=[];self.buildings=[];self.places=[];self.addresses=[];self.water=[];self.green=[]
 def node(self,n):
    if not n.location.valid():return
    lon,lat=n.location.lon,n.location.lat
    if not inside(lon,lat):return
    self.point(n.tags,lon,lat)
 def point(self,t,lon,lat):
    if t.get('addr:housenumber') and t.get('addr:street'):
        self.addresses.append([*q(lon,lat),t['addr:street'],t['addr:housenumber']])
    n=names(t)
    if not any(n):return
    if t.get('railway') in ('station','halt') or t.get('station')=='subway':typ=0
    elif t.get('shop')=='mall':typ=1
    elif t.get('leisure') in ('park','garden'):typ=2
    elif t.get('place') in ('suburb','quarter','neighbourhood'):typ=3
    elif t.get('amenity') in ('university','hospital','theatre','marketplace','school') or t.get('tourism') in ('attraction','museum') or t.get('historic')=='monument':typ=4
    else:return
    self.places.append([typ,*q(lon,lat),*n])
 def way(self,w):
    t=w.tags
    road=ROAD.get(t.get('highway'))
    building=t.get('building') not in (None,'no')
    water=t.get('waterway') in ('river','canal','stream') or t.get('natural')=='water'
    green=t.get('leisure') in ('park','garden','recreation_ground')
    interesting=road is not None or building or water or green or t.get('addr:housenumber') or t.get('shop')=='mall' or t.get('amenity') in ('university','hospital','theatre','marketplace','school')
    if not interesting:return
    try:
        pts=[(n.lon,n.lat) for n in w.nodes if n.location.valid()]
    except Exception:return
    if len(pts)<2 or not any(inside(*p) for p in pts):return
    # Flatten and quantize; remove successive duplicate vertices.
    coords=[]
    for lon,lat in pts:
        xy=q(lon,lat)
        if len(coords)<2 or coords[-2:]!=xy:coords.extend(xy)
    if len(coords)<4:return
    if road is not None:
        ns=names(t)
        self.roads.append([road,*ns,coords])
    if building and len(coords)>=8 and pts[0]==pts[-1]:
        self.buildings.append(coords)
    if water:self.water.append([int(pts[0]==pts[-1]),coords])
    if green and pts[0]==pts[-1]:self.green.append(coords)
    if pts[0]==pts[-1]:
        lon=sum(p[0] for p in pts[:-1])/(len(pts)-1);lat=sum(p[1] for p in pts[:-1])/(len(pts)-1)
        if inside(lon,lat):self.point(t,lon,lat)
h=Atlas();h.apply_file(sys.argv[1],locations=True,idx='flex_mem')
output={k:getattr(h,k) for k in ('roads','buildings','places','addresses','water','green')}
for k,v in output.items():print(k,len(v),flush=True)
# Source timestamp from file header if available.
reader=osmium.io.Reader(sys.argv[1]);header=reader.header();reader.close()
output['source']='OpenStreetMap contributors; ODbL 1.0'
output['replication_timestamp']=header.get('osmosis_replication_timestamp')
Path('data/atlas.json').write_text(json.dumps(output,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print('bytes',Path('data/atlas.json').stat().st_size,flush=True)
