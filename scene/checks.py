# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene checks shared by the overview and the plan export: warnings and status lines."""
from .colls import ROLE
from ..core import expocalc, optics, units, weather


def collect_warnings(scene):
    from . import camera as lfcam, sky, meter, forecast
    out = []
    cam = scene.camera
    if cam is not None and cam.type == 'CAMERA' and lfcam.is_lfsim(cam.data):
        out += [("相机", w) for w in optics.camera_warnings(cam.data.lfsim)]
    hits = scene.get("lfsim_frame_hits")
    if hits:
        out.append(("入镜", "、".join(list(hits)[:3]) + (" 等" if len(hits) > 3 else "") + " 在画面里"))
    for ob in meter.meter_points(scene):
        dev = ob.get("lfsim_dev_stops")
        if dev is not None and abs(dev) >= 0.33:
            out.append(("曝光", "%s：%s %.1f 档" % (ob.name, "过曝" if dev > 0 else "欠曝", abs(dev))))
    zs = scene.get("lfsim_zone_stats")
    if zs:
        if zs["over"] > 2:
            out.append(("曝光", "画面 %.0f%% 高光超出胶片宽容度" % zs["over"]))
        if zs["under"] > 15:
            out.append(("曝光", "画面 %.0f%% 暗部会死黑" % zs["under"]))
    es = scene.lfsim_exp
    t = expocalc.shutter_seconds(es)
    if t >= 0.25 and any(o.get(ROLE) == "PERSON" and o.visible_get() and o.name.find("杆上") < 0
                         and o.name.find("地面人物") < 0 for o in scene.objects):
        out.append(("快门", "%s：人会动，叫被摄者靠稳或换更快的快门" % units.shutter_str(t)))
    r = expocalc.reciprocity(es)
    if r >= 1.0:
        out.append(("快门", "倒易律要加 %.1f 档，色偏也会明显" % r))
    sk = scene.lfsim_sky
    if sk.enabled:
        alt, _az, _md = sky.state(scene)
        if alt < -8:
            out.append(("天空", "太阳在地平线下 %.0f°：蓝调已结束" % -alt))
        fc = forecast.stored(scene)
        if fc:
            sm = weather.day_summary(weather.rows_for_day(fc, sk.year, sk.month, sk.day, 7, 18))
            out += [("天气", a) for a in weather.advice(sm)]
    return out
