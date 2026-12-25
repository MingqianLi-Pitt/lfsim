import os
import sys, json, os, types
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
from bl_ext.user_default.lfsim.scene import config
from bl_ext.user_default.lfsim.scene import library
from bl_ext.user_default.lfsim.scene import gear
for f in ("defaults.json",):
    p = os.path.join(library.lib_dir(), f)
    if os.path.exists(p): os.remove(p)
print("TEST neutral new project", bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="地点 A", person="P", height=1.6))
sc = bpy.context.scene
cam = sc.camera.data.lfsim
cam.body = "GENERIC_57"; cam.lens = "GEN_210"; sc.lfsim_exp.film = "HP5"; sc.lfsim_sky.hour = 16.5
sc.lfsim_site.radius = 250; sc.lfsim_gravity = False
print("TEST save", bpy.ops.lfsim.defaults_save('EXEC_DEFAULT', with_location=True))
d = config.load_defaults(); print("TEST defaults", {k: d.get(k) for k in ("body","lens","film","hour","radius","gravity","location")})
print("TEST describe", config.describe(d))
ns = types.SimpleNamespace(body="4X5", lens="KEEP", film="E100", height=1.68, hour=15.0, sheets=12, deliverables=6, location="EMPTY", query="", loc_name="")
config.fill_new_project(ns); print("TEST form", vars(ns))
out = "/tmp/cfg.json"
print("TEST export", bpy.ops.lfsim.config_export('EXEC_DEFAULT', filepath=out))
b = json.load(open(out)); print("TEST bundle keys", sorted(b), "lib keys", sorted(b["library"]))
config.save_defaults({"film": "E100"})
print("TEST import merge", bpy.ops.lfsim.config_import('EXEC_DEFAULT', filepath=out, mode="MERGE"))
print("TEST after merge film", config.load_defaults().get("film"), config.load_defaults().get("lens"))
bpy.ops.wm.read_homefile(use_factory_startup=True)
print("TEST new project uses defaults", bpy.ops.lfsim.new_project(title="T2", location="EMPTY", loc_name="B", person="Q", height=1.6))
sc = bpy.context.scene; print("TEST scene radius/gravity", sc.lfsim_site.radius, sc.lfsim_gravity)
print("TEST clear", bpy.ops.lfsim.defaults_clear('EXEC_DEFAULT'), config.load_defaults())
bad = os.path.join(_env.TMP, "bad.json")
open(bad, "w").write('{"x":1}')
try:
    bpy.ops.lfsim.config_import('EXEC_DEFAULT', filepath=bad)
    print("TEST FAIL bad file was accepted")
except RuntimeError as ex:
    print("TEST ok   bad file refused:", str(ex).splitlines()[0])
