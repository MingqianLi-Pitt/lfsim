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
        _draw_own_model(col, p)
    if not mpfb_available():
        col.label(text="雕塑/真人需要 MPFB 插件 (extensions.blender.org)", icon='INFO')
        return
    col.operator("lfsim.real_human", text="重新生成真人 (性别·长相·发型·衣服)", icon='FILE_REFRESH')


def _draw_own_model(col, p):
    from ..scene.ownmodel import model_root, model_armature
    from ..scene import autorig
    root = model_root(p)
    row = col.row(align=True)
    row.operator("lfsim.own_model", text="换成自己的模型…" if root is None else "换一个模型…", icon='IMPORT')
    if root is None:
        return
    row.operator("lfsim.own_model_turn", text="", icon='LOOP_FORWARDS')
    st = autorig.status(p.name)
    arm = model_armature(root)
    if st and st["state"] == "running":
        r = col.row(align=True)
        r.label(text=st["text"], icon='TIME')
        r.operator("lfsim.auto_rig_cancel", text="", icon='X')
        return
    r = col.row(align=True)
    ok, why = autorig.check(autorig.prefs())
    r.enabled = ok
    r.operator("lfsim.auto_rig", text="自动绑骨" if arm is None else "重新绑骨", icon='ARMATURE_DATA')
    if not ok:
        col.label(text=why, icon='INFO')
        col.label(text="设置在：编辑 → 偏好设置 → 扩展 → LFSim")
    if st:
        col.label(text=st["text"], icon='CHECKMARK' if st["state"] == "done" else 'ERROR')
    elif arm is not None:
        col.label(text="有骨骼：在姿态模式里摆姿势，脸部测光点跟着头", icon='CHECKMARK')


def _draw_splat(lay, context):
    from ..scene.splatsite import is_splat, splats
    b = fold(lay, "lfsim_splat_fold", "真实场地 (高斯泼溅)")
    if b is None:
        return
    b.operator("lfsim.import_splat", icon='IMPORT')
    ob = context.active_object
    if not is_splat(ob):
        if splats(context.scene):
            b.label(text="选中泼溅场地来调整", icon='INFO')
        return
    st = ob.lfsim_splat
    c = b.column(align=True)
    n = len(ob.get("lfsim_planes") or [])
    row = c.row(align=True)
    row.prop(st, "plane", text="地面 (共 %d 个平面)" % n)
    row.prop(st, "flip", text="", icon='ARROW_LEFTRIGHT')
    c.prop(st, "scale")
    c.prop(st, "turn")
    c.prop(st, "anchor")
    c.prop(st, "brightness")
    files = ob.get("lfsim_splat_files") or []
    if len(files) > 1:
        c.prop(st, "frame", text="4D 帧 (共 %d)" % len(files))
    b.operator("lfsim.splat_floor", icon='MESH_PLANE')
    b.label(text="只是背景：不参与测光", icon='INFO')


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
            src = s.get("terrain_source")
            if hi - lo > 0.5:
                box.label(text="地形高差 %.0f m" % (hi - lo))
            if src:
                box.label(text="地形：%s" % src)
            if src and ("20 m" in src or "90 m" in src):
                box.label(text="这里地形数据较粗：小坡、台阶可能看不出来", icon='ERROR')
            if s.get("walls"):
                box.label(text="墙和挡土墙 %d 段" % s["walls"])
            box.label(text=OSM_CREDIT)
        _draw_splat(lay, context)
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
