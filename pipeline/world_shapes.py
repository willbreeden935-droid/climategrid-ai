"""Simplified country outlines (from Natural Earth via world-atlas 110m), stored inside data.json as GeoJSON."""
import json, os, pycountry
from shapely.geometry import Polygon, MultiPolygon, mapping
topo=json.load(open(os.path.expanduser('~/npm/package/countries-110m.json')))
sc,tr=topo['transform']['scale'],topo['transform']['translate']
arcs=[]
for a in topo['arcs']:
  x=y=0; pts=[]
  for dx,dy in a: x+=dx; y+=dy; pts.append((x*sc[0]+tr[0],y*sc[1]+tr[1]))
  arcs.append(pts)
def ring(r):
  pts=[]
  for i in r:
    seg=arcs[i] if i>=0 else arcs[~i][::-1]; pts+=seg[1:] if pts else seg
  return pts
feats=[]
for g in topo['objects']['countries']['geometries']:
  if g['type'] not in('Polygon','MultiPolygon'): continue
  polys=g['arcs'] if g['type']=='MultiPolygon' else [g['arcs']]
  geom=MultiPolygon([Polygon(ring(p[0]),[ring(h) for h in p[1:]]) for p in polys]).buffer(0).simplify(0.25)
  if geom.is_empty: continue
  from shapely.geometry.polygon import orient
  geom=MultiPolygon([orient(q,-1.0) for q in (geom.geoms if geom.geom_type=='MultiPolygon' else [geom])])   # clockwise exteriors for d3's spherical geometry
  m=mapping(geom)
  def rnd(c):
    return [rnd(x) for x in c] if isinstance(c[0],(list,tuple)) else [round(c[0],2),round(c[1],2)]
  m['coordinates']=rnd(m['coordinates'])
  feats.append({'type':'Feature','id':g.get('id'),'properties':{'name':g['properties'].get('name')},'geometry':m})
json.dump({'type':'FeatureCollection','features':feats},open(os.path.expanduser('~/cg/out/world_shapes.json'),'w'),separators=(',',':'))
print(len(feats),os.path.getsize(os.path.expanduser('~/cg/out/world_shapes.json')))
