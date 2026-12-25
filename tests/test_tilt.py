"""焦平面贴地 uses the height above the ground under the camera."""
import sys, math
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="X", person="P", height=1.6)
sc = bpy.context.scene
bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, 3.0))   # raised ground, like a hill
cam = sc.camera
s = cam.data.lfsim
s.focal_length = 150.0
cam.location.z = 4.5            # 1.5 m above that ground
bpy.context.view_layer.update()
with bpy.context.temp_override(camera=cam.data):
    r = bpy.ops.lfsim.tilt_onto_ground()
want = math.degrees(math.asin(150 / 1500))
print("TEST", "ok  " if r == {'FINISHED'} and abs(s.front_tilt - want) < 0.05 else "FAIL", "tilt %.2f° want %.2f°, bellows %.1f mm want %.1f" % (
    s.front_tilt, want, s.bellows_override, 1500 * math.tan(math.radians(want))))
