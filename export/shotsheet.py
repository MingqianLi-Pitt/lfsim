# SPDX-License-Identifier: GPL-3.0-or-later
"""Printable shot sheet (HTML): camera, exposure, lights, reflectors,
meter readings, a top-view floor plan and a preview render."""

import datetime
import html
import math
import os

import bpy

from .. import i18n
from bpy.props import BoolProperty, IntProperty, StringProperty

from ..core import units, expocalc, optics, sun
from ..scene.camera import bearing_from_camera
from ..core.expocalc import ZONE_COLOURS
from ..scene.colls import ROLE
from ..core.planning import schedule_html
from ..scene.shots import capture, restore, schedule_entry
import json
from . import doc
from . import previews
from . import sections
from .doc import b64, image_png, output_dir
from .previews import render_png
from .sections import subject, checklist, floor_plan_svg, holder_log, inventory, inventory_html


class LFSimShotSettings(bpy.types.PropertyGroup):
    name: StringProperty(name="镜头名", default="镜头 1")
    notes: StringProperty(name="备注", default="")
    render_preview: BoolProperty(name="附预览渲染", default=True)
    preview_long_side: IntProperty(name="预览长边 (px)", default=900, min=200, max=4000)
    last_path: StringProperty(name="上次导出", subtype='FILE_PATH')
    sheets: IntProperty(name="计划张数", default=2, min=1, max=40,
                        description="Sheets of film planned for this shot (bracket / safety)")
    bracket: StringProperty(name="包围", default="0, +1/3",
                            description="Exposure offsets for the sheets, e.g. 0, +1/3, -1/3")


def _row(k, v):
    return "<tr><th>%s</th><td>%s</td></tr>" % (html.escape(k), html.escape(str(v)))


def _camera_table(scene):
    """Camera, movements, depth of field, film, aperture, shutter and every exposure correction."""
    from ..scene import camera as lfcam, exposure
    es = scene.lfsim_exp
    rows = []
    row = lambda k, v: rows.append(_row(k, v))  # noqa: E731
    cam = scene.camera
    n, bf = exposure.aperture(scene)
    t = expocalc.shutter_seconds(es)
    if cam and lfcam.is_lfsim(cam.data):
        s = cam.data.lfsim
        e = optics.bellows_draw(s)
        row("画幅", "%s · %s" % (optics.FORMATS[s.film_format][0], "竖幅" if s.orientation == 'PORTRAIT' else "横幅"))
        row("镜头", optics.lens_label(s))
        row("对焦距离 / 皮腔", "%.2f m · %.0f mm (+%.2f 档)" % (s.focus_distance, e, 2 * math.log2(max(e / s.focal_length, 1))))
        mv = []
        for lab, val, unit in (("前组升", s.front_rise, "mm"), ("前组移", s.front_shift, "mm"),
                               ("前组俯仰", s.front_tilt, "°"), ("前组摇摆", s.front_swing, "°"),
                               ("后组升", s.rear_rise, "mm"), ("后组移", s.rear_shift, "mm"),
                               ("后组俯仰", s.rear_tilt, "°"), ("后组摇摆", s.rear_swing, "°")):
            if abs(val) > 1e-3:
                mv.append("%s %+.1f%s" % (lab, val, unit))
        row("移轴", "、".join(mv) if mv else "无")
        near, _foc, far = optics.dof_center(s)
        row("景深 (中心, 弥散圆 %.2f mm)" % s.coc, "%s – %s" % ("%.2f m" % near if near else "∞",
                                                              "%.2f m" % far if far else "∞"))
        if s.front_tilt:
            row("铰链距离 J", "%.2f m" % (s.focal_length / abs(math.sin(math.radians(s.front_tilt))) / 1000))
    if cam:
        row("相机位置 / 高度", "(%.2f, %.2f) m · 高 %.2f m" % (cam.location.x, cam.location.y,
                                                         cam.matrix_world.translation.z))
    row("胶片 / ISO", "%s · ISO %d" % (units.FILMS[es.film][0], es.iso))
    row("光圈 / 快门", "%s (刻度) · %s" % (units.fstop_str(n), units.shutter_str(t)))
    if bf > 1.0001:
        row("皮腔补偿", "+%.2f 档 (有效 %s)" % (math.log2(bf), units.fstop_str(n * math.sqrt(bf))))
    flt = [units.LENS_FILTERS[f][0] for f in (es.filter1, es.filter2) if f != "NONE"]
    row("滤镜", "、".join(flt) if flt else "无")
    if expocalc.filter_loss_stops(es):
        row("滤镜补偿", "+%.2f 档" % expocalc.filter_loss_stops(es))
    r = expocalc.reciprocity(es)
    if r > 0.01:
        row("倒易律补偿", "+%.2f 档" % r)
    if abs(es.exposure_comp) > 1e-3:
        row("曝光补偿", "%+.1f 档" % es.exposure_comp)
    return "\n".join(rows)


def _sky_table(scene):
    """Natural light: date, place, modelled weather, sun, illuminance, sunset and blue hour."""
    from ..scene import sky
    es = scene.lfsim_exp
    rows = []
    row = lambda k, v: rows.append(_row(k, v))  # noqa: E731
    sk = scene.lfsim_sky
    if sk.enabled:
        alt, az, md = sky.state(scene)
        row("日期 / 时刻", "%04d-%02d-%02d %s" % (sk.year, sk.month, sk.day, sun.hm(sk.hour)))
        row("地点", "%.5f, %.5f%s" % (sk.latitude, sk.longitude, ("  " + sk.tz_name) if sk.tz_name else ""))
        row("天气 (模拟)", dict((k, v) for k, v, _d in sun.CONDITIONS)[sk.condition])
        row("太阳", "高度 %.1f° · 方位 %.0f°" % (alt, az))
        st = scene.get("lfsim_sky_state")
        if st:
            row("水平照度 (模型)", "%.0f lux · EV %.1f" % (st["horiz"], units.ev100_from_lux(st["horiz"], es.meter_c)))
        ev = sun.sun_events(sk.latitude, sk.longitude, sun.current_datetime(sk).date(), sun.utc_offset(sk))
        row("日落 / 蓝调", "%s · %s–%s" % (sun.hm(ev["sunrise"][1]), sun.hm(ev["bh_start"][1]), sun.hm(ev["bh_end"][1])))
    return "\n".join(rows)


def _light_table(scene, subj):
    """Lights, reflectors and light-shaping panels, positioned relative to the camera-subject axis."""
    from ..scene import gear, shaping
    lights = []
    for ob in gear.lfsim_lights(scene):
        ld = ob.data
        ls = ld.lfsim
        h = gear.head(ld) or {}
        m = gear.modifier(ld)
        side, el, dist = bearing_from_camera(scene, subj, ob.matrix_world.translation)
        gels = [units.GELS[g][0] for g in (ls.gel1, ls.gel2) if g != "NONE"]
        _loss, mired = gear.gel_loss_and_mired(ls)
        st = gear.db()["stands"].get(ls.stand, {})
        lights.append("<tr><td>%s</td><td>%s<br><small>%s</small></td><td>%s</td><td>%s</td>"
                      "<td>%s · 仰角 %.0f°<br>距 %.2f m · 灯高 %.2f m</td><td>%.0f K%s</td><td>%s</td></tr>" % (
                          html.escape(ob.name.split(" ·")[0]), html.escape(gear.light_name(ld)),
                          "参数为估计值" if h.get("estimate") and ls.measured_ref <= 0 else "",
                          html.escape(m.get("name", "")), gear.light_summary(ld, scene),
                          side, el, dist, ob.matrix_world.translation.z,
                          units.shift_kelvin(ls.cct, mired), (" · " + "、".join(gels)) if gels else "",
                          html.escape(st.get("name", ""))))
    for ob in gear.reflectors(scene):
        side, el, dist = bearing_from_camera(scene, subj, ob.matrix_world.translation)
        f = gear.db()["reflector_faces"].get(ob.get("lfsim_face", "WHITE"), {})
        rf = gear.db()["reflectors"].get(ob.get("lfsim_reflector", ""), {})
        lights.append("<tr><td>反光板</td><td>%s</td><td>%s</td><td>—</td><td>%s · 仰角 %.0f°<br>距 %.2f m · 中心高 %.2f m"
                      "</td><td>—</td><td>手持/支架</td></tr>" % (
                          html.escape(rf.get("name", ob.name)), html.escape(f.get("name", "")), side, el, dist,
                          ob.matrix_world.translation.z))
    for ob in scene.objects:
        if ob.get(ROLE) != "PANEL":
            continue
        side, el, dist = bearing_from_camera(scene, subj, ob.matrix_world.translation)
        lab = shaping.PANELS.get(ob.get("lfsim_panel"), (ob.name,))[0]
        lights.append("<tr><td>控光</td><td>%s</td><td>%s</td><td>—</td><td>%s · 仰角 %.0f°<br>距 %.2f m · 中心高 %.2f m"
                      "</td><td>—</td><td>C 架 / 手持</td></tr>" % (
                          html.escape(lab), html.escape(ob.get("lfsim_panel_light", "")), side, el, dist,
                          ob.matrix_world.translation.z))
    return "\n".join(lights) or '<tr><td colspan="7">无人造光</td></tr>'


def _meter_list(scene):
    """Every meter reading, the frame's brightness spread and the in-frame check."""
    es = scene.lfsim_exp
    meters = []
    for ob in scene.objects:
        if ob.get(ROLE) == "METER" and "lfsim_amb_lux" in ob:
            amb = ob["lfsim_amb_lux"]
            fl = ob["lfsim_flash_lxs"]
            dev = ob.get("lfsim_dev_stops", 0)
            nat = ob.get("lfsim_nat_lux", amb)
            total = amb + fl / expocalc.shutter_seconds(es)
            ratio = ("，人造光是自然光的 %+.1f 档" % math.log2((total - nat) / nat)) if nat > 0 and total - nat > 0.01 * nat else ""
            meters.append("<li><b>%s</b>：环境 %.0f lux (EV %.1f)%s；自然光 %.1f lux%s → 建议 %s；当前设定%s</li>" % (
                html.escape(ob.name), amb, units.ev100_from_lux(amb, es.meter_c),
                ("，闪光 %.0f lux·s" % fl) if fl > 0 else "", nat, ratio, units.fstop_str(ob["lfsim_rec_n"]),
                "正确" if abs(dev) < 0.17 else ("过曝 %.1f 档" % dev if dev > 0 else "欠曝 %.1f 档" % -dev)))
    zs = scene.get("lfsim_zone_stats")
    if zs:
        meters.append("<li>画面亮度：中位 %+.1f 档，5%%–95%% 为 %+.1f ~ %+.1f；高光超出宽容度 %.1f%%，暗部 %.1f%%</li>" % (
            zs["median"], zs["p05"], zs["p95"], zs["over"], zs["under"]))
    hits = scene.get("lfsim_frame_hits")
    if hits is not None:
        meters.append("<li>入镜检查：%s</li>" % ("、".join(html.escape(h) for h in hits) if len(hits) else "没有器材入镜"))
    return "\n".join(meters) or "<li>未测光</li>"


def _images(preview_png, zone_png):
    imgs = ""
    if preview_png:
        imgs += '<figure><img src="data:image/png;base64,%s"><figcaption>预览渲染</figcaption></figure>' % b64(preview_png)
    if zone_png:
        chips = "".join('<span class="chip" style="background:rgb(%d,%d,%d)"></span>%s ' % (
            round(255 * c[0]), round(255 * c[1]), round(255 * c[2]), html.escape(lab))
            for _ub, c, lab in ZONE_COLOURS)
        imgs += ('<figure><img class="zone" src="data:image/png;base64,%s"><figcaption>曝光分区图（相对中灰的档数）'
                 '<br>%s</figcaption></figure>' % (b64(zone_png), chips))
    return imgs


def build_section(scene, preview_png=None, zone_png=None):
    sh = scene.lfsim_shot
    subj, subj_name = subject(scene)
    return """<section class="shot"><h1>%s</h1><div class="sub">被摄点：%s</div>
%s
<div class="grid"><div><h2>相机与曝光</h2><table>%s</table></div>
<div><h2>平面布置（俯视）</h2>%s</div></div>
<h2>自然光</h2><table>%s</table>
<h2>灯光与反光板</h2><table class="lt"><tr><th>编号</th><th>灯头</th><th>附件 / 面</th><th>输出</th><th>位置 (相对相机-被摄轴)</th><th>色温 / 色片</th><th>支撑</th></tr>%s</table>
<h2>测光与检查</h2><ul>%s</ul>
<h2>画面</h2><div class="imgs">%s</div>
<h2>曝光前检查</h2><ol class="ck">%s</ol>
<h2>片夹记录 (计划 %d 张)</h2>%s
<h2>本镜器材</h2>%s</section>""" % (
        html.escape(sh.name), html.escape(subj_name),
        ("<p>%s</p>" % html.escape(sh.notes)) if sh.notes else "",
        _camera_table(scene), floor_plan_svg(scene, subj), _sky_table(scene) or "<tr><td>未启用 LFSim 天空</td></tr>",
        _light_table(scene, subj), _meter_list(scene), _images(preview_png, zone_png) or "<p>（未附图）</p>",
        "".join("<li>☐ %s</li>" % html.escape(i) for i in checklist(scene)),
        sh.sheets, holder_log(sh.sheets, sh.bracket), inventory_html(inventory(scene)))


def page(title, parts, toc=None, extra=""):
    head = "<h1>%s</h1><div class=\"sub\">LFSim 拍摄单 · 生成于 %s</div>" % (
        html.escape(title), datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    head += extra
    if toc:
        head += "<ol class=\"toc\">%s</ol>" % "".join("<li>%s</li>" % html.escape(t) for t in toc)
    return doc.document(title, (head if toc else "") + "\n".join(parts))


def build_html(scene, preview_png=None, zone_png=None):
    return page(scene.lfsim_shot.name, [build_section(scene, preview_png, zone_png)])


class LFSIM_OT_export_shot(bpy.types.Operator):
    bl_idname = "lfsim.export_shot"
    bl_label = "导出拍摄单"
    bl_description = "Write a printable HTML shot sheet next to the .blend file and open it"

    open_browser: BoolProperty(default=True, options={'SKIP_SAVE'})

    def execute(self, context):
        scene = context.scene
        sh = scene.lfsim_shot
        preview = render_png(scene, sh.preview_long_side) if sh.render_preview and scene.camera else None
        zone = image_png(bpy.data.images.get("LFSim 曝光分区"))
        page_html = build_html(scene, preview, zone)
        safe = "".join(ch for ch in sh.name if ch.isalnum() or ch in " _-.") or "shot"
        path = os.path.join(output_dir(), safe.strip() + ".html")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(i18n.html(page_html))
        sh.last_path = path
        i18n.report(self, {'INFO'}, path)
        if self.open_browser and not bpy.app.background:
            bpy.ops.wm.url_open(url="file:///" + path.replace("\\", "/").lstrip("/"))
        return {'FINISHED'}


class LFSIM_OT_shot_export_all(bpy.types.Operator):
    bl_idname = "lfsim.shot_export_all"
    bl_label = "导出全部镜头"
    bl_description = "Switch to every saved shot in turn, meter it, render a preview and write one sheet"

    open_browser: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    meter: bpy.props.BoolProperty(name="逐个测光", default=True)

    def execute(self, context):
        from ..scene import meter as lfmeter
        scene = context.scene
        if not len(scene.lfsim_shots):
            i18n.report(self, {'WARNING'}, "还没有保存镜头")
            return {'CANCELLED'}
        current = capture(scene)
        parts, toc, invs, sched = [], [], [], []
        try:
            for it in scene.lfsim_shots:
                restore(scene, json.loads(it.data))
                scene.lfsim_shot.name = it.name
                if self.meter:
                    for mp in lfmeter.meter_points(scene):
                        lfmeter.measure_point(scene, mp, 128)
                sh = scene.lfsim_shot
                prev = previews.render_png(scene, sh.preview_long_side) if sh.render_preview and scene.camera else None
                parts.append(build_section(scene, prev, None))
                toc.append(it.name)
                invs.append(sections.inventory(scene))
                sched.append(schedule_entry(scene, it.name))
        finally:
            restore(scene, current)
        title = (os.path.splitext(os.path.basename(bpy.data.filepath))[0] if bpy.data.filepath else "LFSim") + " · 全部镜头"
        extra = "<h2>时间表</h2>%s<h2>器材总清单 (同时需要的最大数量；胶片为合计)</h2>%s" % (
            schedule_html(sched), sections.inventory_html(sections.merge_inventory(invs)))
        page_html = page(title, parts, toc, extra)
        path = os.path.join(doc.output_dir(), i18n.tr("全部镜头.html"))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(page_html)
        scene.lfsim_shot.last_path = path
        i18n.report(self, {'INFO'}, path)
        if self.open_browser and not bpy.app.background:
            bpy.ops.wm.url_open(url="file:///" + path.replace("\\", "/").lstrip("/"))
        return {'FINISHED'}


classes = (
    LFSIM_OT_shot_export_all,
    LFSimShotSettings,
    LFSIM_OT_export_shot,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.lfsim_shot = bpy.props.PointerProperty(type=LFSimShotSettings)


def unregister():
    del bpy.types.Scene.lfsim_shot
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
