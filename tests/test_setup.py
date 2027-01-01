"""Lighting-setup picture: framing, cutaway, feet checks, JSON, and the scene exactly as before."""
import json
import math
import os
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
import numpy as np
P = "bl_ext.user_default.lfsim."
api = importlib.import_module(P + "agent.api")
setup = importlib.import_module(P + "export.setup")


def t(ok, *a):
    print("TEST", "ok  " if ok else "FAIL", *a)


api.new_project(person="模特 A", height=1.6, hour=15.0, film="PORTRA400")
sc = bpy.context.scene
bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, 0))          # a platform: its edge is 6 m out
ground = bpy.context.active_object
ground.name = "平台"
for i in range(10):                                                     # a colonnade around the set
    a = 2 * math.pi * i / 10
    bpy.ops.mesh.primitive_cylinder_add(radius=0.35, depth=6, location=(4.2 * math.cos(a), 4.2 * math.sin(a), 3))
    bpy.context.active_object.name = "柱子 %d" % i
bpy.ops.object.select_all(action='DESELECT')
api.set_camera(position={"relative_to": "模特 A", "distance": 3.5, "height": 1.4}, aim_at="模特 A", focus_on="模特 A")
L1 = api.add_light(preset="outdoor_300", modifier="para_90", subject="模特 A", azimuth=-45, distance=2.0)
L2 = api.add_light(preset="outdoor_300", modifier="softbox_60x90", subject="模特 A", azimuth=60, distance=2.0)
api.move(L2["name"], {"x": 6.4, "y": 0.0, "height": 1.8})             # over the platform edge
api.add_reflector(subject="模特 A")
api.meter(set_exposure_to_suggestion=True)
sc.cycles.samples = 16


def state():
    return {
        "camera": sc.camera.name, "res": (sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage),
        "path": sc.render.filepath, "comp": sc.compositing_node_group.name if sc.compositing_node_group else None,
        "use_comp": sc.render.use_compositing, "samples": sc.cycles.samples,
        "objects": sorted((o.name, o.hide_render, o.visible_camera) for o in bpy.data.objects),
        "fresh": api.status()["meters"][0]["fresh"],
    }


def photo(tag):
    r = api.render(look="PHOTO", long_side=96, file_name="setup_before_after_%s.png" % tag)
    img = bpy.data.images.load(r["path"])
    return np.array(img.pixels[:])


before = state()
px0 = photo("0")
before = state()
res = api.render_setup(long_side=480, file_name="setup_test.png")
t(os.path.exists(res["png"]) and os.path.exists(res["json"]), "picture and JSON written", res["png"])
t("平台" not in res["hidden_for_view"], "the ground the set stands on stays", res["hidden_for_view"])
t(any("下面是空的" in w or "悬空" in w for w in res["warnings"]), "stand over the platform edge reported", res["warnings"])
lay = json.load(open(res["json"], encoding="utf-8"))["layout"]
t(len(lay["lights"]) == 2 and lay["camera"]["height_m"] and abs(lay["camera"]["distance_to_face_m"] - 3.5) < 0.6,
  "layout: lights, camera height and distance", lay["camera"])
after = state()
t(before == after, "scene exactly as before (camera, render settings, visibility, meter)",
  [k for k in before if before[k] != after[k]])
t(not any(o.get("lfsim_setup_temp") for o in bpy.data.objects), "no temporary objects left")
px1 = photo("1")
t(np.array_equal(px0, px1), "preview identical before and after")
img = bpy.data.images.load(res["png"])
a = np.array(img.pixels[:]).reshape(img.size[1], img.size[0], 4)[:, :, :3]
t(a.std() > 0.02, "the setup picture is not blank", round(float(a.std()), 3))
# a wall behind her: seen from behind it must be cut away (for the observer only)
cam_dir = (sc.camera.matrix_world.translation - bpy.data.objects["模特 A"].matrix_world.translation).normalized()
behind = bpy.data.objects["模特 A"].matrix_world.translation - cam_dir * 2.5
bpy.ops.mesh.primitive_cube_add(location=(behind.x, behind.y, 4.0))
wall = bpy.context.active_object
wall.name = "墙"
wall.scale = (6.0, 0.15, 4.0) if abs(cam_dir.y) > abs(cam_dir.x) else (0.15, 6.0, 4.0)
bpy.ops.object.select_all(action='DESELECT')
before = state()
res2 = api.render_setup(long_side=240, view="BACK", file_name="setup_back.png")
t("墙" in res2["hidden_for_view"], "wall behind the subject cut away when seen from behind", res2["hidden_for_view"])
t(wall.visible_camera and not wall.hide_render and state() == before, "wall visible again afterwards")
# several views at once; a failure inside still restores
out = api.render_setup(long_side=200, scenes=[sc.name], view="TOP")
t(len(out["results"]) == 1 and os.path.exists(out["results"][0]["png"]), "batch by scene")
orig = setup._layout
setup._layout = lambda *a: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    api.render_setup(long_side=120)
except Exception:
    pass
setup._layout = orig
t(state() == before, "restored after a failure")
