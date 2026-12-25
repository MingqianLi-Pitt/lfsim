import sys
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
print("TEST before", [o.name for o in bpy.context.scene.objects])
r=bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="X", body="4X5", lens="KEEP", person="P", height=1.6)
print("TEST after", r, [o.name for o in bpy.context.scene.objects])
