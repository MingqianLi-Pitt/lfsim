"""Real ground shape: lawns and paving follow the terrain, paths follow the ground between their nodes,
bridges stay straight, steps have risers, retaining walls stand, tunnels are not on the surface."""
import importlib
import math
import _env
import bpy
from mathutils import Vector

bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
L = "bl_ext.user_default.lfsim."
site = importlib.import_module(L + "scene.site")
osm = importlib.import_module(L + "core.osm")
api = importlib.import_module(L + "agent.api")


def t(ok, msg, *a):
    print("TEST", "ok  " if ok else "FAIL", msg, *a)


api.new_project(title="T", person="模特 A", height=1.6, format="4X5", lens="GEN_210", hour=12.0)
sc = bpy.context.scene
LAT, LON, R = 45.0, -100.0, 120.0
fr = osm.Frame(LAT, LON)
nid = [1000]
els = []


def node(x, y, tags=None):
    nid[0] += 1
    la, lo = fr.latlon(x, y)
    e = {"type": "node", "id": nid[0], "lat": la, "lon": lo}
    if tags:
        e["tags"] = tags
    els.append(e)
    return nid[0]


def way(pts, tags, closed=False, wid=[5000]):
    wid[0] += 1
    ids = [node(x, y) for x, y in pts]
    if closed:
        ids.append(ids[0])
    e = {"type": "way", "id": wid[0], "nodes": ids}
    if tags is not None:
        e["tags"] = tags
    els.append(e)
    return wid[0]


# a valley along y: ground z = 0.01·x² (a lawn bowl 60 m across, 9 m deep at its rim)
lawn = [(-30, -40), (30, -40), (30, 40), (-30, 40)]
w_outer = way(lawn, None, closed=True)
els.append({"type": "relation", "id": 1, "tags": {"type": "multipolygon", "leisure": "park"},
            "members": [{"type": "way", "ref": w_outer, "role": "outer"}]})
way([(40, -20), (60, -20), (60, 0), (40, 0)], {"amenity": "parking"}, closed=True)
way([(-50, 0), (50, 0)], {"highway": "footway"})                          # straight across the valley: 2 nodes
way([(-50, 20), (50, 20)], {"highway": "footway", "bridge": "yes"})       # a footbridge over it
way([(-50, 30), (50, 30)], {"highway": "service", "tunnel": "yes"})       # under it
way([(10, -50), (25, -50)], {"highway": "steps", "width": "2"})
way([(-45, -30), (-45, 30)], {"barrier": "retaining_wall"})
js = {"elements": els}

n = int(2 * R / 1.0) + 1
h = []
for j in range(n):
    y = -R + j * 1.0
    for i in range(n):
        x = -R + i * 1.0
        h.append(0.01 * x * x)
dem = {"step": 1.0, "n": n, "h": h}
stats, terrain = site.build_site(sc, js, LAT, LON, R, None, 20.0, True, dem=dem)
t(stats["surfaces"] == 2 and stats["walls"] == 1, "surfaces (with the multipolygon park) and walls parsed", stats)
t(stats["terrain_source"].startswith("USGS 3DEP 1.0"), "terrain source reported", stats["terrain_source"])
t(not any(o.name == "草坪" for o in sc.objects), "no flat lawn sheet laid over the ground")

ter = next(o for o in sc.objects if o.name in ("地形", "地面 (平)"))
me = ter.data
mats = [m.name for m in me.materials]
t(any("草坪" in m for m in mats) and any("铺地" in m for m in mats), "lawn and paving are the terrain's own faces", mats)
lawn_i = next(i for i, m in enumerate(mats) if "草坪" in m)
zs = [ (ter.matrix_world @ me.vertices[v].co) for p in me.polygons if p.material_index == lawn_i for v in p.vertices]
err = max(abs(v.z - terrain.z(v.x, v.y)) for v in zs)
t(err < 0.05 and max(v.z for v in zs) > 8 and min(v.z for v in zs) < 0.5, "the lawn follows the valley, rim to floor",
  round(err, 3), round(max(v.z for v in zs), 1))

path = next(o for o in sc.objects if o.name == "步道")
pv = [path.matrix_world @ v.co for v in path.data.vertices]


def near(y, xs=(-5, 5)):
    return [v for v in pv if abs(v.y - y) < 2.0 and xs[0] <= v.x <= xs[1]]


mid = near(0.0)
t(mid and max(abs(v.z - terrain.z(v.x, v.y)) for v in mid) < 0.1, "a two-node path still lies on the valley floor",
  [round(v.z, 2) for v in mid[:3]])
br = near(20.0)
t(br and min(v.z for v in br) > 20.0, "the footbridge stays straight over the valley", round(min(v.z for v in br), 1))
t(not near(30.0, (-60, 60)), "the tunnel road is not drawn on the surface")
st = [v for v in pv if -51.05 < v.y < -48.95 and 9 <= v.x <= 26]
levels = sorted({round(v.z, 2) for v in st})
rises = [b - a for a, b in zip(levels, levels[1:])]
t(st and len(levels) > 10 and max(rises) < 0.25, "steps climb in risers of ~16 cm", len(levels), round(max(rises), 3))
wall = next(o for o in sc.objects if o.name == "墙和挡土墙")
wz = [wall.matrix_world @ v.co for v in wall.data.vertices]
top = max(v.z for v in wz)
t(abs(top - (terrain.z(-45.8, 0) + 0.15)) < 0.3 and min(v.z for v in wz) < terrain.z(-44.2, 0),
  "the retaining wall stands from below the low side to above the high side", round(top, 2))
# a person put on the lawn slope stands on it
p = bpy.data.objects[api._obj("模特 A").name]
api.move("模特 A", {"x": 20.0, "y": 10.0})
t(abs(p.matrix_world.translation.z - terrain.z(20.0, 10.0)) < 0.05, "a person on the slope stands on it",
  round(p.matrix_world.translation.z, 2), round(terrain.z(20.0, 10.0), 2))
