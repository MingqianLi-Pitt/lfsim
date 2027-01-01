"""Real locations as Gaussian splats: import, level on the floor, scale and turn, backdrop brightness,
4D sequences, the reflecting floor, kept out of metering, flagged by the trust check."""
import importlib
import math
import os
import random
import struct
import tempfile
import _env
import bpy
from mathutils import Vector

bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
L = "bl_ext.user_default.lfsim."
api = importlib.import_module(L + "agent.api")
sp = importlib.import_module(L + "scene.splatsite")
checks = importlib.import_module(L + "scene.checks")


def t(ok, msg, *a):
    print("TEST", "ok  " if ok else "FAIL", msg, *a)


C0 = 0.28209479177387814
PROPS = ["x", "y", "z", "nx", "ny", "nz", "f_dc_0", "f_dc_1", "f_dc_2", "opacity",
         "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3"]


def write_capture(path, grey=0.5, seed=1):
    """A floor 4×4 with a wall, in a Y-down frame like COLMAP, tilted 12° and 3 units across
    (captures have no true size)."""
    rnd = random.Random(seed)
    pts = []
    for _i in range(5000):
        pts.append((rnd.uniform(-2, 2), 0.0 + rnd.gauss(0, 0.004), rnd.uniform(-2, 2), grey))
    for _i in range(2500):
        pts.append((rnd.uniform(-2, 2), -rnd.uniform(0, 2.5), 2.0, 0.8))   # wall, "up" is -Y
    a = math.radians(12)
    out = []
    for x, y, z, g in pts:
        y2, z2 = y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a)
        out.append((0.75 * x + 5, 0.75 * y2 - 1, 0.75 * z2 + 2, g))
    with open(path, "wb") as f:
        f.write(("ply\nformat binary_little_endian 1.0\nelement vertex %d\n" % len(out) +
                 "".join("property float %s\n" % p for p in PROPS) + "end_header\n").encode())
        for x, y, z, g in out:
            v = [x, y, z, 0, 0, 0, (g - 0.5) / C0, (g - 0.5) / C0, (g - 0.5) / C0, 4.0,
                 math.log(0.02), math.log(0.02), math.log(0.002), 1, 0, 0, 0]
            f.write(struct.pack("<%df" % len(v), *v))


api.new_project(title="T", person="模特 A", height=1.6, format="4X5", lens="GEN_210", hour=16.0)
sc = bpy.context.scene
d = tempfile.mkdtemp()
write_capture(os.path.join(d, "yard_0001.ply"), 0.45, 1)
write_capture(os.path.join(d, "yard_0002.ply"), 0.70, 2)
r = api.import_splat(os.path.join(d, "yard_0001.ply"), x=0.0, y=3.0, z=0.0)
ob = bpy.data.objects[r["name"]]
t(r["frames"] == 2 and r["planes_found"] >= 2, "imported; the numbered file is seen as a 4D sequence", r)


def floor_spread(o):
    import numpy as np
    P = sp._positions(o, 20000)
    mw = np.array(o.matrix_world)
    W = P @ mw[:3, :3].T + mw[:3, 3]
    low = W[W[:, 2] < np.percentile(W[:, 2], 55)]
    return float(np.median(low[:, 2])), float(np.std(low[:, 2])), W


z, s, W = floor_spread(ob)
t(abs(z) < 0.02 and s < 0.02, "levelled: the floor is flat at the anchor height", round(z, 4), round(s, 4))
t(W[:, 2].max() > 1.0, "and the wall stands up, not down", round(float(W[:, 2].max()), 2))
api.set_splat(r["name"], scale=2.0)
z2, s2, W2 = floor_spread(ob)
t(abs(z2) < 0.02 and abs(float(W2[:, 2].max()) / float(W[:, 2].max()) - 2.0) < 0.05, "scale about the floor",
  round(float(W2[:, 2].max()), 2))
api.set_splat(r["name"], turn_deg=90, x=1.0, y=2.0, z=0.5)
z3, _s, _W = floor_spread(ob)
t(abs(z3 - 0.5) < 0.02, "moved and turned; floor at the new height", round(z3, 3))
api.set_splat(r["name"], flip=True)
t(float(floor_spread(ob)[2][:, 2].min()) < -1.0, "flip turns it over")
api.set_splat(r["name"], flip=False)

# brightness: only the look, exactly back at 0
a = ob.data.attributes["radiance:base"]
v0 = [a.data[i].vector[0] for i in range(5)]
api.set_splat(r["name"], brightness_stops=1.0)
col = 0.5 + C0 * ob.data.attributes["radiance:base"].data[0].vector[0]
t(abs(col - 2 * (0.5 + C0 * v0[0])) < 1e-4, "one stop brighter doubles the colour", round(col, 4))
api.set_splat(r["name"], brightness_stops=0.0)
v1 = [ob.data.attributes["radiance:base"].data[i].vector[0] for i in range(5)]
t(max(abs(p - q) for p, q in zip(v0, v1)) < 1e-6, "and comes back exactly")

# 4D: next frame swaps the data, placement and brightness stay
m_before = ob.matrix_world.copy()
api.set_splat(r["name"], brightness_stops=0.5)
api.set_splat(r["name"], frame=1)
g = 0.5 + C0 * ob.data.attributes["radiance:base"].data[0].vector[0]
t(ob.get("lfsim_splat_shown", "").endswith("yard_0002.ply") and max(abs(a - b) for r1, r2 in zip(ob.matrix_world, m_before) for a, b in zip(r1, r2)) < 1e-5
  and abs(g - 0.70 * 2 ** 0.5) < 0.02, "4D frame 2 shown in the same place, same brightness", round(g, 3),
  ob.get("lfsim_splat_shown"), (ob.matrix_world.translation - m_before.translation).length)

# metering ignores it
api.set_splat(r["name"], brightness_stops=4.0)
m1 = api.meter()["meters"][0]["lux"]
ob.hide_render = True
m2 = api.meter()["meters"][0]["lux"]
ob.hide_render = False
t(abs(m1 / m2 - 1) < 0.02, "a bright splat does not change the meter", m1, m2)
t(not ob.hide_render, "splat visible again after metering")
w = checks.physical_warnings(sc)
t(any("泼溅" in x for x in w), "trust check names it", w)
# the reflecting floor
r2 = api.set_splat(r["name"], floor=True, floor_reflectance=0.3)
fl = bpy.data.objects.get(r["name"] + " · 地面")
t(fl is not None and not fl.visible_camera and abs(fl.matrix_world.translation.z + fl.data.vertices[0].co.z - 0.5) < 0.02,
  "floor added at the splat floor, hidden from the camera")
m3 = api.meter()["meters"][0]["lux"]
t(m3 > m2 * 1.01, "and it bounces light to the meter", m2, m3)
t(not any("加一块会反光的地面" in x for x in checks.physical_warnings(sc)), "trust check no longer asks for a floor")
# not a splat
try:
    api.import_splat(os.path.join(d, "nope.ply"))
    t(False, "missing file refused")
except api.Error:
    t(True, "missing file refused")
st = api.status()
t(st["splat_locations"] and st["splat_locations"][0]["frames"] == 2, "status lists the splat location")
