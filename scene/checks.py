# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene checks shared by the overview and the plan export: warnings and status lines."""
import bpy
from .colls import ROLE
from ..core import expocalc, optics, units, weather


def _emissive(mat):
    if mat is None or not mat.use_nodes or mat.name.startswith("LFSim") or mat.get("lfsim_haze"):
        return False
    for n in mat.node_tree.nodes:
        if n.bl_idname == 'ShaderNodeEmission':
            st = n.inputs.get("Strength")
            if st is not None and (st.is_linked or st.default_value > 0.0):
                return True
        elif n.bl_idname == 'ShaderNodeBsdfPrincipled':
            st, col = n.inputs.get("Emission Strength"), n.inputs.get("Emission Color")
            if st is not None and col is not None and (st.is_linked or st.default_value > 0.0) and \
                    (col.is_linked or max(col.default_value[:3]) > 0.0):
                return True
    return False


def physical_warnings(scene):
    """Cached between scene changes: the overview header asks on every redraw, and the scan walks
    every object and material."""
    from .meter import PHYS_CACHE as cache        # cleared with the meter's keys on every scene change
    key = (scene.name, len(scene.objects), scene.camera.name if scene.camera else "",
           scene.world.name if scene.world else "", len(bpy.data.materials))
    w = cache.get(key)
    if w is None:
        w = cache[key] = _physical_warnings(scene)
    return list(w)


def _physical_warnings(scene):
    """Things in the scene that don't take part in the physical simulation, so a render of it is
    not an exposure reference (display scenes with ordinary cameras, lights or glowing materials)."""
    from . import camera as lfcam
    out = []
    cam = scene.camera
    if cam is not None and not (cam.type == 'CAMERA' and lfcam.is_lfsim(cam.data)):
        out.append("当前相机「%s」是普通相机：构图、移轴、景深不按大画幅算" % cam.name)
    plain = [o.name for o in scene.objects if o.type == 'LIGHT' and o.get(ROLE) != "SUN" and o.visible_get()
             and not getattr(getattr(o.data, "lfsim", None), "head", "")]
    if plain:
        out.append("普通 Blender 灯不参与测光、不按真实输出：%s" % "、".join(plain[:3]) + (" 等" if len(plain) > 3 else ""))
    glow = sorted({o.name for o in scene.objects if o.type == 'MESH' and o.visible_get() and not o.hide_render
                   and any(_emissive(s.material) for s in o.material_slots)})
    if glow:
        out.append("自发光材质会让亮度不真实：%s" % "、".join(glow[:3]) + (" 等" if len(glow) > 3 else ""))
    if scene.lfsim_sky.enabled and scene.world is not None and not scene.world.get("lfsim_sky"):
        out.append("天空「%s」不是 LFSim 的天空：环境光不按真实天空算" % scene.world.name)
    sp = [o for o in scene.objects if o.get(ROLE) == "SITE_SPLAT" and o.visible_get()]
    if sp:
        floors = {o.get("lfsim_splat_floor") for o in scene.objects if o.get("lfsim_splat_floor")}
        out.append("泼溅场地只是背景：不挡光、不反光、亮度不是实测，测光不计它%s" %
                   ("" if all(o.name in floors for o in sp) else "；要地面反光请加一块会反光的地面"))
    cams = [o for o in scene.objects if o.type == 'CAMERA']
    shared = sorted({o.name for o in cams if sum(1 for c in cams if c.data == o.data) > 1})
    if shared:
        out.append("这些相机共用同一份相机数据，改一台的对焦、移轴会改到另一台：%s" % "、".join(shared[:4]))
    return out


def collect_warnings(scene):
    from . import camera as lfcam, sky, meter, forecast
    out = [("测光可信度", w) for w in physical_warnings(scene)]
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
    if (scene.get("lfsim_sky_state") or {}).get("forecast_missing"):
        out.append(("天空", "天气选了按预报，但预报里没有这个时间：现在按阴天算 (先获取预报，预报只有 16 天)"))
    _f = (scene.get("lfsim_sky_state") or {}).get("forecast") or {}
    if _f.get("agree") == "POOR":
        _sp = _f.get("spread") or {}
        out.append(("天空", "这个时间三家天气模型分歧很大 (云量差 %d%%)：光线可能和模拟完全不一样，准备阴晴两套方案"
                    % int(_sp.get("cloud", 0))))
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
