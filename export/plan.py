# SPDX-License-Identifier: GPL-3.0-or-later
"""Shooting plan (拍摄方案). One Blender scene = one location. After the
set-ups are fine-tuned in Blender, every saved shot of the scene becomes a
section of the location's plan; all locations together make the project
plan with the schedule and the total gear list.

Per shot: overview and time window, how fast the light changes, floor
plan and side view, camera with the order of movements, every light,
exposure (planned + clear / overcast alternatives), previews (film, false
colour, ground glass), the on-site procedure, risks, holder log, gear."""

import datetime
import json
import math
import os

import bpy
from ..scene.colls import ROLE

from ..scene import gravity
from .. import i18n
from bpy.props import BoolProperty, IntProperty

from ..core import units, expocalc, optics, planning, sun
from ..core.planning import light_change_per_10min, movement_steps, time_window
from . import doc
from . import sections
from .doc import E
from .previews import render_previews
from .sections import kv, table, exposure_alternatives, light_rows, risks, side_view_svg


# ---------------------------------------------------------------------------
# Light over time
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Camera
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Side view (heights)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Lights as on-site instructions
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Exposure alternatives
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Previews
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Plan sections
# ---------------------------------------------------------------------------


def shot_section(scene, title, opts):
    from ..scene import camera as lfcam, exposure, meter
    subj, subj_name = sections.subject(scene)
    sk = scene.lfsim_sky
    es = scene.lfsim_exp
    sh = scene.lfsim_shot
    cam = scene.camera
    parts = ['<section class="shot"><h2 class="st">%s</h2>' % E(title)]
    # 1 overview
    ov = []
    if sk.enabled:
        t0, t1, lab = time_window(sk)
        cond = dict((k, v) for k, v, _d in sun.CONDITIONS)[sk.condition]
        ov += [("日期 / 时间", "%04d-%02d-%02d %s" % (sk.year, sk.month, sk.day, sun.hm(sk.hour))),
               ("时间窗口", "%s – %s（%s）" % (sun.hm(t0), sun.hm(t1), lab)),
               ("光线变化", "每 10 分钟 %+.1f 档" % light_change_per_10min(sk)),
               ("天气假设", cond)]
    people = [o for o in scene.objects if o.get(ROLE) == "PERSON" and not o.hide_render
              and not o.name.startswith(("杆上", "地面"))]
    ov.append(("被摄者", "、".join("%s (%.2f m)" % (o.name, o.get("lfsim_height", 0)) for o in people) or subj_name))
    if sh.notes:
        ov.append(("想要的效果", sh.notes))
    parts.append("<h3>1 概况</h3>" + kv(ov))
    # 2 plans
    parts.append('<h3>2 机位图</h3><div class="grid"><div>%s</div><div>%s</div></div>' % (
        sections.floor_plan_svg(scene, subj), side_view_svg(scene, subj)))
    # 3 camera
    n, bf = exposure.aperture(scene)
    t = expocalc.shutter_seconds(es)
    if cam is not None and lfcam.is_lfsim(cam.data):
        s = cam.data.lfsim
        e = optics.bellows_draw(s)
        near, _f, far = optics.dof_center(s)
        crow = [("画幅", "%s · %s" % (optics.FORMATS[s.film_format][0], "竖幅" if s.orientation == 'PORTRAIT' else "横幅")),
                ("镜头", optics.lens_label(s)),
                ("相机位置", "离被摄者 %.1f m，镜头离地 %.2f m" % ((cam.matrix_world.translation - subj).length,
                                                         gravity.height_above_ground(scene, cam))),
                ("对焦 / 皮腔", "%.1f m · %.0f mm (+%.1f 档)" % (s.focus_distance, e, math.log2(bf))),
                ("景深", "%s – %s" % ("%.1f m" % near if near else "∞", "%.1f m" % far if far else "∞"))]
        parts.append("<h3>3 相机</h3>" + kv(crow) + "<ol>%s</ol>" % "".join(
            "<li>%s</li>" % E(x) for x in movement_steps(s)))
    # 4 lights
    rows, lsteps = light_rows(scene, subj)
    parts.append("<h3>4 布光</h3>" + (table(rows, ["编号", "灯头", "附件 / 面", "输出", "位置", "色温", "支撑"])
                                    if rows else "<p>只用自然光。</p>"))
    # 5 exposure
    erows = [("计划曝光", "%s · %s · %s ISO %d" % (units.fstop_str(n), units.shutter_str(t),
                                                 units.FILMS[es.film][0], es.iso))]
    if math.log2(bf) >= 0.05:
        erows.append(("皮腔补偿", "+%.1f 档（已算进去）" % math.log2(bf)))
    flt = [units.LENS_FILTERS[f][0] for f in (es.filter1, es.filter2) if f != "NONE"]
    if flt:
        erows.append(("滤镜", "%s（+%.2f 档已算）" % ("、".join(flt), expocalc.filter_loss_stops(es))))
    r = expocalc.reciprocity(es)
    if r > 0.01:
        erows.append(("倒易律", "+%.2f 档（已算）" % r))
    for ob in meter.meter_points(scene):
        if "lfsim_amb_lux" in ob:
            dev = ob.get("lfsim_dev_stops", 0.0)
            erows.append(("测光 · " + ob.name, "%.0f lux，建议 %s%s" % (
                ob["lfsim_amb_lux"], units.fstop_str(ob["lfsim_rec_n"]),
                "（当前正确）" if abs(dev) < 0.17 else "（当前%s %.1f 档）" % ("过曝" if dev > 0 else "欠曝", abs(dev)))))
            rep = meter.colour_report(scene, ob)
            if rep:
                erows.append(("色温 · " + ob.name, "；".join(rep["lines"])))
    alts = opts.get("alts", [])
    for lab, amb, rec, t_eq, has_flash in alts:
        erows.append(("备选 · " + lab, "约 %.0f lux：%s 用 %s，或快门不变用 %s%s" % (
            amb, units.fstop_str(n), units.shutter_str(t_eq), units.fstop_str(rec),
            "（闪光部分不随快门变）" if has_flash else "")))
    face = next((ob for ob in meter.meter_points(scene) if "lfsim_amb_lux" in ob), None)
    if face is not None:
        L = face["lfsim_amb_lux"]
        conv = " · ".join("%s %.0f lux → %s" % (lab, L * 2.0 ** d, units.nominal_shutter_str(t * 2.0 ** -d))
                          for d, lab in ((-1, "暗 1 档"), (-2 / 3, "暗 2/3"), (-1 / 3, "暗 1/3"),
                                         (1 / 3, "亮 1/3"), (2 / 3, "亮 2/3"), (1, "亮 1 档")))
        erows.append(("现场读数不一样时 (%s 不变)" % units.fstop_str(n), conv))
    zs = scene.get("lfsim_zone_stats")
    if zs:
        erows.append(("画面亮度", "中位 %+.1f 档；高光超出 %.0f%%，暗部超出 %.0f%%" % (zs["median"], zs["over"], zs["under"])))
    parts.append("<h3>5 曝光</h3>" + kv(erows))
    # 6 previews
    pv = opts.get("previews", {})
    if pv:
        cap = {"FILM": "胶片效果（%s）" % units.FILMS[es.film][0], "FALSE": "伪色曝光图", "GG": "毛玻璃（全开对焦时）"}
        parts.append('<h3>6 预览</h3><div class="imgs3">%s</div>' % "".join(
            '<figure><img src="data:image/png;base64,%s"><figcaption>%s</figcaption></figure>' % (
                doc.b64(p), cap[m]) for m, p in pv.items()))
    # 7 procedure
    proc = ["到场，确认天气和计划是否一致（不一致就用备选曝光）"]
    proc += movement_steps(cam.data.lfsim)[:1] if cam is not None and lfcam.is_lfsim(cam.data) else []
    proc += lsteps
    proc.append("测光：在被摄者脸前测入射光，对照第 5 节")
    proc += sections.checklist(scene)
    parts.append('<h3>7 现场流程</h3><ol class="ck">%s</ol>' % "".join("<li>☐ %s</li>" % E(x) for x in proc))
    # 8 risks
    parts.append("<h3>8 风险与预案</h3><ul>%s</ul>" % "".join("<li>%s</li>" % E(x) for x in risks(scene, alts)))
    parts.append("<h3>片夹记录（计划 %d 张）</h3>%s" % (sh.sheets, sections.holder_log(sh.sheets, sh.bracket)))
    parts.append("<h3>本镜器材</h3>%s</section>" % sections.inventory_html(sections.inventory(scene)))
    return "".join(parts)


def scene_shots(scene):
    return [(it.name, json.loads(it.data)) for it in scene.lfsim_shots]


def build_scene_plan(scene, previews=True, alternatives=True, long_side=640, collect=None):
    """HTML sections for one location (scene). collect: list to append
    (schedule entry, inventory) for the project summary."""
    from ..scene import shots
    parts = []
    entries = scene_shots(scene)
    current = shots.capture(scene)
    loc = location_info(scene)
    head = '<section class="loc"><h1>%s</h1>%s</section>' % (E(scene.name), loc)
    try:
        todo = entries or [(scene.lfsim_shot.name, None)]
        for name, data in todo:
            if data is not None:
                shots.restore(scene, data)
                scene.lfsim_shot.name = name
            from ..scene import meter
            for mp in meter.meter_points(scene):
                meter.measure_point(scene, mp, 128)
            opts = {}
            if alternatives:
                opts["alts"] = exposure_alternatives(scene)
            if previews and scene.camera is not None:
                opts["previews"] = render_previews(scene, long_side)
            parts.append(shot_section(scene, "%s · %s" % (scene.name, name), opts))
            if collect is not None:
                collect.append((shots.schedule_entry(scene, "%s · %s" % (scene.name, name)),
                                sections.inventory(scene)))
    finally:
        shots.restore(scene, current)
    return head + "".join(parts)


def location_info(scene):
    """Scouting notes of the location, if the project module has them."""
    li = getattr(scene, "lfsim_loc", None)
    rows = []
    sk = scene.lfsim_sky
    if sk.enabled:
        rows.append(("地点", "%.5f, %.5f" % (sk.latitude, sk.longitude)))
    if li is not None:
        for k, lab in (("address", "怎么去"), ("access", "许可 / 限制"), ("power", "电源"),
                       ("best_time", "最佳时间"), ("notes", "勘景笔记")):
            v = getattr(li, k, "")
            if v:
                rows.append((lab, v))
    return kv(rows) if rows else ""


CSS_EXTRA = """
h1{font-size:24px} h2.st{font-size:19px;margin-top:30px;background:#333;color:#fff;padding:6px 10px}
h3{font-size:15px;border-bottom:1px solid #ccc;padding-bottom:3px;margin-top:18px}
.imgs3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px} svg{max-width:100%;height:auto}
section.loc{margin-top:36px;border-top:4px solid #333;padding-top:12px}
.cover td,.cover th{font-size:14px}
@media (max-width:760px){body{margin:10px}.grid,.imgs,.imgs3{grid-template-columns:1fr} th{width:90px}}
@media print{section.loc{break-before:page} section.shot{break-before:page}}
"""


def page(title, body):
    return doc.document(title, body, CSS_EXTRA)


def cover(title, collect):
    proj = project_brief_html()
    sched = planning.schedule_html([c[0] for c in collect]) if collect else ""
    inv = sections.inventory_html(sections.merge_inventory([c[1] for c in collect])) if collect else ""
    return ('<h1>%s</h1><div class="sub">LFSim 拍摄方案 · 生成于 %s</div>%s'
            '<h2>时间表</h2>%s<h2>器材总清单</h2>%s' % (
                E(title), datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), proj, sched, inv))


def project_brief_html():
    try:
        from ..scene import project
        return project.brief_html()
    except Exception:
        return ""


def lfsim_scenes():
    from ..scene import camera as lfcam
    out = []
    for sc in bpy.data.scenes:
        cam = sc.camera
        if cam is not None and cam.type == 'CAMERA' and lfcam.is_lfsim(cam.data):
            out.append(sc)
    return out


def write(name, page_html):
    path = os.path.join(doc.output_dir(), name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(i18n.html(page_html))
    return path


def _open(path):
    if not bpy.app.background:
        bpy.ops.wm.url_open(url="file:///" + path.replace("\\", "/").lstrip("/"))


def _project_title():
    try:
        from ..scene import project
        t = project.title()
        if t:
            return t
    except Exception:
        pass
    return os.path.splitext(os.path.basename(bpy.data.filepath))[0] if bpy.data.filepath else "LFSim"


class LFSIM_OT_export_plan(bpy.types.Operator):
    bl_idname = "lfsim.export_plan"
    bl_label = "导出本地点拍摄方案"
    bl_description = "Write the shooting plan for this location (scene): every saved shot becomes a section"

    previews: BoolProperty(name="附预览图 (胶片/伪色/毛玻璃)", default=True)
    alternatives: BoolProperty(name="晴天/阴天备选曝光", default=True)
    long_side: IntProperty(name="预览长边 (px)", default=640, min=200, max=2000)
    open_browser: BoolProperty(default=True, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        scene = context.scene
        if scene.camera is None:
            i18n.report(self, {'ERROR'}, "这个场景没有相机")
            return {'CANCELLED'}
        collect = []
        from ..scene import perf
        perf.backup()
        body = build_scene_plan(scene, self.previews, self.alternatives, self.long_side, collect)
        title = "%s · %s" % (_project_title(), scene.name)
        page_html = page(title, cover(title, collect) + body)
        path = write(i18n.tr("拍摄方案_%s.html") % _safe(scene.name), page_html)
        scene["lfsim_plan_path"] = path
        i18n.report(self, {'INFO'}, path)
        if self.open_browser:
            _open(path)
        return {'FINISHED'}


class LFSIM_OT_export_project_plan(bpy.types.Operator):
    bl_idname = "lfsim.export_project_plan"
    bl_label = "导出全部地点 (项目总方案)"
    bl_description = "One plan for every location (every scene with an LFSim camera), with the schedule and total gear"

    previews: BoolProperty(name="附预览图", default=True)
    alternatives: BoolProperty(name="晴天/阴天备选曝光", default=True)
    long_side: IntProperty(name="预览长边 (px)", default=560, min=200, max=2000)
    open_browser: BoolProperty(default=True, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        scenes = lfsim_scenes()
        if not scenes:
            i18n.report(self, {'ERROR'}, "没有带 LFSim 相机的场景")
            return {'CANCELLED'}
        collect, bodies = [], []
        for sc in scenes:
            bodies.append(build_scene_plan(sc, self.previews, self.alternatives, self.long_side, collect))
        title = _project_title()
        page_html = page(title, cover(title + " · 项目总方案", collect) + "".join(bodies))
        path = write(i18n.tr("拍摄方案_%s_全部地点.html") % _safe(title), page_html)
        i18n.report(self, {'INFO'}, "%d 个地点 → %s" % (len(scenes), path))
        if self.open_browser:
            _open(path)
        return {'FINISHED'}


def _safe(s):
    return "".join(c for c in s if c.isalnum() or c in " _-")[:60].strip() or "场景"


class LFSIM_OT_new_location(bpy.types.Operator):
    bl_idname = "lfsim.new_location"
    bl_label = "新建拍摄地点"
    bl_description = ("New scene for another location: copies the camera body, lens, film and date, "
                      "with an empty set (one scene = one location)")
    bl_options = {'REGISTER', 'UNDO'}

    name: bpy.props.StringProperty(name="地点名", default="新地点")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        from ..scene import camera as lfcam, shots, project
        project.ensure_holder()
        src = context.scene
        new = bpy.data.scenes.new(self.name)
        new.render.engine = 'CYCLES'
        for k in ("resolution_x", "resolution_y", "resolution_percentage"):
            setattr(new.render, k, getattr(src.render, k))
        try:
            new.cycles.device = src.cycles.device
            new.cycles.shading_system = src.cycles.shading_system
            new.cycles.samples = src.cycles.samples
        except Exception:
            pass
        shots.set_props(new.lfsim_exp, shots.shot_props(src.lfsim_exp, shots.EXP_KEYS),
                         ["film"] + [k for k in shots.EXP_KEYS if k != "film"])
        sky_vals = shots.shot_props(src.lfsim_sky, shots.SKY_KEYS)
        shots.set_props(new.lfsim_sky, sky_vals, list(shots.SKY_KEYS))
        if src.camera is not None and lfcam.is_lfsim(src.camera.data):
            cd = src.camera.data.copy()
            co = bpy.data.objects.new("相机 · " + self.name, cd)
            new.collection.objects.link(co)
            co.location = (0.0, -6.0, 1.5)
            co.rotation_euler = (math.radians(90), 0, 0)
            new.camera = co
            for k in ("front_rise", "front_shift", "front_tilt", "front_swing",
                      "rear_rise", "rear_shift", "rear_tilt", "rear_swing", "bellows_override"):
                setattr(cd.lfsim, k, 0.0)
        new.lfsim_shot.name = self.name + " · 镜头 1"
        context.window.scene = new
        i18n.report(self, {'INFO'}, "已新建地点 %s（相机、胶片和日期已复制）" % self.name)
        return {'FINISHED'}


classes = (
    LFSIM_OT_export_plan,
    LFSIM_OT_export_project_plan,
    LFSIM_OT_new_location,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
