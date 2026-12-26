"""Several locations and copied scenes: own compositor, own camera, names after a copy, renders don't mix;
a sitting person keeps its height."""
import os
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
from mathutils import Vector
api = importlib.import_module("bl_ext.user_default.lfsim.agent.api")
lfcam = importlib.import_module("bl_ext.user_default.lfsim.scene.camera")
film = importlib.import_module("bl_ext.user_default.lfsim.scene.film")
refresh = importlib.import_module("bl_ext.user_default.lfsim.scene.refresh")
meter = importlib.import_module("bl_ext.user_default.lfsim.scene.meter")
gravity = importlib.import_module("bl_ext.user_default.lfsim.scene.gravity")


def t(ok, *a):
    print("TEST", "ok  " if ok else "FAIL", *a)


def rl_scene(sc):
    nt = sc.compositing_node_group
    return next((n.scene for n in nt.nodes if n.bl_idname == 'CompositorNodeRLayers'), None) if nt else None


api.new_project(title="T", location_name="地点 A", person="模特 A", height=1.6, hour=15.0, film="PORTRA400")
A = bpy.context.scene
api.set_camera(position={"relative_to": "模特 A", "distance": 4, "height": 1.4}, aim_at="模特 A", focus_on="模特 A")
A.lfsim_film.enabled = True
refresh.exposure(A)

# LFSim's own new location, other film
bpy.ops.lfsim.new_location(name="地点 B")
B = bpy.data.scenes["地点 B"]
bpy.context.window.scene = B if bpy.context.window else B
B.lfsim_exp.film = "EKTAR100"
B.lfsim_film.enabled = True
refresh.exposure(B)
ga, gb = A.compositing_node_group, B.compositing_node_group
t(ga is not None and gb is not None and ga != gb, "each location has its own film group", ga and ga.name, gb and gb.name)
t(rl_scene(A) == A and rl_scene(B) == B, "each group renders its own scene")
ba = tuple(ga.nodes["BALANCE"].inputs[1].default_value)
bb = tuple(gb.nodes["BALANCE"].inputs[1].default_value)
t(ba != bb, "film and exposure values are per location", [round(x, 4) for x in ba][:3], [round(x, 4) for x in bb][:3])

# Blender's own full copy of A
if bpy.context.window:
    bpy.context.window.scene = A
with bpy.context.temp_override(scene=A):
    bpy.ops.scene.new(type='FULL_COPY')
C = next(s for s in bpy.data.scenes if s not in (A, B))
refresh.exposure(C)
t(C.compositing_node_group not in (ga, gb) and rl_scene(C) == C, "a copied scene gets its own group",
  C.compositing_node_group.name, rl_scene(C) and rl_scene(C).name)
t(rl_scene(A) == A, "the original still renders itself")

# shader text renamed by an import
txt = A.camera.data.custom_shader
txt.name = "lfsim_view_camera.osl.001"
t(lfcam.is_lfsim(A.camera.data) and lfcam.is_lfsim(C.camera.data), "camera recognised with a renamed shader", txt.name)
txt.name = lfcam.SHADER_TEXT_NAME

# names after the copy: face meter follows this scene's person
pc = next(o for o in C.objects if o.get("lfsim_role") == "PERSON")
mc = next(o for o in C.objects if o.name.startswith("测光点"))
t(pc.name != "模特 A", "copied person renamed", pc.name, mc.name)
pc.location.x += 3.0
bpy.context.view_layer.update() if bpy.context.scene == C else None
meter.sync_person_meters(C)
face = (pc.matrix_world @ Vector(pc.get("lfsim_face", (0, 0, 1.6))))
t((mc.matrix_world.translation - face).length < 0.6, "copied face meter follows the copied person",
  round((mc.matrix_world.translation - face).length, 3))

# a shot saved in A, restored in the copy, moves the copy's own camera
if bpy.context.window:
    bpy.context.window.scene = A
api.save_shot("S1")
# copy again so C2 carries the shot list
with bpy.context.temp_override(scene=A):
    bpy.ops.scene.new(type='FULL_COPY')
C2 = [s for s in bpy.data.scenes if s not in (A, B, C)][0]
cam2 = C2.camera
cam2.location.x += 5.0
shots = importlib.import_module("bl_ext.user_default.lfsim.scene.shots")
import json
d = C2.lfsim_shots[0]
data = json.loads(d.data) if hasattr(d, "data") else None
if data is not None:
    shots.restore(C2, data)
    t(abs(cam2.location.x - A.camera.location.x) < 1e-3 and C2.camera == cam2, "shot restores the copy's own camera",
      round(cam2.location.x, 3), round(A.camera.location.x, 3))
else:
    t(False, "shot data field", [p.identifier for p in d.bl_rna.properties])

# two locations rendered in a row are different pictures
outs = []
for sc in (A, B):
    if bpy.context.window:
        bpy.context.window.scene = sc
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 64, 48, 100
    sc.cycles.samples = 4
    p = os.path.join(_env.TMP, "ms_%s.png" % len(outs))
    sc.render.filepath = p
    bpy.ops.render.render(write_still=True, scene=sc.name)
    img = bpy.data.images.load(p)
    outs.append(list(img.pixels))
t(outs[0] != outs[1], "location A and B render differently")

# sitting person keeps height when moved
if bpy.context.window:
    bpy.context.window.scene = A
pa = next(o for o in A.objects if o.get("lfsim_role") == "PERSON" and o.name == "模特 A")
bpy.ops.mesh.primitive_plane_add(size=50, location=(0, 0, 0))      # a ground to land on
bpy.ops.object.select_all(action='DESELECT')
dg = bpy.context.evaluated_depsgraph_get()
t(gravity.ground_z(A, dg, pa.location.x, pa.location.y, 2.0, gravity._skip_set([pa])) is not None, "test ground found")
gravity.settle(A, dg, moving=True)
pa.lfsim_hold_height = True
pa.location.z = 0.45
gravity.settle(A, dg, moving=False)          # placed at a height: remembered
pa.location.x += 1.0
gravity.settle(A, bpy.context.evaluated_depsgraph_get(), moving=True)
t(abs(pa.location.z - 0.45) < 0.02, "hold height: stays 0.45 m up when moved", round(pa.location.z, 3))
pa.lfsim_hold_height = False
pa.location.x += 1.0
gravity.settle(A, bpy.context.evaluated_depsgraph_get(), moving=True)
t(abs(pa.location.z) < 0.02, "without it the person lands on the ground", round(pa.location.z, 3))
