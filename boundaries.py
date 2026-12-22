"""Optional extract. pip install osmium==4.4.0 shapely. Run with the same regional OSM file as landmarks.py."""
import osmium,sys,json,shapely
wkb=osmium.geom.WKBFactory()
def areas(file):
    for a in osmium.FileProcessor(file).with_locations().with_areas().with_filter(osmium.filter.EntityFilter(osmium.osm.AREA)).with_filter(osmium.filter.TagFilter(('boundary','administrative'))):
        name=a.tags.get('name:ru') or a.tags.get('name')
        if not name:continue
        try:g=shapely.from_wkb(wkb.create_multipolygon(a))
        except Exception:continue
        if .0003<g.area<.022 and 69.07<g.centroid.x<69.48 and 41.17<g.centroid.y<41.43:
            yield name,dict(osm=a.orig_id(),parts=[[[round(x,5),round(y,5)] for x,y in poly.exterior.coords] for poly in shapely.get_parts(g.simplify(.00018))])
if __name__=='__main__':
    with open(sys.argv[2],'x',encoding='utf8') as f:json.dump(dict(areas(sys.argv[1])),f,ensure_ascii=False)
