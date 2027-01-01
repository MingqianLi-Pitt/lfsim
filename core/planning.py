# SPDX-License-Identifier: GPL-3.0-or-later
"""Shoot planning rules: light windows, light change, movement steps, the day schedule. No Blender."""
from . import optics, units
from . import sun
import datetime
import math


def horizontal_lux(sk, hour, condition=None):
    d = datetime.datetime(sk.year, sk.month, max(1, min(sk.day, 28)), 0, 0) + datetime.timedelta(hours=hour)
    alt, _az = sun.solar_position(sk.latitude, sk.longitude, d, sun.utc_offset(sk, d))
    if condition and condition != sk.condition:
        md = sun.sky_model(alt, condition, getattr(sk, "air", "NORMAL"), d.timetuple().tm_yday)
    else:
        md = sun.model_for(sk, alt, d)
    lux = md["diffuse_lux"] + (md["beam_lux"] * max(math.sin(math.radians(alt)), 0.0) if sk.use_sun else 0.0)
    return max(lux * sk.calibration, 1e-4), alt


def light_change_per_10min(sk):
    a, _ = horizontal_lux(sk, sk.hour)
    b, _ = horizontal_lux(sk, sk.hour + 10 / 60.0)
    return math.log2(b / a)


def time_window(sk):
    """(start, end, label): when the light stays within 1/3 stop of now,
    or the twilight phase the shot is in."""
    now, alt = horizontal_lux(sk, sk.hour)
    ev = sun.sun_events(sk.latitude, sk.longitude, sun.current_datetime(sk).date(), sun.utc_offset(sk))
    evening = sk.hour > 12
    if -8.0 <= alt <= -4.0:
        lo, hi = (ev["bh_start"][1], ev["bh_end"][1]) if evening else (ev["bh_end"][0], ev["bh_start"][0])
        return min(lo, hi), max(lo, hi), "蓝调时刻"
    t0 = t1 = sk.hour
    step = 5 / 60.0
    while t0 - step > sk.hour - 3 and abs(math.log2(horizontal_lux(sk, t0 - step)[0] / now)) < 1 / 3:
        t0 -= step
    while t1 + step < sk.hour + 3 and abs(math.log2(horizontal_lux(sk, t1 + step)[0] / now)) < 1 / 3:
        t1 += step
    label = "金色时段" if -4.0 < alt <= 6.0 else "光线变化不超过 1/3 档"
    return t0, t1, label


def movement_steps(s):
    """The usual order of work on a view camera, filled with this set-up."""
    steps = ["架三脚架，相机调水平（前后组都归零），装 %s，打开快门和光圈" % optics.lens_label(s)]
    e = optics.bellows_draw(s)
    steps.append("皮腔拉到约 %.0f mm，粗对焦到 %.1f m" % (e, s.focus_distance))
    mv = []
    if s.front_rise:
        mv.append("前组%s %.0f mm" % ("升" if s.front_rise > 0 else "降", abs(s.front_rise)))
    if s.front_shift:
        mv.append("前组向%s移 %.0f mm" % ("右" if s.front_shift > 0 else "左", abs(s.front_shift)))
    if s.rear_rise:
        mv.append("后组%s %.0f mm" % ("升" if s.rear_rise > 0 else "降", abs(s.rear_rise)))
    if s.rear_shift:
        mv.append("后组向%s移 %.0f mm" % ("右" if s.rear_shift > 0 else "左", abs(s.rear_shift)))
    if mv:
        steps.append("构图：" + "，".join(mv) + "（保持竖线垂直）")
    tm = []
    if s.front_tilt:
        tm.append("前组%s %.1f°" % ("前俯" if s.front_tilt > 0 else "后仰", abs(s.front_tilt)))
    if s.front_swing:
        tm.append("前组向%s摇 %.1f°" % ("右" if s.front_swing > 0 else "左", abs(s.front_swing)))
    if s.rear_tilt:
        tm.append("后组俯仰 %.1f°" % s.rear_tilt)
    if s.rear_swing:
        tm.append("后组摇摆 %.1f°" % s.rear_swing)
    if tm:
        steps.append("焦平面：" + "，".join(tm) + "；近处对焦 → 远处对焦，来回几次")
    else:
        steps.append("精对焦：放大镜看被摄者的眼睛")
    steps.append("看毛玻璃四角（切角处）有没有暗角；移轴后像场是否够")
    near, _f, far = optics.dof_center(s)
    steps.append("收光圈到 %s 预览景深（%s – %s），确认后锁紧所有旋钮" % (
        units.fstop_str(s.f_number), "%.1f m" % near if near else "∞", "%.1f m" % far if far else "∞"))
    return steps


def _walk_minutes(a, b):
    """Walking time between two locations (straight line × 1.3 at 1.2 m/s)."""
    lat = math.radians((a["lat"] + b["lat"]) / 2)
    dx = math.radians(b["lon"] - a["lon"]) * math.cos(lat) * 6371000.0
    dy = math.radians(b["lat"] - a["lat"]) * 6371000.0
    return math.hypot(dx, dy) * 1.3 / 1.2 / 60.0


def schedule_html(entries):
    import html as _h
    es = sorted(entries, key=lambda e: (e["date"], e["hour"] if e["hour"] is not None else 99))
    rows = []
    prev = None
    blue = {}
    for e in es:
        if e["hour"] is not None and e.get("bh_start") is not None and e["bh_start"] <= e["hour"] <= e["bh_end"]:
            blue.setdefault(e["date"], []).append(e)
    for e in es:
        warn = ""
        if prev is not None and prev["date"] == e["date"] and prev["hour"] is not None and e["hour"] is not None:
            gap = (e["hour"] - prev["hour"]) * 60
            walk = 0.0
            if prev.get("scene") != e.get("scene"):
                walk = _walk_minutes(prev, e)
            need = 20 + walk
            if gap < need:
                warn = ("距上一镜只有 %.0f 分钟：换地点步行约 %.0f 分钟，加上架机布光约 20 分钟" % (gap, walk)
                        if walk else "距上一镜只有 %.0f 分钟：大画幅换机位+布光通常要 20–40 分钟" % gap)
        group = blue.get(e["date"], [])
        if len(group) > 1 and e is group[0]:
            mins = (group[0]["bh_end"] - group[0]["bh_start"]) * 60
            if len(group) * 20 > mins:
                warn = (warn + "；" if warn else "") + "蓝调只有约 %.0f 分钟，排了 %d 个镜头，来不及" % (mins, len(group))
        if e["hour"] is not None and e["bh_end"] is not None and e["hour"] > e["bh_end"]:
            warn = (warn + "；" if warn else "") + "已过蓝调结束 (%s)" % sun.hm(e["bh_end"])
        rows.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td></tr>" % (
            _h.escape(e["date"]), sun.hm(e["hour"]) if e["hour"] is not None else "—", _h.escape(e["name"]),
            _h.escape(e["cond"]), _h.escape(e["exp"]), e["sheets"], _h.escape(warn)))
        prev = e
    return ('<table class="lt"><tr><th>日期</th><th>时间</th><th>镜头</th><th>天气</th><th>曝光</th><th>张数</th>'
            '<th>提醒</th></tr>%s</table>' % "".join(rows))
