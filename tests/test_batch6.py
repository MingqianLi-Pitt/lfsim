import sys
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
p = bpy.context.preferences
print("TEST setup", bpy.ops.lfsim.beginner_setup(online=False), p.inputs.use_emulate_numpad, p.inputs.use_mouse_emulate_3_button, p.inputs.use_zoom_to_mouse)
print("TEST headers", [n for n in ("LFSIM_PT_overview", "LFSIM_PT_site", "LFSIM_PT_sky", "LFSIM_PT_side_camera", "LFSIM_PT_gear", "LFSIM_PT_exposure", "LFSIM_PT_shots") if "draw_header" in getattr(bpy.types, n).__dict__])
bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="A", person="P", height=1.6)
print("TEST add person", bpy.ops.lfsim.add_person(name="Q"), [o.name for o in bpy.context.scene.objects if o.get("lfsim_role") == "PERSON"])
print("TEST welcome/help ops", hasattr(bpy.ops.lfsim, "welcome"), hasattr(bpy.ops.lfsim, "help"))
