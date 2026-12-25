# SPDX-License-Identifier: GPL-3.0-or-later
"""Weather forecast for the shoot: Open-Meteo (16 days, hourly cloud cover,
precipitation, wind, snow) and the US National Weather Service (7 days, sky
cover). Turns cloud cover into an LFSim sky condition you can apply."""

import json

import bpy

from .. import i18n

from ..core import sun
from ..core.weather import COND_NAMES, fetch, rows_for_day

UA = "LFSim Blender add-on (large format pre-production; contact via the add-on page)"


def stored(scene):
    raw = scene.get("lfsim_forecast")
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


class LFSIM_OT_fetch_forecast(bpy.types.Operator):
    bl_idname = "lfsim.fetch_forecast"
    bl_label = "获取天气预报"
    bl_description = "Download the hourly forecast (Open-Meteo 16 days, NWS sky cover 7 days) for the sky location"

    def execute(self, context):
        if not getattr(bpy.app, "online_access", True):
            i18n.report(self, {'ERROR'}, "Blender 禁止联网：偏好设置 → 系统 → 网络 → 允许在线访问")
            return {'CANCELLED'}
        s = context.scene.lfsim_sky
        try:
            fc = fetch(s.latitude, s.longitude, sun.utc_offset(s))
        except Exception as ex:
            i18n.report(self, {'ERROR'}, "获取失败：%s" % ex)
            return {'CANCELLED'}
        context.scene["lfsim_forecast"] = json.dumps(fc)
        i18n.report(self, {'INFO'}, "预报已更新 (%d 小时%s)" % (len(fc["rows"]), "，含 NWS 云量" if fc["nws"] else ""))
        return {'FINISHED'}


class LFSIM_OT_apply_forecast(bpy.types.Operator):
    bl_idname = "lfsim.apply_forecast"
    bl_label = "用预报的天气"
    bl_description = "Set the sky condition from the forecast for the scene's date and hour"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        fc = stored(scene)
        if fc is None:
            i18n.report(self, {'ERROR'}, "先获取天气预报")
            return {'CANCELLED'}
        s = scene.lfsim_sky
        h = int(s.hour)
        rows = rows_for_day(fc, s.year, s.month, s.day, h, h)
        if not rows:
            i18n.report(self, {'ERROR'}, "预报里没有 %d-%02d-%02d %02d:00 (预报只覆盖 16 天)" % (s.year, s.month, s.day, h))
            return {'CANCELLED'}
        r = rows[0]
        s.condition = r["cond"]
        i18n.report(self, {'INFO'}, "%s 云量 %s%% → %s" % (r["time"], r.get("nws_cloud", r["cloud"]),
                                                   COND_NAMES[r["cond"]]))
        return {'FINISHED'}


class LFSIM_OT_use_blosm_location(bpy.types.Operator):
    bl_idname = "lfsim.use_blosm_location"
    bl_label = "用导入地图的经纬度"
    bl_description = ("Blosm and BlenderGIS store the map origin's latitude/longitude on the scene: "
                      "use it for the sun and the forecast (scene origin = that point, +Y = north)")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        lat = scene.get("lat", scene.get("latitude"))
        lon = scene.get("lon", scene.get("longitude"))
        if lat is None or lon is None:
            geo = scene.get("crs") or None
            i18n.report(self, {'ERROR'}, "场景里没有 lat/lon 属性 (先用 Blosm 导入地图)")
            return {'CANCELLED'}
        s = scene.lfsim_sky
        s.location = "CUSTOM"
        s.latitude, s.longitude = float(lat), float(lon)
        s.north_offset = 0.0
        i18n.report(self, {'INFO'}, "地点设为 %.5f, %.5f，场景 +Y = 正北" % (lat, lon))
        return {'FINISHED'}


classes = (
    LFSIM_OT_fetch_forecast,
    LFSIM_OT_apply_forecast,
    LFSIM_OT_use_blosm_location,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
