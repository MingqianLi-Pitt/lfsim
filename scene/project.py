# SPDX-License-Identifier: GPL-3.0-or-later
"""Project workflow. A .blend file is one project; each scene in it is one
location. Six stages, the same every time:

  1 需求   brief: what, for whom, style, deliverables, dates, people
  2 勘景   per location: how to get there, permits, power, best time, notes
  3 设计   fine-tune every location in Blender, save its shots
  4 方案   export the shooting plan
  5 拍摄   on the day: record every sheet (holder, settings, real reading)
  6 复盘   judge the results; the differences go back into your library
           (film bias, sky factor) so the next project predicts better.
"""

import datetime
import html
import json
import math

import bpy
from . import refresh

from .. import i18n
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty

from ..core import units, expocalc

E = html.escape

RESULT_ITEMS = (
    ("NONE", "未评", ""), ("M1", "欠 1 档", ""), ("M23", "欠 2/3", ""), ("M13", "欠 1/3", ""),
    ("OK", "正好", ""), ("P13", "过 1/3", ""), ("P23", "过 2/3", ""), ("P1", "过 1 档", ""),
)
RESULT_STOPS = {"M1": -1.0, "M23": -2 / 3, "M13": -1 / 3, "OK": 0.0, "P13": 1 / 3, "P23": 2 / 3, "P1": 1.0}


class LFSimPath(bpy.types.PropertyGroup):
    path: StringProperty(name="文件", subtype='FILE_PATH')


class LFSimPerson(bpy.types.PropertyGroup):
    name: StringProperty(name="名字", default="被摄者")
    height: FloatProperty(name="身高 (m)", default=1.70, min=0.5, max=2.3)
    note: StringProperty(name="备注")


class LFSimProject(bpy.types.PropertyGroup):
    title: StringProperty(name="项目名", default="")
    client: StringProperty(name="给谁拍", default="")
    purpose: StringProperty(name="用途", default="", description="人像、作品集、杂志……")
    style: StringProperty(name="风格", default="", description="想要的感觉，一句话")
    deliverables: IntProperty(name="交付张数", default=0, min=0)
    deliver_note: StringProperty(name="交付形式", default="", description="扫描、放大、冲印尺寸……")
    date_start: StringProperty(name="开始日期", default="")
    date_end: StringProperty(name="结束日期", default="")
    budget_sheets: IntProperty(name="胶片预算 (张)", default=0, min=0)
    references: CollectionProperty(type=LFSimPath)
    people: CollectionProperty(type=LFSimPerson)
    people_index: IntProperty()


class LFSimLocation(bpy.types.PropertyGroup):
    address: StringProperty(name="怎么去", default="")
    access: StringProperty(name="许可 / 限制", default="", description="需要申请吗？几点关门？能不能放灯架？")
    power: StringProperty(name="电源", default="", description="有没有插座，还是全用电池")
    best_time: StringProperty(name="最佳时间", default="")
    notes: StringProperty(name="勘景笔记", default="")
    photos: CollectionProperty(type=LFSimPath)
    library_site: StringProperty(name="地点库", default="")


class LFSimRecord(bpy.types.PropertyGroup):
    location: StringProperty(name="地点")
    shot: StringProperty(name="镜头")
    holder: StringProperty(name="片夹 / 面", default="")
    film: StringProperty(default="")
    condition: StringProperty(default="")
    time: StringProperty(name="时间", default="")
    planned_n: FloatProperty(default=0.0)
    planned_t: FloatProperty(default=0.0)
    predicted_lux: FloatProperty(default=0.0)
    n: FloatProperty(name="实际光圈 f/", default=0.0, min=0.0)
    t: FloatProperty(name="实际快门 (秒)", default=0.0, min=0.0)
    metered_lux: FloatProperty(name="现场实测 (lux)", default=0.0, min=0.0,
                               description="测光表入射光读数换成 lux（EV100 → lux = 2.5 × 2^EV）")
    metered_ev: FloatProperty(name="或实测 EV (ISO 100)", default=0.0)
    notes: StringProperty(name="备注")
    result: EnumProperty(name="冲出来", items=RESULT_ITEMS, default="NONE")
    scan: StringProperty(name="扫描文件", subtype='FILE_PATH')
    rating: IntProperty(name="满意度", default=0, min=0, max=5)
    applied: BoolProperty(default=False)


def holder_scene():
    """The scene that stores the project (flagged once; scenes are sorted by
    name, so the first scene alone would change when a location is added)."""
    for sc in bpy.data.scenes:
        if sc.get("lfsim_project_holder"):
            return sc
    return bpy.data.scenes[0] if bpy.data.scenes else bpy.context.scene


def ensure_holder():
    if not any(sc.get("lfsim_project_holder") for sc in bpy.data.scenes) and bpy.data.scenes:
        try:
            bpy.data.scenes[0]["lfsim_project_holder"] = True
        except Exception:
            pass


def project():
    return holder_scene().lfsim_project


def records():
    return holder_scene().lfsim_records


def title():
    try:
        return project().title
    except Exception:
        return ""


def brief_html():
    p = project()
    rows = []
    for lab, v in (("项目", p.title), ("给谁拍", p.client), ("用途", p.purpose), ("风格", p.style),
                   ("交付", " · ".join(x for x in (("%d 张" % p.deliverables) if p.deliverables else "", p.deliver_note) if x)),
                   ("日期", " – ".join(x for x in (p.date_start, p.date_end) if x)),
                   ("胶片预算", "%d 张" % p.budget_sheets if p.budget_sheets else "")):
        if v:
            rows.append("<tr><th>%s</th><td>%s</td></tr>" % (lab, E(v)))
    if len(p.people):
        rows.append("<tr><th>人物</th><td>%s</td></tr>" % E("、".join(
            "%s (%.2f m%s)" % (q.name, q.height, "，" + q.note if q.note else "") for q in p.people)))
    if not rows:
        return ""
    total = sum(sc.lfsim_shot.sheets for sc in bpy.data.scenes)
    planned = 0
    for sc in bpy.data.scenes:
        for it in sc.lfsim_shots:
            try:
                planned += json.loads(it.data).get("sheets", 2)
            except ValueError:
                pass
    if p.budget_sheets and planned > p.budget_sheets:
        rows.append("<tr><th>注意</th><td>计划 %d 张，超出胶片预算 %d 张</td></tr>" % (planned, p.budget_sheets))
    return '<h2>需求</h2><table class="cover">%s</table>' % "".join(rows)


# ---------------------------------------------------------------------------
# Shoot day and review
# ---------------------------------------------------------------------------

class LFSIM_OT_record_sheet(bpy.types.Operator):
    bl_idname = "lfsim.record_sheet"
    bl_label = "记录一张"
    bl_description = "On the day: add a record for the current shot (planned settings are filled in; enter what you really used)"

    def execute(self, context):
        from . import exposure, meter
        ensure_holder()
        scene = context.scene
        r = records().add()
        r.location = scene.name
        r.shot = scene.lfsim_shot.name
        r.film = scene.lfsim_exp.film
        r.condition = scene.lfsim_sky.condition
        r.time = datetime.datetime.now().strftime("%m-%d %H:%M")
        # stored as marked on the lens and shutter, the same way the shooter will type what was used
        cam = scene.camera
        es = scene.lfsim_exp
        n = cam.data.lfsim.f_number if cam is not None and getattr(cam.data, "lfsim", None) else exposure.aperture(scene)[0]
        r.planned_n = r.n = n
        r.planned_t = r.t = es.custom_shutter if es.use_custom_shutter else float(es.shutter)
        pts = meter.meter_points(scene)
        if pts and "lfsim_amb_lux" in pts[0]:
            r.predicted_lux = pts[0]["lfsim_amb_lux"]
        holder_scene().lfsim_record_index = len(records()) - 1
        i18n.report(self, {'INFO'}, "已记录：%s · %s" % (r.location, r.shot))
        return {'FINISHED'}


class LFSIM_OT_record_remove(bpy.types.Operator):
    bl_idname = "lfsim.record_remove"
    bl_label = "删除记录"

    def execute(self, context):
        hs = holder_scene()
        i = hs.lfsim_record_index
        if 0 <= i < len(hs.lfsim_records):
            hs.lfsim_records.remove(i)
            hs.lfsim_record_index = max(0, i - 1)
        return {'FINISHED'}


def review_summary():
    """What the records say: per film, mean exposure offset of the
    results (corrected for any deviation from the planned settings);
    per sky condition, measured / predicted light."""
    film_off, sky_ratio = {}, {}
    for r in records():
        if r.result != "NONE" and r.planned_n > 0 and r.planned_t > 0 and r.n > 0 and r.t > 0:
            # stops the shooter gave beyond the plan
            given = (math.log2(units.true_time(r.t) / units.true_time(r.planned_t))
                     + 2 * math.log2(units.true_aperture(r.planned_n) / units.true_aperture(r.n)))
            film_off.setdefault(r.film, []).append(RESULT_STOPS[r.result] - given)
        lux = r.metered_lux or (2.5 * 2 ** r.metered_ev if r.metered_ev else 0.0)
        if lux > 0 and r.predicted_lux > 0:
            sky_ratio.setdefault(r.condition, []).append(math.log2(lux / r.predicted_lux))
    film = {f: sum(v) / len(v) for f, v in film_off.items()}
    sky = {c: 2 ** (sum(v) / len(v)) for c, v in sky_ratio.items()}
    counts = {f: len(v) for f, v in film_off.items()}
    return film, sky, counts


class LFSIM_OT_apply_review(bpy.types.Operator):
    bl_idname = "lfsim.apply_review"
    bl_label = "把复盘结果写进资料库"
    bl_description = ("Average how your sheets came out (per film) and how the real light compared with "
                      "the model (per weather), and store it as your personal calibration")

    def execute(self, context):
        from . import library
        film, sky, counts = review_summary()
        if not film and not sky:
            i18n.report(self, {'ERROR'}, "还没有评过的记录 (要有“冲出来”结果或现场实测)")
            return {'CANCELLED'}
        lib = library.load()
        msgs = []
        for f, off in film.items():
            # blend with what is already there; more sheets = more trust
            old = lib["film_bias"].get(f, 0.0)
            k = min(1.0, counts[f] / 6.0)
            lib["film_bias"][f] = round(old * (1 - k) + (old + off) * k, 3)
            msgs.append("%s %+.2f 档" % (units.FILMS.get(f, (f,))[0], lib["film_bias"][f]))
        for c, ratio in sky.items():
            old = lib["sky_factor"].get(c, 1.0)
            lib["sky_factor"][c] = round(old * ratio, 3)
            msgs.append("天空 %s ×%.2f" % (c, lib["sky_factor"][c]))
        lib["reviews"].append({"project": title() or bpy.data.filepath, "date": datetime.date.today().isoformat(),
                               "film": film, "sky": sky})
        library.save()
        for r in records():
            if r.result != "NONE":
                r.applied = True
        for sc in bpy.data.scenes:
            refresh.exposure(sc)
        i18n.report(self, {'INFO'}, "已写入：" + "；".join(msgs))
        return {'FINISHED'}


class LFSIM_OT_use_sky_factor(bpy.types.Operator):
    bl_idname = "lfsim.use_sky_factor"
    bl_label = "用资料库的天空校准"
    bl_description = "Set this scene's sky calibration from your reviewed shoots for the current weather"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from . import library
        sk = context.scene.lfsim_sky
        f = library.load()["sky_factor"].get(sk.condition)
        if not f:
            i18n.report(self, {'WARNING'}, "资料库里还没有这种天气的校准")
            return {'CANCELLED'}
        sk.calibration = f
        i18n.report(self, {'INFO'}, "天空校准 ×%.2f" % f)
        return {'FINISHED'}


class LFSIM_OT_person_add(bpy.types.Operator):
    bl_idname = "lfsim.project_person_add"
    bl_label = "加人物"

    def execute(self, context):
        p = project()
        p.people.add()
        p.people_index = len(p.people) - 1
        return {'FINISHED'}


class LFSIM_OT_person_place(bpy.types.Operator):
    bl_idname = "lfsim.project_person_place"
    bl_label = "放到场景里"
    bl_description = "Add the selected person of the brief at the 3D cursor with the right height"

    def execute(self, context):
        p = project()
        if not (0 <= p.people_index < len(p.people)):
            return {'CANCELLED'}
        q = p.people[p.people_index]
        return bpy.ops.lfsim.add_person(name=q.name, height=q.height)


class LFSIM_OT_ref_add(bpy.types.Operator):
    bl_idname = "lfsim.project_ref_add"
    bl_label = "加参考图"
    filepath: StringProperty(subtype='FILE_PATH')

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        project().references.add().path = self.filepath
        return {'FINISHED'}


class LFSIM_OT_loc_photo_add(bpy.types.Operator):
    bl_idname = "lfsim.loc_photo_add"
    bl_label = "加勘景照片"
    filepath: StringProperty(subtype='FILE_PATH')

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        context.scene.lfsim_loc.photos.add().path = self.filepath
        return {'FINISHED'}


classes = (
    LFSimPath,
    LFSimPerson,
    LFSimProject,
    LFSimLocation,
    LFSimRecord,
    LFSIM_OT_record_sheet,
    LFSIM_OT_record_remove,
    LFSIM_OT_apply_review,
    LFSIM_OT_use_sky_factor,
    LFSIM_OT_person_add,
    LFSIM_OT_person_place,
    LFSIM_OT_ref_add,
    LFSIM_OT_loc_photo_add,
)


@bpy.app.handlers.persistent
def _on_load(_d):
    ensure_holder()


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.app.handlers.load_post.append(_on_load)
    bpy.types.Scene.lfsim_project = PointerProperty(type=LFSimProject)
    bpy.types.Scene.lfsim_loc = PointerProperty(type=LFSimLocation)
    bpy.types.Scene.lfsim_records = CollectionProperty(type=LFSimRecord)
    bpy.types.Scene.lfsim_record_index = IntProperty()


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    for k in ("lfsim_record_index", "lfsim_records", "lfsim_loc", "lfsim_project"):
        delattr(bpy.types.Scene, k)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
