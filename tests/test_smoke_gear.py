"""Generic camera and editable lights: the basics work."""
import sys
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
G = importlib.import_module("bl_ext.user_default.lfsim.scene.gear")
O = importlib.import_module("bl_ext.user_default.lfsim.core.optics")
grav = importlib.import_module("bl_ext.user_default.lfsim.scene.gravity")
def t(ok, *a): print("TEST", "ok  " if ok else "FAIL", *a)
bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="X", body="5X7", lens="GEN_240", person="P", height=1.6)
sc = bpy.context.scene; s = sc.camera.data.lfsim
t(s.film_format == "5X7" and s.max_bellows == 550.0, "format 5x7 brings its bellows", s.film_format, s.max_bellows)
s.film_format = "4X5"; t(s.max_bellows == 500.0, "4x5 bellows", s.max_bellows)
s.focal_length = 235; t(O.lens_label(s).startswith("自定义"), "edited lens label:", O.lens_label(s))
person = next(o for o in sc.objects if o.get("lfsim_role") == "PERSON")
def sel(ob):
    for o in sc.objects: o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
sel(person); bpy.ops.lfsim.add_light(head="outdoor_400", modifier="octa_120", stand="stand_260")
fl = bpy.context.view_layer.objects.active; ls = fl.data.lfsim
t(ls.kind == 'FLASH' and abs(ls.ws - 400) < 1e-6, "flash preset loaded", ls.kind, ls.ws, round(ls.gn, 1))
gn0 = ls.gn; ls.ws = 100; t(abs(ls.gn - gn0 / 2) < 0.1, "Ws 400 -> 100 halves GN", round(gn0, 1), round(ls.gn, 1))
sel(person); bpy.ops.lfsim.add_light(head="panel_2x1", modifier="none", stand="stand_260")
pl = bpy.context.view_layer.objects.active; ps = pl.data.lfsim
t(pl.data.type == 'AREA' and abs(pl.data.size - 0.6) < 1e-6, "panel emits from its surface", pl.data.type, round(pl.data.size, 2), round(pl.data.size_y, 2))
lux0 = ps.lux_1m; ps.watts = ps.watts * 2; t(abs(ps.lux_1m - 2 * lux0) < 1, "double watts doubles lux", lux0, ps.lux_1m)
e0 = pl.data.energy; ps.power_stops = -1; t(abs(pl.data.energy - e0 / 2) / e0 < 0.02, "-1 stop halves output")
ps.cct = 9000; t(ps.cct <= ps.cct_max, "CCT kept within the light's range", ps.cct, ps.cct_max)
ps.emit_w = 1.0; t(abs(pl.data.size - 1.0) < 1e-6, "emitting surface editable", pl.data.size)
proxy = next(o for o in fl.children if o.get("lfsim_role") == "PROXY")
sel(proxy); grav._redirect_selection(bpy.context)
t(bpy.context.view_layer.objects.active == fl, "clicking the softbox selects the light")
stand = next(o for o in sc.objects if o.get("lfsim_role") == "STAND" and o.get("lfsim_owner") == fl.name)
sel(stand); grav._redirect_selection(bpy.context)
t(bpy.context.view_layer.objects.active == fl, "clicking the stand selects the light")
sel(fl); ls.preset = "cob_300"; t(ls.kind == 'CONTINUOUS' and ls.watts == 300, "switching preset reloads values", ls.kind, ls.watts)
n0 = len(G.lfsim_lights(sc)); name = fl.name
r = bpy.ops.lfsim.light_delete(name=name)
t(r == {'FINISHED'} and len(G.lfsim_lights(sc)) == n0 - 1 and not any(o.get("lfsim_owner") == name for o in sc.objects), "delete removes light and stand")
sc.lfsim_exp.film = "PORTRA400"; sc.lfsim_film.enabled = True
t(sc.compositing_node_group is not None and "LOOK_TONE" in sc.compositing_node_group.nodes, "film preview has split toning")
