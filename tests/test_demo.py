import sys, os, json, gzip, math, random
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
S = importlib.import_module("bl_ext.user_default.lfsim.scene.site")
D = importlib.import_module("bl_ext.user_default.lfsim.scene.demo")
lat, lon = D.DEMO["lat"], D.DEMO["lon"]
fr = S.Frame(lat, lon); els = []; nid = [0]
def node(x, y, t=None):
    nid[0] += 1; la, lo = fr.latlon(x, y); e = {"type": "node", "id": nid[0], "lat": la, "lon": lo}
    if t: e["tags"] = t
    els.append(e); return nid[0]
ids = [node(12*math.cos(2*math.pi*k/16), 12*math.sin(2*math.pi*k/16)) for k in range(16)]; ids.append(ids[0])
els.append({"type": "way", "id": 1, "nodes": ids, "tags": {"building": "yes", "name": "Palace of Fine Arts", "height": "30"}})
for k in range(30): node(random.uniform(-200, 200), random.uniform(-200, 200), {"natural": "tree"})
n = 251; dem = {"step": 2.0, "n": n, "h": [3.0 + 0.002*i for i in range(n*n)]}
c = {"lat": lat, "lon": lon, "radius": 250.0, "osm": {"elements": els}, "elev": None, "dem": dem}
os.makedirs(os.path.dirname(D.DATA), exist_ok=True)
with gzip.open(D.DATA, "wt", encoding="utf-8") as fh: json.dump(c, fh)
r = bpy.ops.lfsim.open_demo('EXEC_DEFAULT')
sc = bpy.context.scene
print("TEST open", r, "demo flag", sc.get("lfsim_demo"))
print("TEST objects", len(sc.objects), [o.name for o in sc.objects if o.get("lfsim_role") in ("PERSON", "SET", "LIGHT", "REFLECTOR")])
print("TEST shots", [s.name for s in sc.lfsim_shots], "tz", sc.lfsim_sky.tz_name, "hour %.2f" % sc.lfsim_sky.hour)
P = next(o for o in sc.objects if o.get("lfsim_role") == "PERSON")
print("TEST person", tuple(round(v, 1) for v in P.location), "camera", tuple(round(v, 1) for v in sc.camera.location))
rot = sc.objects.get("圆顶 (近似模型)"); print("TEST rotunda", rot is not None, rot and round(rot.dimensions.z, 1))
os.remove(D.DATA)
