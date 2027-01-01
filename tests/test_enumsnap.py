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
api = importlib.import_module(L + "agent.api")
api.new_project(title="T", person="模特 A", height=1.6, format="4X5", lens="GEN_210", hour=16.0)
LA = api.add_light(preset="studio_500", modifier="para_90", subject="模特 A", azimuth=30, distance=2.0)
ld = bpy.data.objects[LA["name"]].data
ld.name = "lamp"
bpy.context.scene.lfsim_exp.shutter = "%g" % (1 / 125)
bpy.ops.wm.save_as_mainfile(filepath=p)
t(bpy.data.lights["lamp"][snap.SNAP]["lfsim.modifier"]["id"] == "para_90", "snapshot written on save")

# the list moved under the saved number (as if a preset had been added before it)
lamp = bpy.data.lights["lamp"]
lamp[snap.SNAP] = {"lfsim.modifier": {"id": "para_90", "n": 3}}
lamp.lfsim["modifier"] = 3
snap._on_load()
t(lamp.lfsim.modifier == "para_90", "choice restored by name", lamp.lfsim.modifier)
# changed after the last save (autosave / crash recovery): the newer choice stays
lamp[snap.SNAP] = {"lfsim.modifier": {"id": "para_90", "n": 30}}
lamp.lfsim["modifier"] = 5
snap._on_load()
t(lamp.lfsim.get("modifier") == 5, "a choice changed after the save is left alone", lamp.lfsim.modifier)
lamp.lfsim.modifier = "para_90"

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
tags = {w.name: w.get("lfsim_scene") for w in bpy.data.worlds}
for w in bpy.data.worlds:
    if "lfsim_scene" in w:
        del w["lfsim_scene"]
snap._on_load()
t(ls.modifier == "para_90", "1.3.x file: para_90 stays para_90", ls.modifier)

# a 1.4.0 file (tagged world, no snapshot) whose scene was renamed: nothing moves
if sc.world is None:
    sc.world = bpy.data.worlds.new("w")
sc.world["lfsim_scene"] = "old name"
ls["modifier"] = vals["para_90"]
snap._on_load()
t(ls.modifier == "para_90", "1.4.0 file after a scene rename is left alone", ls.modifier)

# the light's modifier proxy decides for old files, whatever the file-level guess says
gear = importlib.import_module(L + "scene.gear")
LB = api.add_light(preset="studio_500", modifier="para_90", subject="模特 A", azimuth=-30, distance=2.0)
ob = bpy.data.objects[LB["name"]]
ls2 = ob.data.lfsim
if snap.SNAP in ob.data:
    del ob.data[snap.SNAP]
for w in bpy.data.worlds:
    if "lfsim_scene" in w:
        del w["lfsim_scene"]
if snap.SNAP in bpy.data.lights["lamp"]:
    del bpy.data.lights["lamp"][snap.SNAP]
ls2["modifier"] = vals["para_90"] - 1          # 1.3.x number, proxy built for para_90
sc.lfsim_sky.enabled = False                   # file-level guess: "not old"
names = list(vals)
snap._on_load()
t(ls2.modifier == "para_90", "proxy shows para_90: old number corrected", ls2.modifier)
ls2["modifier"] = vals["para_90"]              # 1.4.0 number, proxy built for para_90
sc.lfsim_sky.enabled = True                    # file-level guess: "old"
snap._on_load()
t(ls2.modifier == "para_90", "proxy shows para_90: 1.4.0 number kept", ls2.modifier)
