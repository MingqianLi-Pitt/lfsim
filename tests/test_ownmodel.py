"""A person's own model: attach at her height and place, face point on the skin, automatic skeleton
through the rigging runner (a stand-in tool here), face following the head bone."""
import importlib
import math
import os
import sys
import tempfile
import time
import _env
import bpy
from mathutils import Vector

bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
L = "bl_ext.user_default.lfsim."
api = importlib.import_module(L + "agent.api")
autorig = importlib.import_module(L + "scene.autorig")
own = importlib.import_module(L + "scene.ownmodel")
colls = importlib.import_module(L + "scene.colls")


def t(ok, msg, *a):
    print("TEST", "ok  " if ok else "FAIL", msg, *a)


api.new_project(title="T", person="模特 A", height=1.6, format="4X5", lens="GEN_210", hour=16.0)
sc = bpy.context.scene

# a crude figure 17 units tall, nose pointing to -Y (as glTF files do), saved as .glb
tmp = tempfile.mkdtemp()
src = os.path.join(tmp, "figure.glb")
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
body = bpy.context.active_object
body.scale = (4, 2.5, 14)
body.location = (0, 0, 7)
bpy.ops.mesh.primitive_uv_sphere_add(radius=1.5, location=(0, 0, 15.5))
head = bpy.context.active_object
bpy.ops.mesh.primitive_cube_add(size=0.6, location=(0, -1.6, 15.6))      # the nose, towards -Y
nose = bpy.context.active_object
for o in (body, head, nose):
    o.select_set(True)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
bpy.ops.export_scene.gltf(filepath=src, export_format='GLB', use_selection=True)
for o in (body, head, nose):
    bpy.data.objects.remove(o, do_unlink=True)

person = bpy.data.objects[api._obj("模特 A").name]
person.location = (2.0, 1.0, 0.0)
person.rotation_euler = (0, 0, math.radians(90))          # she faces -X (her local +Y)
bpy.context.view_layer.update()
r = api.use_own_model(src, name="模特 A", facing="NEG_Y")
root = own.model_root(person)
meshes = own.model_meshes(root)
bpy.context.view_layer.update()
lo, hi = own._world_bounds(meshes)
t(root is not None and abs((hi.z - lo.z) - 1.6) < 0.02, "model scaled to her height", hi.z - lo.z)
t(abs(lo.z - 0.0) < 0.02, "feet on the ground", lo.z)
c = (lo + hi) / 2
t(abs(c.x - 2.0) < 0.1 and abs(c.y - 1.0) < 0.1, "standing where she is", tuple(round(v, 2) for v in c))
# the nose must now point where she faces (-X in the world)
nose_w = min(meshes, key=lambda m: m.dimensions.length * m.matrix_world.to_scale().length)
nc = sum((nose_w.matrix_world @ v.co for v in nose_w.data.vertices), Vector()) / len(nose_w.data.vertices)
t(nc.x < c.x - 0.1, "model turned to face her way", round(nc.x, 2), round(c.x, 2))
fp = colls.face_point(person)
t(abs(fp.z - (0.935 * 1.6 - 0.03 * 1.6 / 1.7)) < 0.05 and fp.x < c.x - 0.05, "face point on the skin at eye level, in front",
  tuple(round(v, 3) for v in fp))
t(not person.visible_camera and person.display_type == 'WIRE', "mannequin hidden from the camera")

# rigging: not set up yet -> clear message
ok, why = autorig.check(autorig.prefs())
t(not ok and why, "without a tool set, rigging says what to do", why)

# the stand-in tool through a custom command
p = autorig.prefs()
p.rig_engine = "CUSTOM"
p.rig_folder = os.path.dirname(os.path.abspath(__file__))
p.rig_python = sys.executable
p.rig_command = "{python} fake_rig.py --input {input} --output {output}"
t(autorig.check(p)[0], "custom tool accepted")


def wait(name, secs=120):
    end = time.time() + secs
    while time.time() < end:
        autorig._poll()
        st = autorig.status(name)
        if st["state"] != "running":
            return st
        time.sleep(0.5)
    return autorig.status(name)


api.auto_rig("模特 A")
st = wait(person.name)
t(st["state"] == "done", "rigging finished and came back", st)
arm = own.model_armature(own.model_root(person))
t(arm is not None and len(arm.data.bones) == 4, "the model has the skeleton", arm and len(arm.data.bones))
mk = person.lfsim_face_target
t(mk is not None and mk.parent == arm and mk.parent_type == 'BONE' and mk.parent_bone == "bone_3",
  "face point rides on the head bone (found without a name)", mk and (mk.parent_type, mk.parent_bone))
fp1 = colls.face_point(person)
t((fp1 - fp).length < 0.03, "face point unchanged by rigging", (fp1 - fp).length)
lo2, hi2 = own._world_bounds(own.model_meshes(own.model_root(person)))
t(abs((hi2.z - lo2.z) - 1.6) < 0.03 and abs(lo2.z) < 0.03, "rigged model keeps height and footing", hi2.z - lo2.z, lo2.z)
# pose: bow the head; the face point follows
pb = arm.pose.bones["bone_3"]
pb.rotation_mode = 'XYZ'
pb.rotation_euler = (math.radians(40), 0, 0)
bpy.context.view_layer.update()
fp2 = colls.face_point(person)
t((fp2 - fp1).length > 0.03, "face point follows a head pose", (fp2 - fp1).length)

# a failing tool reports its log
p.rig_command = "{python} fake_rig.py --input {input} --output {output} --fail"
api.auto_rig("模特 A")
st = wait(person.name)
t(st["state"] == "failed" and "GPU" in st.get("log", ""), "a failing tool shows its last lines", st)
s = api.rig_status("模特 A")
t(s["state"] == "failed", "rig_status for the AI", s["state"])
