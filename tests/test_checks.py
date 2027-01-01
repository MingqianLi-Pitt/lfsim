"""Face target, ground collection, physical-scene checks, haze is visual only."""
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
from mathutils import Vector
P = "bl_ext.user_default.lfsim."
api = importlib.import_module(P + "agent.api")
meter = importlib.import_module(P + "scene.meter")
checks = importlib.import_module(P + "scene.checks")
gravity = importlib.import_module(P + "scene.gravity")
colls = importlib.import_module(P + "scene.colls")
refresh = importlib.import_module(P + "scene.refresh")


def t(ok, *a):
    print("TEST", "ok  " if ok else "FAIL", *a)


api.new_project(person="模特 A", height=1.6, hour=15.0)
sc = bpy.context.scene
bpy.ops.mesh.primitive_plane_add(size=60)
ground = bpy.context.active_object
ground.name = "地面"
bpy.ops.object.select_all(action='DESELECT')
api.set_camera(position={"relative_to": "模特 A", "distance": 4, "height": 1.4}, aim_at="模特 A", focus_on="模特 A")
pa = bpy.data.objects["模特 A"]
t(not checks.physical_warnings(sc), "a plain LFSim scene has no trust warnings", checks.physical_warnings(sc))

# face target: an Empty somewhere else (as if she sat down and looked down)
e = bpy.data.objects.new("脸", None)
sc.collection.objects.link(e)
e.location = pa.matrix_world.translation + Vector((0.2, 0.0, 0.9))
api.set_person("模特 A", face_target="脸")
bpy.context.view_layer.update()
t((colls.face_point(pa) - e.location).length < 1e-6, "face point is the target")
api.meter()
mp = meter.meter_points(sc)[0]
t((mp.matrix_world.translation - e.location).length < 0.3, "face meter follows the target",
  round((mp.matrix_world.translation - e.location).length, 3))
cam = api.set_camera(focus_on="模特 A")
t(abs(cam["focus_distance"] - (sc.camera.matrix_world.translation - e.location).length) < 0.3, "focus on the target",
  cam["focus_distance"])
gear = importlib.import_module(P + "scene.gear")
t((gear.subject_point(bpy.context, pa) - e.location).length < 1e-6, "lights aim at the target")
api.set_person("模特 A", face_target="")
t((colls.face_point(pa) - e.location).length > 0.3, "clearing the target goes back to the stored face height")

# ground collection: a roof over her; with a ground collection she lands on the ground
bpy.ops.mesh.primitive_cube_add(size=2, location=(8, 0, 3))
roof = bpy.context.active_object
roof.name = "屋顶"
roof.scale = (2, 2, 0.1)
bpy.ops.object.select_all(action='DESELECT')
dg = bpy.context.evaluated_depsgraph_get()
z_any = gravity.ground_z(sc, dg, 8, 0, 10, set())
gc = bpy.data.collections.new("地面集合")
sc.collection.children.link(gc)
gc.objects.link(ground)
sc.lfsim_ground_coll = gc
z_ground = gravity.ground_z(sc, bpy.context.evaluated_depsgraph_get(), 8, 0, 10, set())
t(z_any is not None and z_any > 2.5 and z_ground is not None and abs(z_ground) < 1e-3,
  "ground collection skips the roof", z_any, z_ground)
sc.lfsim_ground_coll = None

# trust checks
plain_cam = bpy.data.objects.new("普通相机", bpy.data.cameras.new("普通相机"))
sc.collection.objects.link(plain_cam)
real_cam = sc.camera
sc.camera = plain_cam
t(any("普通相机" in w for w in checks.physical_warnings(sc)), "ordinary camera reported")
sc.camera = real_cam
plain_light = bpy.data.objects.new("展示灯", bpy.data.lights.new("展示灯", 'AREA'))
sc.collection.objects.link(plain_light)
t(any("展示灯" in w for w in checks.physical_warnings(sc)), "ordinary light reported")
m = bpy.data.materials.new("发光皮肤")
m.use_nodes = True
b = next(n for n in m.node_tree.nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled')
b.inputs["Emission Strength"].default_value = 0.5
b.inputs["Emission Color"].default_value = (1, 0.8, 0.7, 1)
bpy.ops.mesh.primitive_uv_sphere_add(location=(3, 3, 1))
glow = bpy.context.active_object
glow.name = "发光球"
glow.data.materials.append(m)
t(any("发光球" in w for w in checks.physical_warnings(sc)), "glowing material reported")
twin = bpy.data.objects.new("相机 2", real_cam.data)
sc.collection.objects.link(twin)
t(any("共用" in w for w in checks.physical_warnings(sc)), "cameras sharing data reported")
t(any(c == "测光可信度" for c, _w in checks.collect_warnings(sc)), "listed in the pre-shoot checks and the plan")
for o in (plain_light, glow, twin):
    bpy.data.objects.remove(o)

# haze is visual only: readings don't change
api.meter()
lux0 = api.status()["meters"][0]["lux"]
sc.lfsim_real.haze = True
sc.lfsim_real.visibility_km = 0.5
refresh.exposure(sc)
api.meter()
t(abs(api.status()["meters"][0]["lux"] - lux0) < 1e-6, "outdoor haze doesn't change the reading")
