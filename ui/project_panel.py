# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panels: project, my gear and library."""
from ..scene.config import describe, load_defaults
from ..scene.library import all_recipes, load
from ..scene.project import RESULT_ITEMS, holder_scene, project, review_summary
import bpy
from ..core import units


def draw_ui(layout):
    box = layout.box().column(align=True)
    box.label(text="我的配置", icon='PREFERENCES')
    lines = describe(load_defaults())
    if lines:
        for l in lines:
            box.label(text="  " + l)
    else:
        box.label(text="  还没存默认值：新项目用插件自带的通用设置")
    row = box.row(align=True)
    row.operator("lfsim.defaults_save", icon='CHECKMARK')
    row.operator("lfsim.defaults_clear", text="清除", icon='X')
    row = box.row(align=True)
    row.operator("lfsim.config_export", icon='EXPORT')
    row.operator("lfsim.config_import", icon='IMPORT')


class LFSIM_UL_records(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        res = dict((k, v) for k, v, _d in RESULT_ITEMS)[item.result]
        layout.label(text="%s · %s · %s · %s %s" % (item.location, item.shot, item.holder or "片夹?",
                                                   units.fstop_str(item.n), units.shutter_str(item.t)))
        layout.label(text=res)


class LFSIM_UL_people(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, "name", text="", emboss=False)
        row.prop(item, "height", text="")


def draw_project_ui(layout, context):
    layout.prop(project(), "title", text="项目")


class LFSIM_PT_project(bpy.types.Panel):
    bl_order = 20
    bl_label = "项目"
    bl_options = {'DEFAULT_CLOSED'}
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        draw_project_ui(self.layout, context)


class LFSIM_PT_project_brief(bpy.types.Panel):
    bl_order = 0
    bl_parent_id = "LFSIM_PT_project"
    bl_label = "需求"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        p = project()
        lay = self.layout
        c = lay.column(align=True)
        for k in ("client", "purpose", "style"):
            c.prop(p, k)
        row = c.row(align=True)
        row.prop(p, "deliverables")
        row.prop(p, "budget_sheets", text="胶片")
        c.prop(p, "deliver_note")
        row = c.row(align=True)
        row.prop(p, "date_start", text="从")
        row.prop(p, "date_end", text="到")
        lay.label(text="人物", icon='USER')
        row = lay.row()
        row.template_list("LFSIM_UL_people", "", p, "people", p, "people_index", rows=2)
        col = row.column(align=True)
        col.operator("lfsim.project_person_add", text="", icon='ADD')
        col.operator("lfsim.project_person_place", text="", icon='EXPORT')
        if 0 <= p.people_index < len(p.people):
            lay.prop(p.people[p.people_index], "note")
        lay.label(text="参考图 %d 张" % len(p.references), icon='IMAGE_DATA')
        lay.operator("lfsim.project_ref_add", icon='ADD')


class LFSIM_PT_project_review(bpy.types.Panel):
    bl_order = 1
    bl_parent_id = "LFSIM_PT_project"
    bl_label = "拍摄记录和复盘"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        hs = holder_scene()
        lay = self.layout
        lay.operator("lfsim.record_sheet", icon='ADD')
        row = lay.row()
        row.template_list("LFSIM_UL_records", "", hs, "lfsim_records", hs, "lfsim_record_index", rows=3)
        row.operator("lfsim.record_remove", text="", icon='REMOVE')
        i = hs.lfsim_record_index
        if 0 <= i < len(hs.lfsim_records):
            r = hs.lfsim_records[i]
            c = lay.box().column(align=True)
            c.label(text="计划 %s %s · 预测 %.0f lux" % (units.fstop_str(r.planned_n), units.shutter_str(r.planned_t),
                                                     r.predicted_lux))
            c.prop(r, "holder")
            row = c.row(align=True)
            row.prop(r, "n", text="f/")
            row.prop(r, "t", text="秒")
            row = c.row(align=True)
            row.prop(r, "metered_lux", text="实测 lux")
            row.prop(r, "metered_ev", text="或 EV")
            c.prop(r, "notes")
            c.separator()
            c.prop(r, "result")
            c.prop(r, "scan")
            c.prop(r, "rating")
        film, sky, counts = review_summary()
        if film or sky:
            box = lay.box().column(align=True)
            for f, off in film.items():
                box.label(text="%s：平均 %+.2f 档 (%d 张)" % (units.FILMS.get(f, (f,))[0], off, counts[f]))
            for c_, k in sky.items():
                box.label(text="天空 %s：实测是模型的 ×%.2f" % (c_, k))
            lay.operator("lfsim.apply_review", icon='DRIVER')


def draw_library_ui(layout, context):
    lib = load()
    col = layout.column(align=True)
    col.label(text="资料库：地点 %d · 布光配方 %d · 人物 %d (地点在 ① 勘景记录里存取)" % (
        len(lib["sites"]), len(all_recipes()), len(lib["people"])), icon='ASSET_MANAGER')
    row = col.row(align=True)
    row.operator("lfsim.lib_save_recipe", icon='IMPORT')
    row.operator("lfsim.lib_apply_recipe", icon='LIGHT')
    row = col.row(align=True)
    row.operator("lfsim.lib_save_person", icon='IMPORT')
    row.operator("lfsim.lib_add_person", icon='USER')
    fb = lib.get("film_bias", {})
    sf = lib.get("sky_factor", {})
    if fb or sf:
        box = layout.box().column(align=True)
        box.label(text="个人校准 (来自复盘)", icon='DRIVER')
        from ..core import units
        for f, v in fb.items():
            if f in units.FILMS:
                box.label(text="%s：%+.2f 档" % (units.FILMS[f][0], v))
        for c, v in sf.items():
            box.label(text="天空 %s：×%.2f" % (c, v))
    layout.operator("lfsim.lib_open", icon='FILE_FOLDER')


class LFSIM_PT_library(bpy.types.Panel):
    bl_order = 2
    bl_parent_id = "LFSIM_PT_project"
    bl_label = "我的配置与资料库"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        draw_ui(self.layout)
        draw_library_ui(self.layout, context)


class LFSIM_PT_mygear(bpy.types.Panel):
    bl_order = 3
    bl_parent_id = "LFSIM_PT_project"
    bl_label = "我的器材"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        lay = self.layout
        col = lay.column(align=True)
        row = col.row(align=True)
        row.operator("lfsim.gear_add_head", icon='LIGHT')
        row.operator("lfsim.gear_add_modifier", icon='MESH_PLANE')
        col.operator("lfsim.gear_save_measured", icon='DRIVER')
        col.operator("lfsim.open_gear_file", icon='FILE_FOLDER')
        col.label(text="我的镜头在 ③ 相机 → 高级里存取")
        from ..scene import gear
        heads = [h for k, h in gear.db()["heads"].items() if k.startswith("my_")]
        mods = [m for k, m in gear.db()["modifiers"].items() if k.startswith("my_")]
        meas = gear.db().get("measured", {})
        lay.label(text="我的灯 %d · 附件 %d · 实测 %d 组" % (len(heads), len(mods), len(meas)))


classes = (
    LFSIM_UL_records,
    LFSIM_UL_people,
    LFSIM_PT_project,
    LFSIM_PT_project_brief,
    LFSIM_PT_project_review,
    LFSIM_PT_library,
    LFSIM_PT_mygear,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
