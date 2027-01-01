"""Record a sheet, rate it, write the review into the library, use it in the next scene."""
import sys, importlib
import _env
import bpy
bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
L = "bl_ext.user_default.lfsim."
lib = importlib.import_module(L + "scene.library"); proj = importlib.import_module(L + "scene.project")
expo = importlib.import_module(L + "scene.exposure")
d = lib.load(); d["film_bias"].clear(); d["sky_factor"].clear(); lib.save()
bpy.ops.lfsim.new_project(title="T", location="EMPTY", loc_name="X", person="P", height=1.6, film="PORTRA400")
sc = bpy.context.scene
sc.lfsim_sky.condition = "OVERCAST"
bpy.ops.lfsim.measure()
bpy.ops.lfsim.shot_add()
bpy.ops.lfsim.record_sheet()
r = proj.records()[-1]
pred = r.predicted_lux
r.metered_lux = pred * 2 ** 0.5        # the real light was half a stop brighter than the model
r.result = "P13"                        # the sheet came out 1/3 stop over, at the planned settings
film, sky, counts = proj.review_summary()
print("TEST", "ok  " if abs(film.get("PORTRA400", 9) - 1/3) < 0.01 and abs(sky.get("OVERCAST", 0) - 2 ** 0.5) < 0.01 else "FAIL", "summary", film, sky)
n0 = expo.aperture(sc)[0]; s0 = expo.exposure_stops(sc)
print("TEST", "ok  " if bpy.ops.lfsim.apply_review() == {'FINISHED'} else "FAIL", "apply_review")
d = lib.load()
print("TEST", "ok  " if d["film_bias"].get("PORTRA400") and d["sky_factor"].get("OVERCAST") else "FAIL", "library", d["film_bias"], d["sky_factor"])
print("TEST", "ok  " if abs(expo.exposure_stops(sc) - s0) > 1e-3 else "FAIL", "film bias changes exposure: %.3f -> %.3f stops" % (s0, expo.exposure_stops(sc)))
sc.lfsim_sky.calibration = 1.0
print("TEST", "ok  " if bpy.ops.lfsim.use_sky_factor() == {'FINISHED'} and abs(sc.lfsim_sky.calibration - d["sky_factor"]["OVERCAST"]) < 1e-6 else "FAIL", "use_sky_factor ->", sc.lfsim_sky.calibration)
d = lib.load(); d["film_bias"].clear(); d["sky_factor"].clear(); lib.save()
# marked third-stop settings (1/60, f/11) left as planned must count as "no change", not 0.1 stop
cam = sc.camera
cam.data.lfsim.f_number = 11.0
sc.lfsim_exp.use_custom_shutter = True
sc.lfsim_exp.custom_shutter = 1 / 60
bpy.ops.lfsim.record_sheet()
r2 = proj.records()[-1]
r2.n = 11.0                             # what the shooter types from the lens ring
r2.t = 1 / 60
r2.result = "OK"
r.result = "NONE"                       # only the new sheet counts here
f2, _s, _c = proj.review_summary()
print("TEST", "ok  " if abs(r2.planned_n - 11.0) < 1e-6 and abs(f2.get("PORTRA400", 9)) < 0.01 else "FAIL",
      "marked 1/60 f/11 unchanged gives no exposure offset", r2.planned_n, r2.planned_t, f2)
d = lib.load(); d["film_bias"].clear(); d["sky_factor"].clear(); lib.save()
