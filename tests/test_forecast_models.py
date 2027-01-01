"""Forecast confidence: three-model agreement, change since the last fetch, haze from aerosol optical depth."""
import datetime as dt
import importlib
import json
import _env
import bpy

bpy.ops.wm.read_homefile(use_factory_startup=True)
bpy.ops.extensions.package_install_files(filepath=_env.ZIP, repo="user_default", enable_on_install=True)
L = "bl_ext.user_default.lfsim."
api = importlib.import_module(L + "agent.api")
weather = importlib.import_module(L + "core.weather")
sun = importlib.import_module(L + "core.sun")
sky = importlib.import_module(L + "scene.sky")
checks = importlib.import_module(L + "scene.checks")


def t(ok, msg, *a):
    print("TEST", "ok  " if ok else "FAIL", msg, *a)


# Turbidity from aerosols
tl_clean = weather.linke_from_aod(0.05, -5)
tl_norm = weather.linke_from_aod(0.15, 10)
tl_haze = weather.linke_from_aod(0.5, 20)
t(2.0 < tl_clean < 2.8 and 2.6 < tl_norm < 3.6 and tl_haze > 4.5, "Linke turbidity from AOD and dew point",
  round(tl_clean, 2), round(tl_norm, 2), round(tl_haze, 2))
t(weather.air_for_linke(tl_clean) == "CLEAN" and weather.air_for_linke(tl_haze) in ("HAZY", "VERY_HAZY"),
  "nearest air preset")

# Agreement
t(weather.agreement({"A": {"cloud": 10, "dni": 800}, "B": {"cloud": 20, "dni": 760}})[0] == "GOOD", "close models agree")
t(weather.agreement({"A": {"cloud": 10, "dni": 800}, "B": {"cloud": 90, "dni": 50}})[0] == "POOR", "sun vs cloud: poor")
t(weather.agreement({"A": {"cloud": 10}})[0] is None, "one model: no judgement")

# A full fetch against canned responses (no network)
day = dt.date.today() + dt.timedelta(days=2)
times = ["%sT%02d:00" % (day.isoformat(), h) for h in range(24)]
main = {"utc_offset_seconds": -5 * 3600, "hourly": {
    "time": times, "cloud_cover": [10] * 24, "cloud_cover_low": [5] * 24, "precipitation_probability": [0] * 24,
    "precipitation": [0] * 24, "snowfall": [0] * 24, "wind_speed_10m": [5] * 24, "wind_gusts_10m": [10] * 24,
    "temperature_2m": [3] * 24, "weather_code": [1] * 24, "visibility": [20000] * 24, "dew_point_2m": [12] * 24,
    "direct_normal_irradiance_instant": [0] * 7 + [800] * 11 + [0] * 6,
    "diffuse_radiation_instant": [0] * 7 + [90] * 11 + [0] * 6}}
models = {"hourly": {"time": times,
                     "cloud_cover_ecmwf_ifs025": [10] * 24, "cloud_cover_gfs_seamless": [15] * 24,
                     "cloud_cover_icon_seamless": [10] * 12 + [95] * 12,
                     "direct_normal_irradiance_instant_ecmwf_ifs025": [800] * 24,
                     "direct_normal_irradiance_instant_gfs_seamless": [780] * 24,
                     "direct_normal_irradiance_instant_icon_seamless": [790] * 12 + [40] * 12}}
aq = {"hourly": {"time": times, "aerosol_optical_depth": [0.6] * 24}}


def canned(url, timeout=20):
    if "air-quality" in url:
        return aq
    if "models=" in url:
        return models
    if "weather.gov" in url:
        raise OSError("no NWS here")
    return main


weather._get = canned
fc = weather.fetch(45.0, -100.0, -5)
r10 = next(r for r in fc["rows"] if r["time"].endswith("T10:00"))
r14 = next(r for r in fc["rows"] if r["time"].endswith("T14:00"))
t(set(fc["extras"]) == {"models", "aod"} and r10["agree"] == "GOOD" and r14["agree"] == "POOR",
  "model columns parsed; morning agrees, afternoon doesn't", r10.get("agree"), r14.get("agree"), r14.get("spread"))
t(r10.get("linke", 0) > 4.5 and "aod" in r10, "aerosols give a hazy turbidity", r10.get("linke"))
t("prev" not in r10, "first fetch has nothing to compare with")

main["hourly"]["direct_normal_irradiance_instant"] = [0] * 7 + [300] * 11 + [0] * 6
main["hourly"]["cloud_cover"] = [60] * 24
fc2 = weather.fetch(45.0, -100.0, -5, previous=fc)
r = next(r for r in fc2["rows"] if r["time"].endswith("T10:00"))
ch = weather.change_since(r)
t(ch == (50, -500), "change since the last fetch", ch)
t("prev" not in (r.get("prev") or {}), "only one fetch is kept back")
far = weather.fetch(10.0, 10.0, 0, previous=fc)
t(all("prev" not in r for r in far["rows"]), "a forecast for another place is not compared")

# In the scene
main["hourly"]["direct_normal_irradiance_instant"] = [0] * 7 + [800] * 11 + [0] * 6
main["hourly"]["cloud_cover"] = [10] * 24
fc = weather.fetch(45.0, -100.0, -5)
api.new_project(title="T", person="模特 A", height=1.6, format="4X5", lens="GEN_210", hour=12.0)
sc = bpy.context.scene
s = sc.lfsim_sky
s.year, s.month, s.day, s.hour = day.year, day.month, day.day, 10.0
sc["lfsim_forecast"] = json.dumps(fc)
bpy.ops.lfsim.apply_forecast()
t(s.condition == "FORECAST" and s.air in ("HAZY", "VERY_HAZY"), "applying the forecast sets the air from aerosols", s.air)
md = sun.model_for(s, 30.0, dt.datetime(day.year, day.month, day.day, 10, 0))
f = md["forecast"]
t(f.get("haze_cut", 0) > 0 and f["dni"] < 800, "forecast haze trims the direct sun", f.get("haze_cut"), round(f["dni"]))
t(f.get("agree") == "GOOD", "agreement reaches the sky model")
fc_clean = json.loads(json.dumps(fc))
for row in fc_clean["rows"]:
    row.pop("linke", None)
sc["lfsim_forecast"] = json.dumps(fc_clean)
md1 = sun.model_for(s, 30.0, dt.datetime(day.year, day.month, day.day, 10, 0))
t(md1["beam_lux"] > md["beam_lux"] and md1["diffuse_lux"] < md["diffuse_lux"],
  "haze moves light from the sun to the sky", round(md["beam_lux"]), round(md1["beam_lux"]))
sc["lfsim_forecast"] = json.dumps(fc)
s.hour = 15.0
sky.apply(sc)
w = [m for _c, m in checks.collect_warnings(sc) if "分歧很大" in m]
t(len(w) == 1, "the check warns when the models disagree", w)
st = api.status()
t(st["time"].get("forecast", {}).get("agree") == "POOR", "status reports the agreement")
sm = weather.day_summary(weather.rows_for_day(fc, day.year, day.month, day.day, 7, 18))
t(sm["agree"] == "POOR", "a day with a poor afternoon is poor", sm["agree"])

# the sky panels draw all of it
OUT = []


class Lay:
    def __getattr__(self, k):
        def f(*a, **kw):
            if k == "label":
                OUT.append(kw.get("text", ""))
            return self if k not in ("operator",) else type("O", (), {"__setattr__": lambda *a: None})()
        return f


s.hour = 10.0
fc["rows"] = fc2["rows"]                 # with a previous fetch and a big change
for row in fc["rows"]:
    row.update(agree="GOOD", spread={"cloud": 5, "dni": 20})
sc["lfsim_forecast"] = json.dumps(fc)
sky.apply(sc)
ok = True
for c in bpy.types.Panel.__subclasses__():
    if c.__name__.startswith("LFSIM_PT") and c.is_registered and c.__module__.endswith("sky_panel"):
        try:
            c.draw(type("S", (), {"layout": Lay()})(), bpy.context)
        except Exception as ex:
            ok = False
            print("draw", c.__name__, repr(ex))
t(ok and any(("一致" in x or "agree" in x) for x in OUT) and any(("比上次获取" in x or "last fetch" in x) for x in OUT) and any("ECMWF" in x for x in OUT),
  "sky panels show agreement, change since last fetch and the models", [x for x in OUT if "agree" in x or "last" in x or "一致" in x][:3])
