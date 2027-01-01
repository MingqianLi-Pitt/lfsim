"""Colour meter, tungsten dimming, bi-colour output, RGB lights and the hazer."""
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
import importlib
api = importlib.import_module("bl_ext.user_default.lfsim.agent.api")
gear = importlib.import_module("bl_ext.user_default.lfsim.scene.gear")
meter = importlib.import_module("bl_ext.user_default.lfsim.scene.meter")
units = importlib.import_module("bl_ext.user_default.lfsim.core.units")


def t(ok, *a):
    print("TEST", "ok  " if ok else "FAIL", *a)


api.new_project(person="模特 A", height=1.65, hour=2.0, film="PORTRA400")   # night: the lamp is the only light
sc = bpy.context.scene
api.set_camera(position={"relative_to": "模特 A", "distance": 4, "height": 1.4}, aim_at="模特 A")

# one tungsten fresnel at 3200 K
L = api.add_light(preset="fresnel_1k", modifier="none", subject="模特 A", azimuth=30, distance=2.5)
ob = bpy.data.objects[L["name"]]
t(ob.data.lfsim.emitter == 'TUNGSTEN', "fresnel is tungsten")
r = api.meter()
m = r["meters"][0]
ov = importlib.import_module("bl_ext.user_default.lfsim.ui.overview")
t(m.get("fresh") is True and ov.exposure_warning(sc) is None or "曝光差" in (ov.exposure_warning(sc) or ""),
  "right after metering the reading is fresh (no 'not metered' warning)", m.get("fresh"), ov.exposure_warning(sc))
c = m.get("colour")
t(c is not None and abs(c["kelvin"] - 3200) < 250, "reads about 3200 K under a 3200 K lamp", c and c["kelvin"])
t(c is not None and c["delta_mired"] > 100 and c["filter"] in ("80A", "80B"), "much warmer than daylight film: 80A/80B",
  c and (c["delta_mired"], c["filter"]))
k0 = c["kelvin"] if c else 0
# take the suggestion: after metering again the filter is "right" and there is no second button
fid0 = c["filter"]
bpy.ops.lfsim.apply_colour_filter(filter_id=fid0)
api.meter()
c2 = api.status()["meters"][0]["colour"]
t(c2["filter"] is None and any(fid0 in l for l in c2["lines"]), "after fitting the suggested filter it reads as right",
  c2["lines"])
bpy.ops.lfsim.apply_colour_filter(filter_id=fid0)
t([sc.lfsim_exp.filter1, sc.lfsim_exp.filter2].count(fid0) == 1, "filters swap, never stack",
  sc.lfsim_exp.filter1, sc.lfsim_exp.filter2)
sc.lfsim_exp.filter1 = "NONE"
sc.lfsim_exp.filter2 = "NONE"
# dim it one stop: warmer, without a new bake
api.set_light(ob.name, power_stops=-1.0)
t(abs(gear.lamp_kelvin(ob.data.lfsim) - 3200 * 2 ** -0.1235) < 5, "tungsten -1 stop ≈ 2940 K", round(gear.lamp_kelvin(ob.data.lfsim)))
api.meter()
k1 = api.status()["meters"][0]["colour"]["kelvin"]
t(k1 < k0 - 150, "dimmed tungsten reads warmer", k0, k1)

# bi-colour output: warm end at warm_output
api.delete(ob.name)
B = api.add_light(preset="rgb_panel_1x1", modifier="none", subject="模特 A", azimuth=-30, distance=2.0)
bo = bpy.data.objects[B["name"]]
ls = bo.data.lfsim
t(ls.emitter == 'RGB' and ls.cct_min < ls.cct_max, "RGB panel preset", ls.emitter, ls.cct_min, ls.cct_max)
ls.warm_output = 0.8
ls.cct = ls.cct_max
out_cool = gear.current_output(bo.data, sc)[1]
ls.cct = ls.cct_min
out_warm = gear.current_output(bo.data, sc)[1]
t(abs(out_warm / out_cool - 0.8) < 0.01, "warm end gives 80% of the cool end", round(out_warm / out_cool, 3))

# RGB colour: saturated red is dim, and the render energy is not reduced twice
ls.warm_output = 1.0
ls.cct = 5600
ls.rgb_mode = 'CCT'
gear.update_light(bo.data, sc)
e_white, out_white = bo.data.energy, gear.current_output(bo.data, sc)[1]
api.set_light(bo.name, rgb_mode="COLOR", rgb_color=[1, 0, 0])
out_red = gear.current_output(bo.data, sc)[1]
t(abs(out_red / out_white - units.LUMA[0]) < 0.01, "pure red gives ~21% of white output", round(out_red / out_white, 3))
t(abs(bo.data.energy - e_white) / e_white < 0.01 and not bo.data.use_temperature and tuple(bo.data.color) == (1.0, 0.0, 0.0),
  "render: same energy, red colour", round(bo.data.energy, 3), round(e_white, 3))
key_red = meter._contrib_key(sc)
api.set_light(bo.name, rgb_color=[0, 0, 1])
t(meter._contrib_key(sc) != key_red, "changing the colour asks for a new meter bake")

# hazer
H = api.add_hazer(subject="模特 A", visibility_m=12)
ho = bpy.data.objects[H["name"]]
dens = ho.active_material.node_tree.nodes["HAZE"].inputs["Density"].default_value
t(abs(dens - 3.912 / 12) < 1e-6, "hazer density from visibility", dens)
t(abs(ho.location.z - 3.5 / 2) < 0.1 and ho.display_type == 'WIRE', "hazer sits on the ground, wire in solid view", ho.location.z)
k_before = meter._contrib_key(sc)
api.set_hazer(ho.name, visibility_m=30)
t(meter._contrib_key(sc) != k_before, "meter knows the haze changed")
t(len(api.status()["hazers"]) == 1, "status lists the hazer")
