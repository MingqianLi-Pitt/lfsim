# SPDX-License-Identifier: GPL-3.0-or-later
"""Comparison contact sheet: render the current shot at several times of
day or under several weathers, with a meter reading for each frame, to
choose the moment before going out."""

import html
import math
import os

import bpy
from ..scene import refresh

from .. import i18n

from ..scene.colls import active as _colls_active
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from ..core import units, expocalc, sun
from . import doc
from . import previews


def _variants(op, scene):
    s = scene.lfsim_sky
    if op.mode == 'TIME':
        out = []
        h = op.start_hour
        while h <= op.end_hour + 1e-6 and len(out) < 24:
            out.append(("time", h))
            h += op.step_minutes / 60.0
        return out
    if op.mode == 'WEATHER':
        return [("cond", c) for c in ("CLEAR", "LIGHT_OVERCAST", "OVERCAST", "HEAVY_OVERCAST")]
    # POWER: the active light at several power levels
    return [("power", p) for p in (0.0, -1.0, -2.0, -3.0, -4.0, -5.0) ]


def _label(kind, val):
    if kind == "time":
        return sun.hm(val)
    if kind == "cond":
        return dict((k, v) for k, v, _d in sun.CONDITIONS)[val]
    return "功率 " + units.fraction_str(val)


class LFSIM_OT_compare(bpy.types.Operator):
    bl_idname = "lfsim.compare"
    bl_label = "对比渲染"
    bl_description = ("Render the current shot at several times, weathers or light powers, "
                      "meter each one, and write a contact sheet")

    mode: EnumProperty(name="对比", items=[
        ('TIME', "时间", "Several times of the same day"),
        ('WEATHER', "天气", "Clear, thin cloud, overcast, heavy overcast"),
        ('POWER', "灯光功率", "The active LFSim light at full to 1/32 power")], default='TIME')
    start_hour: FloatProperty(name="开始", default=16.5, min=0, max=24, step=25)
    end_hour: FloatProperty(name="结束", default=17.9, min=0, max=24, step=25)
    step_minutes: IntProperty(name="间隔 (分钟)", default=10, min=2, max=120)
    auto_exposure: BoolProperty(name="每张按测光重新曝光 (调快门)", default=True,
                                description=("Change the shutter speed for each frame to the meter's "
                                             "recommendation, like a photographer would; off = fixed exposure"))
    long_side: IntProperty(name="长边 (px)", default=420, min=120, max=2000)
    samples: IntProperty(name="采样", default=48, min=4, max=4096)

    def invoke(self, context, event):
        s = context.scene.lfsim_sky
        ev = sun.sun_events(s.latitude, s.longitude, sun.current_datetime(s).date(), sun.utc_offset(s))
        sunset = ev["sunrise"][1]
        if sunset:
            self.start_hour = round((sunset - 1.0) * 4) / 4
            self.end_hour = round((ev["bh_end"][1] or sunset + 0.7) * 6) / 6
        return context.window_manager.invoke_props_dialog(self, width=340)

    def execute(self, context):
        from ..scene import exposure, meter, sky
        scene = context.scene
        if scene.camera is None:
            return {'CANCELLED'}
        light = _colls_active(context)
        if self.mode == 'POWER' and (light is None or light.type != 'LIGHT' or not light.data.lfsim.head):
            i18n.report(self, {'ERROR'}, "灯光功率对比：先选中一盏 LFSim 灯")
            return {'CANCELLED'}
        s = scene.lfsim_sky
        es = scene.lfsim_exp
        saved = dict(hour=s.hour, cond=s.condition, enabled=s.enabled,
                     custom=es.use_custom_shutter, cshut=es.custom_shutter,
                     power=light.data.lfsim.power_stops if self.mode == 'POWER' else None,
                     samples=scene.cycles.samples)
        base_t = expocalc.shutter_seconds(es)
        pts = meter.meter_points(scene)
        out_dir = os.path.join(doc.output_dir(), "compare")
        os.makedirs(out_dir, exist_ok=True)
        cells = []
        try:
            s.enabled = True
            scene.cycles.samples = self.samples
            es.custom_shutter = base_t
            es.use_custom_shutter = True
            for i, (kind, val) in enumerate(_variants(self, scene)):
                if kind == "time":
                    s.hour = val
                elif kind == "cond":
                    s.condition = val
                else:
                    light.data.lfsim.power_stops = val
                es.custom_shutter = base_t
                info = {"label": _label(kind, val)}
                alt, az, md = sky.state(scene)
                info["alt"] = alt
                if pts:
                    amb, fl, n_rec = meter.measure_point(scene, pts[0], 128)
                    n_cur, _bf = exposure.aperture(scene)
                    info["amb"] = amb
                    info["nat"] = pts[0].get("lfsim_nat_lux", amb)
                    info["dev"] = 2.0 * math.log2(n_rec / n_cur)
                    if self.auto_exposure:
                        t_new = base_t * 2.0 ** (-info["dev"])
                        t_new = max(1 / 1000, min(3600.0, t_new))
                        es.custom_shutter = t_new
                        info["dev_after"] = info["dev"] + math.log2(t_new / base_t)
                info["t"] = expocalc.shutter_seconds(es)
                png = previews.render_png(scene, self.long_side)
                if png:
                    dst = os.path.join(out_dir, "c%02d.png" % i)
                    try:
                        if os.path.exists(dst):
                            os.remove(dst)
                        os.replace(png, dst)
                    except OSError:
                        dst = png
                    info["img"] = doc.b64(dst)
                cells.append(info)
        finally:
            s.hour = saved["hour"]
            s.condition = saved["cond"]
            s.enabled = saved["enabled"]
            es.custom_shutter = saved["cshut"]
            es.use_custom_shutter = saved["custom"]
            scene.cycles.samples = saved["samples"]
            if saved["power"] is not None:
                light.data.lfsim.power_stops = saved["power"]
            sky.apply(scene)
            refresh.exposure(scene)
        n, _bf = exposure.aperture(scene)
        title = "%s · %s对比" % (scene.lfsim_shot.name, {"TIME": "时间", "WEATHER": "天气", "POWER": "功率"}[self.mode])
        figs = []
        for c in cells:
            lines = ["<b>%s</b>" % html.escape(c["label"]), "太阳 %.1f°" % c["alt"]]
            if "amb" in c:
                lines.append("脸部 %.1f lux · EV %.1f" % (c["amb"], units.ev100_from_lux(c["amb"], es.meter_c)))
                if c.get("nat") is not None and c["amb"] > c["nat"] * 1.02:
                    lines.append("自然光 %.1f lux" % c["nat"])
            lines.append("%s · %s" % (units.fstop_str(n), units.shutter_str(c["t"])))
            if "dev" in c and not self.auto_exposure:
                d = c["dev"]
                lines.append("正确" if abs(d) < 0.17 else ("过曝 %.1f 档" % d if d > 0 else "欠曝 %.1f 档" % -d))
            img = '<img src="data:image/png;base64,%s">' % c["img"] if "img" in c else ""
            figs.append("<figure>%s<figcaption>%s</figcaption></figure>" % (img, "<br>".join(lines)))
        sub = "胶片 %s · %s" % (units.FILMS[es.film][0], "每张按测光调快门" if self.auto_exposure else "固定曝光")
        page = doc.document(title, '<h1>%s</h1><div class="sub">%s</div><div class="g">%s</div>' % (
            html.escape(title), html.escape(sub), "".join(figs)),
            ".g{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}"
            " figure{margin:0} img{width:100%;border:1px solid #ccc} figcaption{font-size:12px;line-height:1.5}")
        path = os.path.join(doc.output_dir(), i18n.tr("对比_%s.html") % self.mode.lower())
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(i18n.html(page))
        scene["lfsim_compare_path"] = path
        i18n.report(self, {'INFO'}, path)
        if not bpy.app.background:
            bpy.ops.wm.url_open(url="file:///" + path.replace("\\", "/").lstrip("/"))
        return {'FINISHED'}


classes = (
    LFSIM_OT_compare,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
