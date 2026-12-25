# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panels: ⑥ shots and export."""
import bpy
import os


class LFSIM_UL_shots(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layout.prop(item, "name", text="", emboss=False, icon='OUTLINER_OB_CAMERA')


class LFSIM_PT_shots(bpy.types.Panel):
    bl_order = 7
    bl_label = "⑥ 镜头和导出"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        scene = context.scene
        sh = scene.lfsim_shot
        lay = self.layout
        lay.label(text="一个镜头 = 机位、镜头、时间天气、灯、曝光，一起存一份")
        lay.template_list("LFSIM_UL_shots", "", scene, "lfsim_shots", scene, "lfsim_shot_index", rows=3)
        col = lay.column(align=True)
        row = col.row(align=True)
        row.operator("lfsim.shot_restore", text="切换到所选", icon='PLAY')
        row.operator("lfsim.shot_remove", text="删除所选", icon='X')
        row = col.row(align=True)
        row.operator("lfsim.shot_add", text="存为新镜头", icon='ADD')
        row.operator("lfsim.shot_update", text="覆盖所选", icon='FILE_REFRESH')
        box = lay.box().column(align=True)
        box.prop(sh, "name", text="名字")
        box.prop(sh, "notes", text="备注")
        row = box.row(align=True)
        row.prop(sh, "sheets", text="张数")
        row.prop(sh, "bracket", text="包围")
        box = lay.box().column(align=True)
        box.label(text="导出给现场用 (网页，可打印/存 PDF)", icon='EXPORT')
        r = box.row(align=True)
        r.scale_y = 1.3
        r.operator("lfsim.export_plan", text="这个地点的拍摄方案", icon='FILE_TEXT')
        box.operator("lfsim.time_sweep", text="时间扫描 (几天里每半小时一张，挑光最好的时段)", icon='TIME')
        box.operator("lfsim.export_shot", text="只导出当前镜头的拍摄单", icon='FILE')
        box.operator("lfsim.export_project_plan", text="整个项目 (所有地点)", icon='DOCUMENTS')
        row = box.row(align=True)
        row.prop(sh, "render_preview", text="附预览图")
        row.prop(sh, "preview_long_side", text="长边")
        p = scene.get("lfsim_plan_path") or sh.last_path
        if p:
            box.label(text="上次导出：" + os.path.basename(p), icon='CHECKMARK')


class LFSIM_PT_compare(bpy.types.Panel):
    bl_order = 2
    bl_parent_id = "LFSIM_PT_shots"
    bl_options = {'DEFAULT_CLOSED'}
    bl_label = "对比渲染 (时间/天气/功率)"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        lay = self.layout
        for m, t, ic in (('TIME', "按时间对比", 'TIME'), ('WEATHER', "按天气对比", 'OUTLINER_DATA_LIGHTPROBE'),
                         ('POWER', "按灯光功率对比 (选中灯)", 'LIGHT')):
            lay.operator("lfsim.compare", text=t, icon=ic).mode = m
        p = context.scene.get("lfsim_compare_path")
        if p:
            lay.label(text=os.path.basename(p), icon='CHECKMARK')


classes = (
    LFSIM_UL_shots,
    LFSIM_PT_shots,
    LFSIM_PT_compare,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
