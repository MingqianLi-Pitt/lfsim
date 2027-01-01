"""Enum choices survive a change in the item list (presets added, my modifiers removed)."""
import importlib, os, tempfile
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
L = "bl_ext.user_default.lfsim."
snap = importlib.import_module(L + "scene.enumsnap")


def t(ok, msg, *a):
    print("TEST", "ok  " if ok else "FAIL", msg, *a)


d = tempfile.mkdtemp()
p = os.path.join(d, "a.blend")
ld = bpy.data.lights.new("lamp", 'POINT')
bpy.data.objects.new("lamp", ld)
ld.lfsim.modifier = "para_90"
bpy.context.scene.lfsim_exp.shutter = "%g" % (1 / 125)
bpy.ops.wm.save_as_mainfile(filepath=p)
t(bpy.data.lights["lamp"].get(snap.SNAP, {}).get("lfsim.modifier") == "para_90", "snapshot written on save")

# the list moved under the saved number (as if a preset had been added before it)
bpy.data.lights["lamp"].lfsim["modifier"] = 3
snap._on_load()
t(bpy.data.lights["lamp"].lfsim.modifier == "para_90", "choice restored by name", bpy.data.lights["lamp"].lfsim.modifier)

bpy.ops.wm.open_mainfile(filepath=p)
t(bpy.data.lights["lamp"].lfsim.modifier == "para_90" and
  abs(float(bpy.context.scene.lfsim_exp.shutter) - 1 / 125) < 1e-9, "reopened file keeps modifier and shutter")

# a file from before 1.4.0: no snapshot, no per-scene world, sky on → indices after para_60 shift by one
ls = bpy.data.lights["lamp"].lfsim
del bpy.data.lights["lamp"][snap.SNAP]
vals = snap._values(ls, ls.bl_rna.properties["modifier"])
ls["modifier"] = vals["para_90"] - 1            # what 1.3.x stored for para_90
sc = bpy.context.scene
sc.lfsim_sky.enabled = True
if sc.world is not None and "lfsim_scene" in sc.world:
    del sc.world["lfsim_scene"]
snap._on_load()
t(ls.modifier == "para_90", "1.3.x file: para_90 stays para_90", ls.modifier)
