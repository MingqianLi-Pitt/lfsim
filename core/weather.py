# SPDX-License-Identifier: GPL-3.0-or-later
"""Weather forecasts (Open-Meteo, NWS) and cloud cover to sky condition. No Blender."""
from .osm import UA
import datetime as _dt
import json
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
                  "wind_speed_10m,wind_gusts_10m,temperature_2m,weather_code,visibility",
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


def fetch(lat, lon, utc_offset):
    js = _get(open_meteo_url(lat, lon))
    rows = parse_open_meteo(js)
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
            "nws": nws_ok, "rows": rows}


def rows_for_day(fc, y, m, d, h0, h1):
    key = "%04d-%02d-%02d" % (y, m, d)
    return [r for r in fc["rows"] if r["time"].startswith(key) and h0 <= int(r["time"][11:13]) <= h1]


def day_summary(rows):
    if not rows:
        return None
    cl = [r.get("nws_cloud", r["cloud"]) for r in rows if r.get("nws_cloud", r["cloud"]) is not None]
    pop = max((r["pop"] or 0) for r in rows)
    wind = max((r["gust"] or r["wind"] or 0) for r in rows)
    snow = sum((r["snow"] or 0) for r in rows)
    tmin = min(r["temp"] for r in rows if r["temp"] is not None)
    tmax = max(r["temp"] for r in rows if r["temp"] is not None)
    mean = sum(cl) / len(cl) if cl else None
    return {"cloud": mean, "pop": pop, "gust": wind, "snow": snow, "tmin": tmin, "tmax": tmax,
            "cond": condition_for(mean, pop)}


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
