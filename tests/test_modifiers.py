"""60 cm deep parabolic next to the 90, my own modifier presets, estimate marks, flash Ws."""
import json
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
P = "bl_ext.user_default.lfsim."
api = importlib.import_module(P + "agent.api")
gear = importlib.import_module(P + "scene.gear")


def t(ok, *a):
    print("TEST", "ok  " if ok else "FAIL", *a)


M = gear.db()["modifiers"]
t("para_60" in M and abs(M["para_60"]["size_x"] - 0.6) < 1e-9 and abs(M["para_90"]["size_x"] - 0.9) < 1e-9,
  "para_60 is its own preset; para_90 untouched")
api.new_project(person="模特 A")
L = api.add_light(preset="pocket_200", modifier="para_60", subject="模特 A", azimuth=-50, distance=1.6)
ob = bpy.data.objects[L["name"]]
ls = ob.data.lfsim
t(("(估计)" in gear.modifier_summary(ls) or "(estimate)" in gear.modifier_summary(ls)) and "0.60" in gear.modifier_summary(ls), "modifier line marked as estimate",
  gear.modifier_summary(ls))
api.set_light(ob.name, power_stops=-3.0)
s = gear.light_summary(ob.data, bpy.context.scene)
t("200 Ws" in s and "25 Ws" in s and "1/8" in s, "flash shows rated Ws, setting and Ws now", s)
# proxy follows the preset size
prox = next(o for o in ob.children if o.get("lfsim_role") == "PROXY")
t(0.5 < max(prox.dimensions) < 0.75, "proxy is about 60 cm", [round(x, 2) for x in prox.dimensions])
# save my own 60 cm deep para, measured, with my numbers
bpy.context.view_layer.objects.active = ob
bpy.ops.lfsim.gear_add_modifier('EXEC_DEFAULT', name="我的深抛 60", kind="area", shape="DISK", size_x=0.6, depth=0.5,
                                inner=True, outer=True, beam=55.0, loss=1.5, measured=True, distance=1.0,
                                source="测光表 1 m")
key = ls.modifier
t(key.startswith("my_") and key in gear.db(reload=True)["modifiers"], "my modifier saved and on the light", key)
mine = gear.db()["modifiers"][key]
t(mine["estimate"] is False and mine["depth_m"] == 0.5 and mine["proxy"] == "dish" and ("(实测)" in gear.modifier_summary(ls) or "(measured)" in gear.modifier_summary(ls)),
  "my numbers kept, marked measured", gear.modifier_summary(ls))
builtin = json.load(open(gear.DB_FILE, encoding="utf-8"))["modifiers"]
t(builtin["para_60"]["loss_stops"] == 1.3 and builtin["para_90"]["size_x"] == 0.9, "built-in presets unchanged")
