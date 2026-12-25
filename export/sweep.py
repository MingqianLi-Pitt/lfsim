# SPDX-License-Identifier: GPL-3.0-or-later
"""Time sweep: one small picture every N minutes over several days, laid out
as a grid (across = time, down = date), to pick the best light.

Each cell shows the sun's altitude and an estimate of the face reading and
shutter (scaled from the last real metering by the sky model, so the
estimate is cheap). Days covered by the weather forecast use the forecast
sky; others get a clear row and an overcast row. Renders run one per timer
tick: Blender stays usable and Esc stops the sweep.
"""

import base64
import datetime
import html
import os
import tempfile

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty

from .. import i18n
from ..core import units, expocalc, planning, sun
from . import doc
def _cells(scene, days, h0, h1, step_min, weather):
    from ..scene import forecast
    sk = scene.lfsim_sky
    fc = forecast.stored(scene) if weather == "FORECAST" else None
    start = datetime.date(sk.year, sk.month, max(1, min(sk.day, 28)))
    out = []
    for d in range(days):
        day = start + datetime.timedelta(days=d)
        rows = []
        if fc:
            by_hour = {r["time"][:13]: r for r in fc["rows"]}
            if any(k.startswith(day.isoformat()) for k in by_hour):
                rows.append(("FORECAST", "预报"))
        if not rows:
            rows = [("CLEAR", "晴"), ("OVERCAST", "阴")] if weather != "SCENE" else [(sk.condition, "")]
        for cond, lab in rows:
            hours, h = [], h0
            while h <= h1 + 1e-6:
                c = cond
                if cond == "FORECAST":
                    r = by_hour.get("%sT%02d" % (day.isoformat(), int(h)))
                    c = weather.condition_for(r["cloud"], r.get("pop")) if r else sk.condition
                hours.append((h, c))
                h += step_min / 60.0
            out.append((day, lab, hours))
    return out


def _estimate(scene, hour, cond, horiz_now):
    """(sun altitude, face lux, shutter at the planned aperture) from the last metering."""
    from ..scene import meter
    sk = scene.lfsim_sky
    horiz, alt = planning.horizontal_lux(sk, hour, cond)
    pts = meter.meter_points(scene)
    if not pts or "lfsim_amb_lux" not in pts[0]:
        return alt, None, None
    mp = pts[0]
    amb, nat = mp["lfsim_amb_lux"], mp.get("lfsim_nat_lux", mp["lfsim_amb_lux"])
    lux = max(nat * horiz / max(horiz_now, 1e-6) + (amb - nat), 1e-4)
    t_plan = expocalc.shutter_seconds(scene.lfsim_exp)
    return alt, lux, t_plan * amb / lux


class LFSIM_OT_time_sweep(bpy.types.Operator):
    """Render small pictures every few minutes over several days, side by side, to choose the best light"""
    bl_idname = "lfsim.time_sweep"
    bl_label = "时间扫描"

    days: IntProperty(name="天数", default=3, min=1, max=7)
    hour_from: FloatProperty(name="从几点", default=14.0, min=0.0, max=23.5)
    hour_to: FloatProperty(name="到几点", default=18.5, min=0.0, max=23.9)
    step_min: IntProperty(name="间隔 (分钟)", default=30, min=10, max=120)
    long_side: IntProperty(name="小图长边 (像素)", default=320, min=120, max=800)
    weather: EnumProperty(name="天气", items=(
        ("FORECAST", "用预报 (没有预报的日子晴阴各一排)", ""),
        ("BOTH", "晴、阴各一排", ""),
        ("SCENE", "只用现在设的天气", "")), default="FORECAST")

    _timer = None

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=380)

    def _start(self, context):
        scene = context.scene
        sk, r = scene.lfsim_sky, scene.render
        self._saved = (sk.year, sk.month, sk.day, sk.hour, sk.condition, r.resolution_percentage, r.filepath,
                       scene.cycles.samples, scene.lfsim_preview)
        self._grid = _cells(scene, self.days, self.hour_from, self.hour_to, self.step_min, self.weather)
        self._jobs = [(gi, hi, day, h, c) for gi, (day, _lab, hours) in enumerate(self._grid)
                      for hi, (h, c) in enumerate(hours)]
        self._done = {}
        self._horiz_now = planning.horizontal_lux(sk, sk.hour, sk.condition)[0]   # light at the last metering
        self._dir = tempfile.mkdtemp(prefix="lfsim_sweep_")
        r.resolution_percentage = max(1, min(100, round(100 * self.long_side / max(r.resolution_x, r.resolution_y))))
        scene.cycles.samples = min(scene.cycles.samples, 24)
        scene.lfsim_preview = "FILM"

    def _render_one(self, context):
        scene = context.scene
        gi, hi, day, h, c = self._jobs[len(self._done)]
        sk = scene.lfsim_sky
        sk.year, sk.month, sk.day, sk.condition, sk.hour = day.year, day.month, day.day, c, h
        path = os.path.join(self._dir, "%d_%d.png" % (gi, hi))
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True, scene=scene.name)
        self._done[(gi, hi)] = (path, _estimate(scene, h, c, self._horiz_now), c)

    def _finish(self, context):
        scene = context.scene
        sk, r = scene.lfsim_sky, scene.render
        (sk.year, sk.month, sk.day, sk.hour, sk.condition, r.resolution_percentage, r.filepath,
         scene.cycles.samples, scene.lfsim_preview) = self._saved
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        if context.workspace is not None:
            context.workspace.status_text_set(None)
        path = self._write(scene)
        try:
            import webbrowser
            webbrowser.open("file://" + path)
        except Exception:
            pass
        i18n.report(self, {'INFO'}, "时间扫描完成：%s" % os.path.basename(path))

    def _write(self, scene):
        names = dict((k, v) for k, v, _d in sun.CONDITIONS)
        rows = []
        for gi, (day, lab, hours) in enumerate(self._grid):
            cells = []
            for hi, (h, c) in enumerate(hours):
                got = self._done.get((gi, hi))
                if got is None:
                    cells.append("<td></td>")
                    continue
                path, (alt, lux, t), cond = got
                img = ""
                if os.path.exists(path):
                    with open(path, "rb") as fh:
                        img = '<img src="data:image/png;base64,%s">' % base64.b64encode(fh.read()).decode("ascii")
                info = "%s · 太阳 %.0f° · %s" % (sun.hm(h), alt, names.get(cond, cond))
                if lux is not None:
                    info += "<br>脸前约 %.0f lux · %s" % (lux, units.nominal_shutter_str(t))
                cells.append("<td>%s<div>%s</div></td>" % (img, info))
            rows.append("<tr><th>%s<br>%s</th>%s</tr>" % (day.isoformat(), html.escape(lab), "".join(cells)))
        title = "%s · 时间扫描" % scene.name
        note = html.escape(i18n.tr("快门是按最近一次测光、用天空模型推算的估计值，光圈 %s 不变。拍之前到现场再测一次。")
                           % (units.fstop_str(scene.camera.data.lfsim.f_number) if scene.camera else "—"))
        page = doc.document(title, "<h1>%s</h1><p>%s</p><table>%s</table>" % (html.escape(title), note, "".join(rows)),
                            "body{margin:16px;max-width:none} table{border-collapse:collapse}"
                            " td,th{border:1px solid #ddd;padding:4px;vertical-align:top;font-size:11px;line-height:1.4}"
                            " img{width:%dpx;display:block} th{white-space:nowrap}" % min(self.long_side, 240))
        path = os.path.join(doc.output_dir(), i18n.tr("时间扫描_%s.html") % "".join(
            ch for ch in scene.name if ch.isalnum() or ch in " _-"))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(i18n.html(page))
        return path

    def execute(self, context):
        if context.scene.camera is None:
            i18n.report(self, {'WARNING'}, "场景里还没有相机：先在 ③ 相机里新建大画幅相机")
            return {'CANCELLED'}
        self._start(context)
        if bpy.app.background:
            while len(self._done) < len(self._jobs):
                self._render_one(context)
            self._finish(context)
            return {'FINISHED'}
        self._timer = context.window_manager.event_timer_add(0.1, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'ESC':
            self._finish(context)
            return {'CANCELLED'}
        if event.type != 'TIMER':
            return {'PASS_THROUGH'}
        if len(self._done) >= len(self._jobs):
            self._finish(context)
            return {'FINISHED'}
        self._render_one(context)
        context.workspace.status_text_set(i18n.tr("时间扫描 %d / %d (Esc 停止)") % (len(self._done), len(self._jobs)))
        if len(self._done) >= len(self._jobs):
            context.workspace.status_text_set(None)
        return {'RUNNING_MODAL'}


classes = (
    LFSIM_OT_time_sweep,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
