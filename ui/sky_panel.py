# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panels: ② time and weather."""
from ..scene.forecast import stored
from ..scene.sky import state
from ..core.sun import current_datetime, hm, is_dst, sun_events, utc_offset
from ..core.weather import AGREE, COND_NAMES, advice, day_summary, rows_for_day
import bpy
from ..scene import library
import math
from ..core import units
import datetime as _dt


class LFSIM_PT_sky(bpy.types.Panel):
    bl_order = 3
    bl_label = "② 时间和天气"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        scene = context.scene
        s = scene.lfsim_sky
        lay = self.layout
        if not s.enabled:
            lay.operator("lfsim.sky_apply", icon='WORLD')
        col = lay.column(align=True)
        row = col.row(align=True)
        row.prop(s, "year")
        row.prop(s, "month")
        row.prop(s, "day")
        col.prop(s, "hour")
        row = col.row(align=True)
        for w, t in (("NOON", "正午"), ("GOLDEN", "金色"), ("SUNSET", "日落"), ("BLUE", "蓝调")):
            row.operator("lfsim.sky_time", text=t).which = w
        col = lay.column(align=True)
        col.prop(s, "condition")
        if s.condition in {"CLEAR", "LIGHT_OVERCAST"}:
            col.prop(s, "air")
        col.prop(s, "ground")
        alt, az, md = state(scene)
        box = lay.box().column(align=True)
        box.label(text="%s · 太阳高度 %.1f° 方位 %.0f°" % (hm(s.hour), alt, az))
        if md.get("forecast_missing"):
            box.label(text="预报里没有这个时间 (或还没获取)：先按阴天算", icon='ERROR')
        elif md.get("forecast"):
            f = md["forecast"]
            if f.get("near_horizon"):
                box.label(text="预报 · 太阳很低：按云量估计", icon='INFO')
            else:
                box.label(text="预报 · 直射 %.0f W/m² · 散射 %.0f W/m² · 晴朗度 %.1f" % (
                    f["dni"], f["dhi"], f["clearness"]))
            if f.get("haze_cut"):
                box.label(text="预报有霾：直射减 %.0f W/m²" % f["haze_cut"])
            if f.get("agree"):
                sp = f.get("spread") or {}
                box.label(text="%s (云量差 %d%%，直射差 %d W/m²)" % (
                    AGREE[f["agree"]], int(sp.get("cloud", 0)), int(sp.get("dni", 0))),
                    icon={"GOOD": 'CHECKMARK', "SOME": 'INFO', "POOR": 'ERROR'}[f["agree"]])
            ch = f.get("change")
            if ch and ((ch.get("cloud") is not None and abs(ch["cloud"]) >= 10)
                       or (ch.get("dni") is not None and abs(ch["dni"]) >= 80)):
                box.label(text="比上次获取 (%s)：云量 %+d%%，直射 %+d W/m²" % (
                    ch.get("since") or "?", int(ch.get("cloud") or 0), int(ch.get("dni") or 0)), icon='INFO')
        horiz = md["diffuse_lux"] + md["beam_lux"] * max(math.sin(math.radians(alt)), 0)
        horiz *= s.calibration
        box.label(text="水平照度约 %.0f lux · 入射 EV %.1f" % (
            horiz, units.ev100_from_lux(horiz, scene.lfsim_exp.meter_c)))
        ev = sun_events(s.latitude, s.longitude, current_datetime(s).date(), utc_offset(s))
        box.label(text="日出 %s · 日落 %s" % (hm(ev["sunrise"][0]), hm(ev["sunrise"][1])))
        box.label(text="金色时段到 %s · 蓝调 %s – %s" % (
            hm(ev["golden_end"][1]), hm(ev["bh_start"][1]), hm(ev["bh_end"][1])))
        if not s.tz_name and abs(s.latitude) < 1e-6 and abs(s.longitude) < 1e-6:
            box.label(text="还没设地点：先在 ① 里找地点", icon='ERROR')


class LFSIM_PT_sky_advanced(bpy.types.Panel):
    bl_order = 9
    bl_parent_id = "LFSIM_PT_sky"
    bl_label = "高级"
    bl_options = {'DEFAULT_CLOSED'}
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        s = context.scene.lfsim_sky
        lay = self.layout
        lay.prop(s, "enabled")
        col = lay.column(align=True)
        col.prop(s, "latitude")
        col.prop(s, "longitude")
        col.prop(s, "tz_name")
        if s.tz_name:
            col.label(text="这天是 UTC%+.1f%s" % (utc_offset(s), "（夏令时）" if is_dst(s) else ""))
        else:
            col.prop(s, "utc_offset")
        col = lay.column(align=True)
        col.prop(s, "use_sun")
        col.prop(s, "north_offset")
        col.prop(s, "calibration")
        k = library.load().get("sky_factor", {}).get(s.condition)
        if k:
            col.operator("lfsim.use_sky_factor", text="用复盘得到的校准 (×%.2f)" % k, icon='DRIVER')
        lay.label(text="照度是模型估计值，可以用实测校准", icon='INFO')


class LFSIM_PT_forecast(bpy.types.Panel):
    bl_order = 1
    bl_parent_id = "LFSIM_PT_sky"
    bl_options = {'DEFAULT_CLOSED'}
    bl_label = "天气预报"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        scene = context.scene
        lay = self.layout
        row = lay.row(align=True)
        row.operator("lfsim.fetch_forecast", icon='URL')
        row.operator("lfsim.apply_forecast", icon='WORLD')
        lay.operator("lfsim.use_blosm_location", icon='WORLD_DATA')
        lay.prop(scene, "lfsim_north_arrow")
        fc = stored(scene)
        if fc is None:
            lay.label(text="还没有预报 (需要联网)")
            return
        lay.label(text="更新于 %s%s" % (fc["fetched"], " · NWS+Open-Meteo" if fc["nws"] else " · Open-Meteo"))
        if "models" in fc.get("extras", ()):
            lay.label(text="对比 ECMWF · GFS · ICON")
        s = scene.lfsim_sky
        base = _dt.date(s.year, s.month, s.day)
        for k in range(4):
            d = base + _dt.timedelta(days=k)
            rows = rows_for_day(fc, d.year, d.month, d.day, 7, 18)
            sm = day_summary(rows)
            box = lay.box().column(align=True)
            if sm is None:
                box.label(text="%s：超出预报范围" % d.isoformat())
                continue
            box.label(text="%s  %s · 云量 %.0f%% · 降水 %d%% · 阵风 %.0f km/h · %.0f~%.0f°C" % (
                d.strftime("%m-%d"), COND_NAMES[sm["cond"]], sm["cloud"] or 0, sm["pop"], sm["gust"],
                sm["tmin"], sm["tmax"]))
            line = []
            for r in rows:
                if int(r["time"][11:13]) % 2 == 1:
                    line.append("%s:%s" % (r["time"][11:13], COND_NAMES[r["cond"]]))
            box.label(text="  ".join(line))
            if sm.get("agree"):
                box.label(text=AGREE[sm["agree"]], icon={"GOOD": 'CHECKMARK', "SOME": 'INFO', "POOR": 'ERROR'}[sm["agree"]])
            for a in advice(sm):
                box.label(text=a, icon='ERROR')


classes = (
    LFSIM_PT_sky,
    LFSIM_PT_sky_advanced,
    LFSIM_PT_forecast,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
