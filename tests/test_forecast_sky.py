"""Sky from forecast irradiance (Perez efficacy) and clear skies by air clarity (Ineichen)."""
import importlib
import json
import math
import _env
import bpy

bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
L = "bl_ext.user_default.lfsim."
api = importlib.import_module(L + "agent.api")
irr = importlib.import_module(L + "core.irradiance")
sun = importlib.import_module(L + "core.sun")
sky = importlib.import_module(L + "scene.sky")
checks = importlib.import_module(L + "scene.checks")
fresh = importlib.import_module(L + "scene.meter.fresh")


def t(ok, msg, *a):
    print("TEST", "ok  " if ok else "FAIL", msg, *a)


# the models alone
g, dni, dhi = irr.ineichen(60, 172, 3.0)
bl, dl, eps = irr.efficacy_lux(60, dni, dhi, 10, 172)
t(850 < dni < 1000 and 80 < bl / dni * 1.0 < 115 and eps > 6.2, "clear noon: DNI ~900 W/m², ~100 lm/W, clear class",
  round(dni), round(bl / dni, 1), round(eps, 1))
_b, dlo, eo = irr.efficacy_lux(30, 0.0, 150.0, 5, 10)
t(eo < 1.065 and 100 < dlo / 150 < 130, "overcast: clearness 1, diffuse efficacy ~110-125 lm/W", round(eo, 3), round(dlo / 150, 1))
hz = irr.ineichen(40, 172, irr.AIR_TL["HAZY"])[1]
cl = irr.ineichen(40, 172, irr.AIR_TL["CLEAN"])[1]
t(math.log2(cl / hz) > 0.3, "haze takes direct sun", round(math.log2(cl / hz), 2))
prev = None
ok = True
for h10 in range(-80, 900, 5):
    d, b = sun._clear_levels(h10 / 10.0)
    if prev is not None and (d < prev[0] * 0.95 or b < prev[1] - 1):
        ok = False
    prev = (d, b)
t(ok, "clear-sky levels rise smoothly from twilight to noon (no jump at 4°)")

api.new_project(title="T", person="模特 A", height=1.6, format="4X5", lens="GEN_210", hour=12.0)
sc = bpy.context.scene
sk = sc.lfsim_sky
sk.latitude, sk.longitude = 45.0, -100.0
sk.tz_name = "America/New_York"
sk.year, sk.month, sk.day = 2027, 6, 10
rows = []
for h in range(24):
    clear = h < 13
    rows.append({"time": "2027-06-10T%02d:00" % h, "cloud": 10 if clear else 100, "pop": 0, "dew": 12.0,
                 "dni": 820.0 if clear else 0.0, "dhi": 110.0 if clear else 160.0})
sc["lfsim_forecast"] = json.dumps({"fetched": "now", "lat": 45.0, "lon": -100.0, "nws": False, "rows": rows})
sk.condition = "FORECAST"
sk.hour = 11.0
sky.apply(sc)
st = dict(sc["lfsim_sky_state"])
alt = st["alt"]
bl2, dl2, _e = irr.efficacy_lux(alt, 820.0, 110.0, 12.0, 161)
t(abs(st["beam"] / bl2 - 1) < 0.02 and abs(st["diffuse"] / dl2 - 1) < 0.02,
  "sky follows the forecast's irradiance", round(st["beam"]), round(bl2), round(st["diffuse"]), round(dl2))
sk.hour = 14.0
sky.apply(sc)
st2 = dict(sc["lfsim_sky_state"])
t(st2["beam"] < 1.0 and st2["diffuse"] > 10000, "an overcast forecast hour: no sun, overcast sky", round(st2["beam"]),
  round(st2["diffuse"]))
sk.hour = 12.5
sky.apply(sc)
st3 = dict(sc["lfsim_sky_state"])
t(0 < st3["beam"] < st["beam"], "between hours it blends", round(st3["beam"]))
k1 = fresh._state_key(sc)
sk.day = 20              # not in the forecast
sky.apply(sc)
st4 = dict(sc["lfsim_sky_state"])
t(st4["forecast_missing"] and any("按预报" in w for _k, w in checks.collect_warnings(sc)),
  "outside the forecast: falls back to overcast and warns")
t(fresh._state_key(sc) != k1, "meter readings go stale when the sky changes")
r = api.status()
t(r["time"].get("forecast_missing"), "status tells the AI", r["time"])
sk.day = 10
sk.hour = 11.0
api.set_time(weather="CLEAR", air="HAZY")
hz_beam = dict(sc["lfsim_sky_state"])["beam"]
api.set_time(air="CLEAN")
cl_beam = dict(sc["lfsim_sky_state"])["beam"]
t(cl_beam > hz_beam * 1.2, "air clarity changes a sunny day's sun", round(hz_beam), round(cl_beam))
