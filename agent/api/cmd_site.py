# SPDX-License-Identifier: GPL-3.0-or-later
"""Project, place and time."""

import threading
import time
import bpy
from ...core import sun
from .cmd_base import Error, _desc, _obj, _scene, _select
from .cmd_state import status


# ---------------------------------------------------------------------------
# project, place, time
# ---------------------------------------------------------------------------

def new_project(title="LFSim 项目", place=None, location_name="地点 A", format="4X5", lens="GEN_150",
                film="PORTRA400", person="模特 A", height=1.65, date=None, hour=15.0, download_site=True):
    """Start a project in the current file. place = address, "lat, lon" or a map link (None = empty flat ground).
    With a place, the site download starts in the background: poll site_status."""
    kw = dict(title=title, loc_name=location_name, body=format, lens=lens, film=film, person=person,
              height=float(height), hour=float(hour))
    if date:
        y, m, d = (int(v) for v in str(date).split("-"))
        kw.update(year=y, month=m, day=d)
    kw["location"] = "EMPTY"
    r = bpy.ops.lfsim.new_project('EXEC_DEFAULT', **kw)
    if r != {'FINISHED'}:
        raise Error("新建项目失败")
    out = {"ok": True}
    if place:
        out.update(find_place(place))
        if download_site:
            out.update(import_site())
    out["status"] = status()
    return out


def find_place(query):
    """Set the place for the sun, sky, time zone and site from an address, "lat, lon" or a map link."""
    from ...core import osm
    from ...scene import sky
    scene = _scene()
    try:
        lat, lon, label = osm.geocode(query)
    except Exception as ex:
        raise Error("找不到这个地点：%s" % ex)
    st = scene.lfsim_site
    st.latitude, st.longitude = lat, lon
    try:
        st.found = label[:200]
    except Exception:
        pass
    sky.set_location(scene, lat, lon)
    return {"latitude": lat, "longitude": lon, "found": label}


_SITE = {"state": "idle", "stage": "", "error": None, "message": "", "t0": 0.0}


def import_site(radius=None, terrain=None, winter=None):
    """Download buildings, trees, roads and terrain around the place, in the background.
    Returns at once; poll site_status until state is "done" or "error"."""
    from ...scene import site
    scene = _scene()
    st = scene.lfsim_site
    if abs(st.latitude) < 1e-9 and abs(st.longitude) < 1e-9:
        raise Error("还没有地点：先 find_place。")
    if not getattr(bpy.app, "online_access", True):
        raise Error("Blender 禁止联网：偏好设置 → 系统 → 网络 → 允许在线访问")
    if _SITE["state"] == "running":
        return site_status()
    if radius is not None:
        st.radius = float(radius)
    if terrain is not None:
        st.terrain = bool(terrain)
    if winter is not None:
        st.winter = bool(winter)
    lat, lon, rad, ter, win = st.latitude, st.longitude, st.radius, st.terrain, st.winter
    stage = ["开始"]
    result = {}
    cache_dir = site.site_cache_dir()
    scene_name = scene.name

    def work():
        try:
            result["data"] = site.download_site(lat, lon, rad, ter, stage, cache_dir)
        except Exception as ex:
            result["error"] = ex

    th = threading.Thread(target=work, daemon=True)
    _SITE.update(state="running", stage=stage, error=None, message="", t0=time.time())
    th.start()

    def poll():
        if th.is_alive():
            return 0.5
        if "error" in result:
            _SITE.update(state="error", error=str(result["error"]))
            return None
        js, elev, dem, warn = result["data"]
        sc = bpy.data.scenes.get(scene_name) or bpy.context.scene
        try:
            msg = site.build_downloaded(sc, lat, lon, rad, win, js, elev, dem)
            _SITE.update(state="done", message=msg + ((" " + warn) if warn else ""))
        except Exception as ex:
            _SITE.update(state="error", error=str(ex))
        return None

    bpy.app.timers.register(poll, first_interval=0.5)
    return site_status()


def site_status():
    s = dict(state=_SITE["state"], error=_SITE["error"], message=_SITE["message"])
    if _SITE["state"] == "running":
        s["stage"] = _SITE["stage"][0] if isinstance(_SITE["stage"], list) else str(_SITE["stage"])
        s["seconds"] = round(time.time() - _SITE["t0"])
    return s


def set_time(date=None, hour=None, weather=None, use_forecast=False, jump=None, air=None):
    """date "YYYY-MM-DD", hour 0–24 (15.5 = 15:30), weather from list_presets("weather") (FORECAST follows
    the fetched forecast's irradiance hour by hour), air = CLEAN | NORMAL | HAZY | VERY_HAZY for sunny skies,
    jump = "NOON" | "GOLDEN" | "SUNSET" | "BLUE" to go straight there."""
    scene = _scene()
    sk = scene.lfsim_sky
    if date:
        y, m, d = (int(v) for v in str(date).split("-"))
        sk.year, sk.month, sk.day = y, m, d
    if hour is not None:
        sk.hour = float(hour)
    if jump:
        bpy.ops.lfsim.sky_time('EXEC_DEFAULT', which=str(jump).upper())
    if weather:
        valid = [k for k, _l, _d in sun.CONDITIONS]
        if weather not in valid:
            raise Error("天气可以是：" + ", ".join(valid))
        sk.condition = weather
    if air:
        from ...core.irradiance import AIR_TL
        if air not in AIR_TL:
            raise Error("air 可以是：" + ", ".join(AIR_TL))
        sk.air = air
    if use_forecast:
        bpy.ops.lfsim.fetch_forecast('EXEC_DEFAULT')
        bpy.ops.lfsim.apply_forecast('EXEC_DEFAULT')
    try:
        bpy.ops.lfsim.sky_apply('EXEC_DEFAULT')
    except Exception:
        pass
    return status()["time"]


def set_building_height(name, height=None, floors=None):
    ob = _obj(name)
    _select(ob)
    kw = {"height": float(height or 15.0)}
    if floors:
        kw["floors"] = int(floors)
    bpy.ops.lfsim.set_building_height('EXEC_DEFAULT', **kw)
    return _desc(ob)
