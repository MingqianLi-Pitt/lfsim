# SPDX-License-Identifier: GPL-3.0-or-later
"""Weather forecasts (Open-Meteo, NWS) and cloud cover to sky condition. No Blender."""
from .osm import UA
import datetime as _dt
import json
import math
import urllib.parse
import urllib.request


def condition_for(cloud_pct, precip_prob=0.0):
    """Cloud cover % -> sky condition id."""
    if cloud_pct is None:
        return "OVERCAST"
    if cloud_pct < 30:
        return "CLEAR"
    if cloud_pct < 70:
        return "LIGHT_OVERCAST"
    if cloud_pct < 92 and (precip_prob or 0) < 50:
        return "OVERCAST"
    return "HEAVY_OVERCAST"


COND_NAMES = {"CLEAR": "晴", "LIGHT_OVERCAST": "薄云", "OVERCAST": "阴", "HEAVY_OVERCAST": "厚阴"}


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/geo+json, application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def open_meteo_url(lat, lon):
    q = {
        "latitude": "%.4f" % lat, "longitude": "%.4f" % lon,
        "hourly": "cloud_cover,cloud_cover_low,precipitation_probability,precipitation,snowfall,"
                  "wind_speed_10m,wind_gusts_10m,temperature_2m,weather_code,visibility,dew_point_2m,"
                  "direct_normal_irradiance_instant,diffuse_radiation_instant",
        "daily": "sunrise,sunset",
        "wind_speed_unit": "kmh", "timezone": "auto", "forecast_days": "16",
    }
    return "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)


def parse_open_meteo(js):
    h = js["hourly"]
    rows = []
    for i, t in enumerate(h["time"]):
        def g(k):
            v = h.get(k)
            return v[i] if v is not None else None
        rows.append({
            "time": t,  # local "YYYY-MM-DDTHH:MM"
            "cloud": g("cloud_cover"), "cloud_low": g("cloud_cover_low"),
            "pop": g("precipitation_probability"), "precip": g("precipitation"),
            "snow": g("snowfall"), "wind": g("wind_speed_10m"), "gust": g("wind_gusts_10m"),
            "temp": g("temperature_2m"), "code": g("weather_code"), "vis": g("visibility"),
            "dew": g("dew_point_2m"), "dni": g("direct_normal_irradiance_instant"),
            "dhi": g("diffuse_radiation_instant"),
        })
    return rows


def _iso_duration_hours(d):
    # PT3H, P1D, P1DT6H
    days = hours = 0
    d = d[1:]
    if "T" in d:
        dp, tp = d.split("T")
    else:
        dp, tp = d, ""
    if dp.endswith("D"):
        days = int(dp[:-1] or 0)
    if tp:
        num = ""
        for ch in tp:
            if ch.isdigit():
                num += ch
            else:
                if ch == "H":
                    hours = int(num)
                num = ""
    return days * 24 + hours


def nws_sky_cover(lat, lon):
    """{UTC hour ISO: sky cover %} from the NWS gridpoint data."""
    pts = _get("https://api.weather.gov/points/%.4f,%.4f" % (lat, lon))
    grid = _get(pts["properties"]["forecastGridData"])
    out = {}
    for v in grid["properties"]["skyCover"]["values"]:
        start, dur = v["validTime"].split("/")
        t0 = _dt.datetime.fromisoformat(start)
        for k in range(_iso_duration_hours(dur)):
            t = (t0 + _dt.timedelta(hours=k)).astimezone(_dt.timezone.utc)
            out[t.strftime("%Y-%m-%dT%H")] = v["value"]
    return out


# Independent global models for the agreement check (the main forecast is Open-Meteo's best match)
MODELS = (("ecmwf_ifs025", "ECMWF"), ("gfs_seamless", "GFS"), ("icon_seamless", "ICON"))
_MODEL_VARS = (("cloud", "cloud_cover"), ("dni", "direct_normal_irradiance_instant"),
               ("dhi", "diffuse_radiation_instant"))
AGREE = {"GOOD": "三家模型一致", "SOME": "模型有分歧", "POOR": "模型分歧很大"}


def models_url(lat, lon):
    q = {"latitude": "%.4f" % lat, "longitude": "%.4f" % lon, "hourly": ",".join(v for _k, v in _MODEL_VARS),
         "models": ",".join(m for m, _n in MODELS), "timezone": "auto", "forecast_days": "16"}
    return "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)


def air_quality_url(lat, lon):
    q = {"latitude": "%.4f" % lat, "longitude": "%.4f" % lon, "hourly": "aerosol_optical_depth",
         "timezone": "auto", "forecast_days": "5"}
    return "https://air-quality-api.open-meteo.com/v1/air-quality?" + urllib.parse.urlencode(q)


def agreement(models):
    """models: {name: {"cloud", "dni", "dhi"}} for one hour -> (level, spread) or (None, None) with fewer
    than two models. Cloud cover is what models disagree on most; DNI says whether the sun is out."""
    cl = [v["cloud"] for v in models.values() if v.get("cloud") is not None]
    dn = [v["dni"] for v in models.values() if v.get("dni") is not None]
    if len(cl) < 2 and len(dn) < 2:
        return None, None
    sc = (max(cl) - min(cl)) if len(cl) >= 2 else 0.0
    sd = (max(dn) - min(dn)) if len(dn) >= 2 else 0.0
    level = "GOOD" if sc <= 25 and sd <= 150 else ("SOME" if sc <= 50 and sd <= 350 else "POOR")
    return level, {"cloud": round(sc), "dni": round(sd)}


def add_models(rows, js):
    """Merge the multi-model response into the rows: r["models"], r["agree"], r["spread"]."""
    h = js.get("hourly") or {}
    idx = {t: i for i, t in enumerate(h.get("time", []))}
    for r in rows:
        i = idx.get(r["time"])
        if i is None:
            continue
        ms = {}
        for mid, name in MODELS:
            one = {}
            for k, var in _MODEL_VARS:
                col = h.get("%s_%s" % (var, mid))
                if col is not None and i < len(col) and col[i] is not None:
                    one[k] = col[i]
            if one:
                ms[name] = one
        if ms:
            r["models"] = ms
            r["agree"], r["spread"] = agreement(ms)


def linke_from_aod(aod550, dew_c, pressure_ratio=1.0):
    """Linke turbidity (air mass 2) from aerosol optical depth at 550 nm and the dew point (Ineichen 2008,
    aod700 by Angstrom 1.3; precipitable water from the dew point, Wright et al.)."""
    w = min(6.0, max(0.2, math.exp(0.07 * (dew_c if dew_c is not None else 8.0) - 0.075)))
    a700 = max(0.0, aod550) * (700.0 / 550.0) ** -1.3
    q = 1.0 / max(0.5, pressure_ratio)      # p0 / p
    tl = (3.91 * math.exp(0.689 * q) * a700 + 0.376 * math.log(w)
          + 2.0 + 0.54 * q - 0.5 * q * q + 0.16 * q ** 3)
    return max(1.8, min(8.0, tl))


def air_for_linke(tl):
    """The nearest 空气 preset for a Linke turbidity."""
    from .irradiance import AIR
    return min(AIR, key=lambda a: abs(a[2] - tl))[0]


def add_aod(rows, js):
    h = js.get("hourly") or {}
    idx = {t: i for i, t in enumerate(h.get("time", []))}
    col = h.get("aerosol_optical_depth") or []
    for r in rows:
        i = idx.get(r["time"])
        if i is not None and i < len(col) and col[i] is not None:
            r["aod"] = col[i]
            r["linke"] = round(linke_from_aod(col[i], r.get("dew")), 2)


def add_previous(rows, prev):
    """Remember what the previous fetch said for the same hours (one level back, for run-to-run change)."""
    if not prev:
        return
    old = {r["time"]: r for r in prev.get("rows", [])}
    for r in rows:
        o = old.get(r["time"])
        if o is not None:
            r["prev"] = {k: o.get(k) for k in ("cloud", "dni", "dhi") if o.get(k) is not None}
            r["prev"]["fetched"] = prev.get("fetched")


def change_since(r):
    """(Δcloud %, ΔDNI W/m²) against the previous fetch, or None."""
    p = r.get("prev")
    if not p:
        return None
    dc = (r["cloud"] - p["cloud"]) if r.get("cloud") is not None and p.get("cloud") is not None else None
    dd = (r["dni"] - p["dni"]) if r.get("dni") is not None and p.get("dni") is not None else None
    if dc is None and dd is None:
        return None
    return dc, dd


def fetch(lat, lon, utc_offset, previous=None):
    js = _get(open_meteo_url(lat, lon))
    rows = parse_open_meteo(js)
    extras = []
    try:
        add_models(rows, _get(models_url(lat, lon)))
        extras.append("models")
    except Exception as ex:
        print("LFSim forecast: models:", ex)
    try:
        add_aod(rows, _get(air_quality_url(lat, lon)))
        extras.append("aod")
    except Exception as ex:
        print("LFSim forecast: air quality:", ex)
    if previous and abs(previous.get("lat", 1e9) - lat) < 1e-3 and abs(previous.get("lon", 1e9) - lon) < 1e-3:
        add_previous(rows, previous)
    nws_ok = False
    try:
        sky = nws_sky_cover(lat, lon)
        for r in rows:
            lt = _dt.datetime.fromisoformat(r["time"])
            u = (lt - _dt.timedelta(hours=js.get("utc_offset_seconds", utc_offset * 3600) / 3600.0))
            key = u.strftime("%Y-%m-%dT%H")
            if key in sky:
                r["nws_cloud"] = sky[key]
        nws_ok = True
    except Exception as ex:  # outside the US, or NWS down
        print("LFSim forecast: NWS:", ex)
    for r in rows:
        c = r.get("nws_cloud", r["cloud"])
        r["cond"] = condition_for(c, r.get("pop"))
    return {"fetched": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "lat": lat, "lon": lon,
            "nws": nws_ok, "extras": extras, "rows": rows}


def rows_for_day(fc, y, m, d, h0, h1):
    key = "%04d-%02d-%02d" % (y, m, d)
    return [r for r in fc["rows"] if r["time"].startswith(key) and h0 <= int(r["time"][11:13]) <= h1]


def day_summary(rows):
    if not rows:
        return None
    cl = [r.get("nws_cloud", r["cloud"]) for r in rows if r.get("nws_cloud", r["cloud"]) is not None]
    pop = max((r.get("pop") or 0) for r in rows)
    wind = max((r.get("gust") or r.get("wind") or 0) for r in rows)
    snow = sum((r.get("snow") or 0) for r in rows)
    temps = [r.get("temp") for r in rows if r.get("temp") is not None]
    tmin = min(temps) if temps else None
    tmax = max(temps) if temps else None
    mean = sum(cl) / len(cl) if cl else None
    ag = [r["agree"] for r in rows if r.get("agree")]
    agree = None
    if ag:               # the day is as trustworthy as most of its hours; a third poor makes it poor
        agree = "POOR" if ag.count("POOR") * 3 >= len(ag) else ("SOME" if ag.count("GOOD") * 2 < len(ag) else "GOOD")
    return {"cloud": mean, "pop": pop, "gust": wind, "snow": snow, "tmin": tmin, "tmax": tmax,
            "cond": condition_for(mean, pop), "agree": agree}


def advice(summary):
    out = []
    if summary is None:
        return out
    if summary["gust"] >= 35:
        out.append("阵风 %.0f km/h：灯架压沙袋，柔光箱/柔光布很危险，大画幅长曝光会抖" % summary["gust"])
    elif summary["gust"] >= 20:
        out.append("有风 (阵风 %.0f km/h)：灯架压沙袋" % summary["gust"])
    if summary["pop"] >= 50:
        out.append("降水概率 %d%%：带防雨罩，相机和闪光灯不能淋" % summary["pop"])
    if summary["snow"] > 0.5:
        out.append("可能下雪 %.1f cm：地面变亮约 +1 档反射" % summary["snow"])
    if summary["tmin"] is not None and summary["tmin"] < 0:
        out.append("最低 %.0f°C：电池掉电快，备用电池贴身放；镜头进屋会结雾" % summary["tmin"])
    return out


def irradiance_at(fc, when):
    """{"dni", "dhi", "dew", "cloud"} at local datetime when, between the two forecast hours around it;
    None outside the forecast or without irradiance in it."""
    rows = fc.get("rows") or []
    key = when.strftime("%Y-%m-%dT%H:00")
    idx = {r["time"]: i for i, r in enumerate(rows)}
    i = idx.get(key)
    if i is None or rows[i].get("dni") is None:
        return None
    a = rows[i]
    b = rows[i + 1] if i + 1 < len(rows) and rows[i + 1].get("dni") is not None else a
    u = (when.minute + when.second / 60.0) / 60.0

    def mix(k):
        va, vb = a.get(k), b.get(k)
        if va is None:
            return vb
        if vb is None:
            return va
        return va + (vb - va) * u
    near = a if u < 0.5 else b                   # per-hour judgements come from the nearer hour
    out = {"dni": mix("dni"), "dhi": mix("dhi"), "dew": mix("dew"),
           "cloud": mix("nws_cloud") if a.get("nws_cloud") is not None else mix("cloud")}
    if a.get("linke") is not None:
        out["linke"] = mix("linke")
    if near.get("agree"):
        out["agree"], out["spread"] = near["agree"], near.get("spread")
    ch = change_since(near)
    if ch is not None:
        out["change"] = {"cloud": ch[0], "dni": ch[1], "since": near["prev"].get("fetched")}
    return out
