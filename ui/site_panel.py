# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panels: ① location and people."""
from ..scene.humans import LOOKS, _person_of, mpfb_available
from ..scene.site import OSM_CREDIT
import bpy
import json
from ..scene.colls import active as _colls_active
from .widgets import fold


def draw_ui(layout, context):
    p = _person_of(_colls_active(context))
    col = layout.column(align=True)
    col.label(text="人物外观 (%s)" % (p.name if p else "未选中 = 全部人物"), icon='USER')
    row = col.row(align=True)
    cur = p.get("lfsim_look_mode", "MANNEQUIN") if p else ""
    for k, n, _d in LOOKS:
        r = row.row(align=True)
        r.enabled = k == "MANNEQUIN" or mpfb_available()
        r.operator("lfsim.person_look", text=n, depress=(k == cur)).mode = k
    if p is not None:
        col.prop(p, "lfsim_hold_height", text="保持离地高度 (坐、跪、站在东西上)")
        b = fold(col, "lfsim_person_adv", "脸部位置和地面")
        if b is not None:
            b.prop(p, "lfsim_face_target", text="脸部目标")
            if p.lfsim_face_target is not None and p.lfsim_face_target.type == 'ARMATURE':
                b.prop_search(p, "lfsim_face_bone", p.lfsim_face_target.data, "bones", text="骨骼")
            from ..scene.colls import face_point
            fp = face_point(p)
            b.label(text="脸部在 (%.2f, %.2f, %.2f) · 离人物原点 %.2f m" % (fp.x, fp.y, fp.z,
                                                                    (fp - p.matrix_world.translation).length))
            b.prop(context.scene, "lfsim_ground_coll", text="地面集合")
    if not mpfb_available():
        col.label(text="雕塑/真人需要 MPFB 插件 (extensions.blender.org)", icon='INFO')
        return
    col.operator("lfsim.real_human", text="重新生成真人 (性别·长相·发型·衣服)", icon='FILE_REFRESH')


class LFSIM_PT_site(bpy.types.Panel):
    bl_order = 2
    bl_label = "① 地点和人物"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        scene = context.scene
        st = scene.lfsim_site
        lay = self.layout
        col = lay.column(align=True)
        row = col.row(align=True)
        row.prop(st, "query", text="", icon='VIEWZOOM')
        row.operator("lfsim.geocode", text="找", icon='WORLD')
        if st.found:
            col.label(text=st.found[:60])
        col.prop(st, "radius")
        r = lay.row(align=True)
        r.scale_y = 1.3
        r.operator("lfsim.import_site", icon='WORLD_DATA')
        if st.cache:
            r.operator("lfsim.rebuild_site", text="", icon='FILE_REFRESH')
        raw = scene.get("lfsim_site_stats")
        if raw:
            s = json.loads(raw)
            box = lay.box().column(align=True)
            box.label(text="建筑 %d · 树 %d · 道路 %d" % (s["buildings"], s["trees"], s["roads"]))
            if s["estimated"]:
                box.label(text="%d 栋高度是估计值 (偏红色)：选中后在「高级」里改高度" % s["estimated"], icon='ERROR')
            lo, hi = s["terrain_range"]
            if hi - lo > 0.5:
                box.label(text="地形高差 %.0f m" % (hi - lo))
            box.label(text=OSM_CREDIT)
        lay.separator()
        draw_ui(lay, context)
        lay.operator("lfsim.add_person", icon='USER')
        lay.separator()
        lay.operator("lfsim.new_location", text="再加一个拍摄地点", icon='SCENE_DATA')


class LFSIM_PT_site_advanced(bpy.types.Panel):
    bl_order = 9
    bl_parent_id = "LFSIM_PT_site"
    bl_label = "高级"
    bl_options = {'DEFAULT_CLOSED'}
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        st = context.scene.lfsim_site
        lay = self.layout
        col = lay.column(align=True)
        col.prop(st, "latitude")
        col.prop(st, "longitude")
        row = lay.row(align=True)
        row.prop(st, "terrain")
        row.prop(st, "winter")
        row = lay.row(align=True)
        row.operator("lfsim.copy_overpass_query", text="复制查询", icon='COPYDOWN')
        row.operator("lfsim.import_site_file", text="从文件导入", icon='FILE')
        lay.operator("lfsim.set_building_height", icon='MOD_LENGTH')
        lay.operator("lfsim.cursor_latlon", icon='PIVOT_CURSOR')


class LFSIM_PT_location(bpy.types.Panel):
    bl_order = 0
    bl_parent_id = "LFSIM_PT_site"
    bl_label = "勘景记录"
    bl_options = {'DEFAULT_CLOSED'}
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        li = context.scene.lfsim_loc
        lay = self.layout
        lay.prop(context.scene, "name", text="地点名")
        c = lay.column(align=True)
        for k in ("address", "access", "power", "best_time", "notes"):
            c.prop(li, k)
        row = lay.row(align=True)
        row.label(text="勘景照片 %d 张" % len(li.photos), icon='IMAGE_DATA')
        row.operator("lfsim.loc_photo_add", text="", icon='ADD')
        row = lay.row(align=True)
        row.operator("lfsim.lib_save_site", icon='IMPORT')
        row.operator("lfsim.lib_load_site", icon='EXPORT')
        if li.library_site:
            lay.label(text="地点库：" + li.library_site, icon='LINKED')


classes = (
    LFSIM_PT_site,
    LFSIM_PT_site_advanced,
    LFSIM_PT_location,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
