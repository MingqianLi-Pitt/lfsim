import sys
import _env
import bpy, bmesh
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="X", body="4X5", lens="KEEP", person="P", height=1.6)
sc = bpy.context.scene
from bl_ext.user_default.lfsim.scene import gravity
# a 10% slope as the ground, and a 0.5 m box
me = bpy.data.meshes.new("g"); bm = bmesh.new()
for v in ((-50,-50,-5),(50,-50,5),(50,50,5),(-50,50,-5)): bm.verts.new(v)
bm.faces.new(bm.verts); bm.to_mesh(me)
g = bpy.data.objects.new("ground", me); g["lfsim_role"]="SITE_GROUND"; sc.collection.objects.link(g)
bpy.ops.mesh.primitive_cube_add(size=1, location=(10, 0, 1.0 + 0.5))   # box top at z=2 (ground at x=10 is 1)
for o in sc.objects: o.select_set(False)
vl = bpy.context.view_layer
P = sc.objects["P"]
def up():
    vl.update(); vl.update()
up()
P.location = (5, 0, 3.0); up()
print("TEST person on slope x=5 z=%.3f (want 0.5)" % P.location.z)
P.location.x = 10; up()
print("TEST person onto box z=%.3f (want 2.0)" % P.location.z)
P.location.z = 3.0; up()
print("TEST person dropped onto box z=%.3f (want 2.0)" % P.location.z)
P.location.x = 20; up()
print("TEST person off box z=%.3f (want 2.0)" % P.location.z)
P.location.z = 8; up()
print("TEST person lifted falls z=%.3f (want 2.0)" % P.location.z)
r = bpy.ops.lfsim.add_light('EXEC_DEFAULT') if hasattr(bpy.ops.lfsim, "add_light") else None
print("TEST add light", r)
L = [o for o in sc.objects if o.get("lfsim_role") == "LIGHT"][0]
up()
st = [o for o in sc.objects if o.get("lfsim_role") in {"STAND","STAND_BASE"}]
gz = lambda x: x*0.1
h0 = L.location.z - gz(L.location.x)
print("TEST light at", tuple(round(v,2) for v in L.location), "h=%.2f" % h0, "stands", [(o.name, round(o.location.z,2), round(o.scale.z,2)) for o in st])
gravity.transforming = lambda: True
L.location.x += 20; L.location.z += 7; up()
h1 = L.location.z - gz(L.location.x)
print("TEST light dragged h=%.3f (want %.3f)" % (h1, h0), [(round(o.location.z,2), round(o.scale.z,2)) for o in st], "pole top %.3f light %.3f" % (st[0].location.z+st[0].scale.z, L.location.z))
L.location.z += 0.5; up()
L.location.x -= 5; up()
print("TEST light G Z then drag h=%.3f (want %.3f)" % (L.location.z - gz(L.location.x), h0+0.5))
sc.lfsim_gravity = False
P.location = (0, 0, 9); up()
print("TEST gravity off z=%.2f (want 9)" % P.location.z)
