# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panels: ④ lights and light shaping."""
from ..scene.gear import db, gel_loss_and_mired, is_flash, lfsim_lights, light_summary, modifier
from ..scene.shaping import PANELS
import bpy
from .widgets import fold
import math
from ..scene.colls import ROLE, active as _colls_active
from ..core import units


def draw_light_settings(lay, scene, ob):
    """Everything about the selected light; every value can be changed."""
    ld = ob.data
    ls = ld.lfsim
    box = lay.box()
    col = box.column(align=True)
    col.label(text="选中的灯：" + ob.name, icon='LIGHT_SPOT')
    # basic: what you change most
    col.prop(ls, "preset", text="")
    col.prop(ls, "modifier", text="")
    rgb_colour = ls.kind == 'CONTINUOUS' and ls.emitter == 'RGB'
    if rgb_colour:
        col.row(align=True).prop(ls, "rgb_mode", expand=True)
    row = col.row(align=True)
    row.prop(ls, "power_stops")
    if rgb_colour and ls.rgb_mode == 'COLOR':
        row.prop(ls, "rgb_color", text="")
    else:
        row.prop(ls, "cct")
    row = col.row(align=True)
    row.operator("lfsim.orbit", text="绕主体拖动", icon='ORIENTATION_GIMBAL')
    row.operator("lfsim.light_pattern", text="经典布光位", icon='LIGHT_SPOT')
    # everything else, folded
    more = fold(box, "lfsim_light_more", "更多参数 (类型、瓦数、色温范围、发光面、色片、灯架…)")
    if more is not None:
        c = more.column(align=True)
        c.prop(ls, "label", text="名字")
        c.prop(ls, "kind", expand=True)
        if ls.kind == 'FLASH':
            c.prop(ls, "ws")
            c.prop(ls, "gn")
        else:
            c.prop(ls, "emitter", text="发光")
            c.prop(ls, "watts")
            c.prop(ls, "lux_1m")
            row = c.row(align=True)
            row.prop(ls, "cct_min", text="色温下限")
            row.prop(ls, "cct_max", text="上限")
            if ls.cct_max > ls.cct_min and ls.emitter in {'LED', 'RGB'}:
                c.prop(ls, "warm_output", text="暖端亮度 (相对冷端)")
            if ls.emitter == 'RGB' and ls.rgb_mode == 'CCT':
                c.prop(ls, "tint_gm")
        c.prop(ls, "power_min")
        m = modifier(ld)
        if m.get("proxy") == "none" and m.get("kind") == "spot":
            c.prop(ls, "beam")
            row = c.row(align=True)
            row.prop(ls, "emit_w", text="发光面宽")
            row.prop(ls, "emit_h", text="高")
            if ls.emit_w <= 0.05:
                c.prop(ls, "source_size")
        c.prop(ls, "gel1")
        c.prop(ls, "gel2")
        c.prop(ls, "stand")
        c.prop(ls, "measured_ref", text="实测 1 米 (%s)" % ("f/ @ISO100" if is_flash(ld) else "lux"))
        more.operator("lfsim.light_save_preset", icon='IMPORT')
        more.operator("lfsim.gear_add_modifier", text="存为我的附件", icon='MESH_PLANE')
    info = box.column(align=True)
    info.label(text=light_summary(ld, scene))
    from ..scene.gear import modifier_summary
    ms = modifier_summary(ls)
    if ms:
        info.label(text=ms)
    from ..scene.gear import lamp_kelvin, light_colour, bicolour_factor
    from .. import i18n
    if ls.kind == 'CONTINUOUS' and ls.emitter == 'RGB' and ls.rgb_mode == 'COLOR':
        _c, _u, lum = light_colour(ls)
        info.label(text=i18n.tr("彩色光 · 亮度是白光的 %.0f%%") % (100 * lum))
    else:
        txt = i18n.tr("色温 %.0f K") % lamp_kelvin(ls)
        if ls.kind == 'CONTINUOUS' and ls.emitter == 'TUNGSTEN' and ls.power_stops < -0.05:
            txt += i18n.tr(" (调暗后变暖)")
        f = bicolour_factor(ls)
        if abs(f - 1.0) > 0.01:
            txt += i18n.tr(" · 这个色温亮度 %.0f%%") % (100 * f)
        info.label(text=txt)
    subj = None
    for con in ob.constraints:
        if con.type == 'DAMPED_TRACK' and con.target:
            subj = con.target.matrix_world.translation
    p = ob.matrix_world.translation
    from ..scene import gravity
    h = gravity.height_above_ground(scene, ob)
    if subj is not None:
        info.label(text="距被摄 %.2f m · 离地 %.2f m" % ((p - subj).length, h))
    st = db()["stands"].get(ls.stand)
    if st and st.get("max_m") and h > st["max_m"]:
        info.label(text="超过 %s 最高 %.1f m" % (st["name"], st["max_m"]), icon='ERROR')
    if st and st.get("min_m") and h < st["min_m"]:
        info.label(text="低于 %s 最低 %.1f m" % (st["name"], st["min_m"]), icon='ERROR')
    info.label(text="移动：按 G；绕着人转：点上面「绕主体拖动」", icon='INFO')


class LFSIM_PT_gear(bpy.types.Panel):
    bl_order = 5
    bl_label = "④ 灯光和控光"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        scene = context.scene
        lay = self.layout
        col = lay.column(align=True)
        row = col.row(align=True)
        row.operator("lfsim.add_light", icon='LIGHT_SPOT')
        row.operator("lfsim.add_reflector", icon='MESH_CIRCLE')
        draw_shaping_ui(lay, context)
        lights = lfsim_lights(scene)
        ob = _colls_active(context)
        if lights:
            box = lay.box().column(align=True)
            box.label(text="场景里的灯 (点名字选中，之后按 G 移动)", icon='LIGHT')
            for lo in lights:
                r = box.row(align=True)
                r.operator("lfsim.light_select", text=lo.name, icon='RESTRICT_SELECT_OFF',
                           depress=(lo == ob)).name = lo.name
                r.label(text=light_summary(lo.data, scene))
                r.operator("lfsim.light_delete", text="", icon='X').name = lo.name
        else:
            lay.label(text="还没有灯：选中人，点「添加灯」", icon='INFO')
        if ob is not None and ob.type == 'LIGHT' and ob.data.lfsim.head:
            draw_light_settings(lay, scene, ob)
        if ob is not None and ob.get(ROLE) == "REFLECTOR":
            box = lay.box().column(align=True)
            f = db()["reflector_faces"].get(ob.get("lfsim_face", "WHITE"), {})
            box.label(text="%s · %s" % (ob.name, f.get("name", "")))
            box.operator_menu_enum("lfsim.set_reflector_face", "face", text="换面")
            box.operator("lfsim.aim_reflector", icon='CON_TRACKTO')
        if ob is not None and ob.get(ROLE) == "HAZE":
            from ..scene import haze
            haze.draw(lay, ob)
        tools = fold(lay, "lfsim_gear_tools", "更多工具 (柔光布、黑旗、造雾机、入镜检查…)")
        if tools is not None:
            tools.operator("lfsim.add_panel", text="加柔光布 / 黑旗", icon='MESH_PLANE')
            tools.operator("lfsim.add_hazer", text="加造雾机 (让光束显出来)", icon='OUTLINER_OB_VOLUME')
            row = tools.row(align=True)
            row.operator("lfsim.frame_check", icon='HIDE_OFF')
            from ..scene.colls import scene_coll
            coll = scene_coll(scene, "LFSim 器材模型", create=False)
            row.operator("lfsim.toggle_gear_render", text="渲染里显示灯架", icon='RESTRICT_RENDER_ON'
                         if (coll is None or coll.hide_render) else 'RESTRICT_RENDER_OFF')
        hits = scene.get("lfsim_frame_hits")
        if hits is not None:
            if len(hits):
                for hname in hits:
                    lay.label(text="入镜: " + hname, icon='ERROR')
            else:
                lay.label(text="没有器材入镜", icon='CHECKMARK')


class LFSIM_PT_gear_advanced(bpy.types.Panel):
    bl_order = 9
    bl_parent_id = "LFSIM_PT_gear"
    bl_label = "高级"
    bl_options = {'DEFAULT_CLOSED'}
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        lay = self.layout
        row = lay.row(align=True)
        row.operator("lfsim.recalibrate_lights", icon='FILE_REFRESH')
        row.operator("lfsim.reload_gear", text="重新载入器材库", icon='FILE_REFRESH')


def draw_shaping_ui(layout, context):
    """Info for a selected silk or flag (the add buttons are in ④)."""
    box = layout
    ob = _colls_active(context)
    if ob is not None and ob.get(ROLE) == "PANEL":
        pid = ob.get("lfsim_panel")
        if pid in PANELS:
            _l, _x, _y, td, tf, rf, _n = PANELS[pid]
            if td + tf > 0:
                box.label(text="透光 %.0f%% (约 %.1f 档)，其中散射 %.0f%%" % (
                    (td + tf) * 100, -math.log2(td + tf), tf / (td + tf) * 100))
            else:
                box.label(text="不透光，反射 %.0f%%" % (rf * 100))


classes = (
    LFSIM_PT_gear,
    LFSIM_PT_gear_advanced,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
