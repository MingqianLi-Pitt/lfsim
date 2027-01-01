"""Meter freshness through every kind of change, and locations that don't share weather (also after save/reopen)."""
import os
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
P = "bl_ext.user_default.lfsim."
api = importlib.import_module(P + "agent.api")
meter = importlib.import_module(P + "scene.meter")
sky = importlib.import_module(P + "scene.sky")


def t(ok, *a):
    print("TEST", "ok  " if ok else "FAIL", *a)


def fresh(sc):
    m = api.status()["meters"][0]
    ob = meter.meter_points(sc)[0]
    return m.get("fresh"), ob.get("lfsim_key") == meter.state_key(sc)


api.new_project(location_name="A", person="模特 A", height=1.6, hour=11.0, film="E100")
A = bpy.context.scene
api.set_camera(position={"relative_to": "模特 A", "distance": 4, "height": 1.4}, aim_at="模特 A", focus_on="模特 A")
L = api.add_light(preset="outdoor_300", modifier="softbox_60x90", subject="模特 A", azimuth=-50, distance=1.6)
api.set_time(weather="CLEAR")
api.meter()
f, same = fresh(A)
t(f is True and same, "fresh right after metering; stored key = current key", f, same)
changes = [
    ("power", lambda: api.set_light(L["name"], power_stops=-3.0)),
    ("gel", lambda: api.set_light(L["name"], gel1="CTB_QUARTER")),
    ("light position", lambda: api.move(L["name"], {"relative_to": "模特 A", "distance": 2.2, "angle": -40,
                                                   "angle_from": "camera", "height": 1.8})),
    ("weather", lambda: api.set_time(weather="OVERCAST")),
    ("person position", lambda: api.move("模特 A", {"x": 0.5, "y": 0.3})),
]
for name, change in changes:
    change()
    f0, _ = fresh(A)
    api.meter()
    f1, same = fresh(A)
    t(f0 is False and f1 is True and same, "after changing %s: stale, then fresh after one meter" % name, f0, f1, same)
lux_one = api.status()["meters"][0]["lux"]
api.meter()
t(abs(api.status()["meters"][0]["lux"] - lux_one) < 1e-6, "metering twice gives the same reading (once is enough)")

# two locations: A clear, B overcast
api.set_time(weather="CLEAR")
api.meter()
with bpy.context.temp_override(scene=A):
    bpy.ops.scene.new(type='FULL_COPY')
B = next(s for s in bpy.data.scenes if s != A)
B.name = "B"
bpy.context.window.scene = B
api.set_time(weather="OVERCAST")
api.meter()
lux_B = api.status()["meters"][0]["lux"]


def look(sc):
    bpy.context.window.scene = sc
    sun = next(o for o in sc.objects if o.get("lfsim_role") == "SUN")
    return sc.world, sun, sun.data, sc.compositing_node_group, sc.lfsim_sky.condition


wa, sa, da, ca, conda = look(A)
wb, sb, db, cb, condb = look(B)
t(wa != wb and sa != sb and da != db, "A and B have their own World, sun and sun light", wa.name, wb.name)
t(conda == "CLEAR" and condb == "OVERCAST", "each keeps its weather", conda, condb)
t(abs(sa.data.energy - sb.data.energy) > 0.1, "sun strength differs (clear vs overcast)", round(sa.data.energy, 2),
  round(sb.data.energy, 2))
bpy.context.window.scene = A
api.set_time(weather="CLEAR")          # setting A again does not disturb B
bpy.context.window.scene = B
t(B.lfsim_sky.condition == "OVERCAST" and B.world == wb, "A → B → A leaves B alone")
bpy.context.window.scene = A
api.meter()
lux_A = api.status()["meters"][0]["lux"]
t(lux_A > lux_B * 1.5, "A (clear) reads brighter than B (overcast)", round(lux_A), round(lux_B))
pa = next(o for o in A.objects if o.get("lfsim_role") == "PERSON")
ma = meter.meter_points(A)[0]
from mathutils import Vector
face = pa.matrix_world @ Vector(pa.get("lfsim_face", (0, 0, 1.6)))
t((ma.matrix_world.translation - face).length < 0.6, "A's face meter is at A's person's face",
  round((ma.matrix_world.translation - face).length, 3))

# save and reopen
path = os.path.join(_env.TMP, "isolation.blend")
bpy.ops.wm.save_as_mainfile(filepath=path)
bpy.ops.wm.open_mainfile(filepath=path)
A2, B2 = bpy.data.scenes["A"], bpy.data.scenes["B"]
t(A2.world != B2.world and A2.lfsim_sky.condition == "CLEAR" and B2.lfsim_sky.condition == "OVERCAST",
  "after reopening: separate worlds and weather kept")
bpy.context.window.scene = B2
api.meter()
t(abs(api.status()["meters"][0]["lux"] - lux_B) / lux_B < 0.05, "B reads the same after reopening",
  round(api.status()["meters"][0]["lux"]), round(lux_B))
