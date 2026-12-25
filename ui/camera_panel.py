# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panels: ③ camera."""
from ..scene.camera import is_lfsim
from ..scene.groundglass import glass_luminance, viewing_aperture
from ..core.optics import (
    CONVERTIBLE,
    bellows_draw,
    camera_warnings,
    dof_center,
    film_size,
    hyperfocal_m,
    lens_edited,
)
import bpy
from .widgets import fold
import math
from ..core import units


def draw_view_buttons(layout):
    row = layout.row(align=True)
    for m, txt, icon in (("CAMERA", "相机", 'VIEW_CAMERA'), ("PERSON", "人物", 'USER'),
                         ("CURSOR", "游标", 'PIVOT_CURSOR'),
                         ("ALL", "全部", 'VIEW_ZOOM')):
        row.operator("lfsim.view", text=txt, icon=icon).mode = m


def draw_camera_ui(layout, cam):
    s = cam.lfsim
    scene = bpy.context.scene
    if not is_lfsim(cam):
        layout.operator("lfsim.make_view_camera", icon='OUTLINER_OB_CAMERA')
        layout.label(text="还不是大画幅相机：点上面的按钮", icon='INFO')
        return

    col = layout.column(align=True)
    row = col.row(align=True)
    row.prop(s, "film_format", text="")
    row.prop(s, "orientation", text="")
    col.prop(s, "lens", text="")
    if s.lens in CONVERTIBLE:
        col.prop(s, "lens_rear_only")
    lp = fold(layout, "lfsim_cam_lens", "镜头参数 (焦距、最大光圈、像场、皮腔都能改)")
    if lp is not None:
        c = lp.column(align=True)
        row = c.row(align=True)
        row.prop(s, "focal_length", text="焦距 mm")
        row.prop(s, "max_aperture", text="最大光圈 f/")
        row = c.row(align=True)
        row.prop(s, "image_circle", text="像场 mm")
        row.prop(s, "max_bellows", text="最长皮腔 mm")
    if s.lens != "CUSTOM" and lens_edited(s):
        layout.label(text="镜头改过预设：方案里写作自定义镜头", icon='INFO')
    layout.prop(s, "focus_distance", text="对焦距离 (m)")
    e = bellows_draw(s)
    stops = 2.0 * math.log2(e / s.focal_length) if e > s.focal_length else 0.0
    near, _foc, far = dof_center(s)
    box = layout.box().column(align=True)
    box.label(text="%.0f mm · 最大光圈 f/%.1f · 皮腔 %.0f mm (+%.1f 档)" % (s.focal_length, s.max_aperture, e, stops))
    box.label(text="f/%s 时景深 %s – %s (光圈在 ⑤ 曝光里改)" % (
        ("%.1f" % s.f_number).rstrip("0").rstrip("."), "%.1f" % near if near else "∞",
        "%.1f m" % far if far else "∞"))
    if s.max_bellows > 0:
        d = s.focus_distance * 1000.0
        fmax = s.max_bellows * d / (s.max_bellows + d) if d > 0 else s.max_bellows
        box.label(text="皮腔 %.0f mm 时，这个距离最长能用约 %.0f mm 的镜头" % (s.max_bellows, fmax))
    for wtxt in camera_warnings(s):
        box.label(text=wtxt, icon='ERROR')
    if s.lens in CONVERTIBLE and s.lens_rear_only:
        box.label(text=CONVERTIBLE[s.lens][3], icon='INFO')

    row = layout.row(align=True)
    row.operator("lfsim.aim_level", text="水平对准", icon='ORIENTATION_VIEW')
    row.operator("lfsim.focus_selected", text="对焦选中", icon='RESTRICT_SELECT_OFF')
    row = layout.row(align=True)
    row.operator("lfsim.tilt_onto_ground", text="焦平面贴地", icon='ORIENTATION_GLOBAL')
    row.operator("lfsim.focus_three_points", text="三点对焦", icon='MESH_DATA')
    row = layout.row(align=True)
    row.prop(scene, "lfsim_overlay", text="真实画框", toggle=True)
    row.prop(scene, "lfsim_dof_overlay", text="景深范围", toggle=True)
    row.prop(scene, "lfsim_north_arrow", text="指北", toggle=True)

    b = fold(layout, "lfsim_cam_moves", "移轴", closed=False, icon='ORIENTATION_GIMBAL')
    if b is not None:          # None while the section is folded
        _draw_movements(b, s)

    b = fold(layout, "lfsim_cam_more", "高级", icon='PREFERENCES')
    if b is not None:
        _draw_advanced(b, s)


def _draw_movements(b, s):
    grid = b.grid_flow(row_major=True, columns=3, even_columns=False, align=True)
    grid.label(text="")
    grid.label(text="前组")
    grid.label(text="后组")
    for lab, fk, rk in (("升降 mm", "front_rise", "rear_rise"), ("横移 mm", "front_shift", "rear_shift"),
                        ("俯仰 °", "front_tilt", "rear_tilt"), ("摇摆 °", "front_swing", "rear_swing")):
        grid.label(text=lab)
        grid.prop(s, fk, text="")
        grid.prop(s, rk, text="")
    if s.front_tilt:
        j = s.focal_length / abs(math.sin(math.radians(s.front_tilt)))
        b.label(text="铰链距离 J = %.2f m (焦平面在镜头下方这么远处转动)" % (j / 1000.0))
    b.operator("lfsim.reset_movements", icon='LOOP_BACK')


def _draw_advanced(b, s):
    row = b.row(align=True)
    row.operator("lfsim.lens_use", icon='OUTLINER_OB_CAMERA')
    row.operator("lfsim.lens_save", icon='IMPORT')
    c = b.column(align=True)
    for k in ("lens_name", "bellows_override", "coc", "long_side_px",
              "use_dof", "natural_vignetting", "bellows_falloff"):
        c.prop(s, k)
    w, h = film_size(s)
    b.label(text="相当于全画幅 %.0f mm (对角线)" % (s.focal_length * 43.27 / math.hypot(w, h)))
    if not (s.front_tilt or s.front_swing or s.rear_tilt or s.rear_swing):
        b.label(text="超焦距 %.1f m" % hyperfocal_m(s))
    b.label(text="移轴极限 (超出会提醒；按你的相机改)")
    c = b.column(align=True)
    for k in ("lim_front_rise", "lim_front_fall", "lim_front_shift", "lim_front_tilt", "lim_front_swing",
              "lim_rear_rise", "lim_rear_shift", "lim_rear_tilt", "lim_rear_swing"):
        c.prop(s, k)
    row = b.row(align=True)
    row.operator("lfsim.make_view_camera", text="重设大画幅相机", icon='OUTLINER_OB_CAMERA')
    row.operator("lfsim.recompile", text="重新编译着色器", icon='FILE_REFRESH')


class LFSIM_PT_view_camera(bpy.types.Panel):
    bl_label = "LFSim 大画幅相机"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "data"

    @classmethod
    def poll(cls, context):
        return getattr(context, "camera", None) is not None

    def draw(self, context):
        draw_camera_ui(self.layout, context.camera)


class LFSIM_PT_side_camera(bpy.types.Panel):
    bl_order = 4
    bl_label = "③ 相机"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        cam = context.scene.camera
        if cam is None or cam.type != 'CAMERA':
            self.layout.operator("lfsim.new_camera", icon='OUTLINER_OB_CAMERA')
            return
        draw_camera_ui(self.layout, cam.data)


def draw_ui(layout, scene):
    g = scene.lfsim_gg
    col = layout.column(align=True)
    col.label(text="「出一张预览」选毛玻璃时用这些设置")
    col.prop(g, "aperture")
    row = col.row(align=True)
    row.prop(g, "inverted")
    row.prop(g, "fresnel")
    row = col.row(align=True)
    row.prop(g, "grid")
    row.prop(g, "grid_mm", text="")
    col.prop(g, "cut_corners")
    row = col.row(align=True)
    row.prop(g, "auto_brightness")
    row.prop(g, "adapt_stops")
    row = col.row(align=True)
    row.prop(g, "loupe")
    row.prop(g, "loupe_zoom")
    col.operator("lfsim.loupe_here", icon='VIEWZOOM')
    n, n_eff = viewing_aperture(scene)
    box = layout.box().column(align=True)
    box.label(text="看片光圈 %s (有效 %s)" % (units.fstop_str(n), units.fstop_str(n_eff)))
    # brightness of a mid-grey subject on the glass, from the first meter reading
    from ..scene import meter
    pts = meter.meter_points(scene)
    if pts and "lfsim_amb_lux" in pts[0]:
        lux = pts[0]["lfsim_amb_lux"]
        scene_cd = units.MID_GREY * lux / math.pi
        gg = glass_luminance(scene, scene_cd)
        box.label(text="中灰在毛玻璃上约 %.2f cd/m²" % gg)
        if gg < 0.03:
            box.label(text="几乎看不见：带手电和放大镜，先在亮时对好焦", icon='ERROR')
        elif gg < 0.3:
            box.label(text="很暗：要用遮光布，等眼睛适应 1–2 分钟")
        else:
            box.label(text="亮度够，正常对焦")
    box.label(text="看片光圈只用于这个视图；拍摄单仍按拍摄光圈", icon='INFO')


class LFSIM_PT_groundglass(bpy.types.Panel):
    bl_order = 1
    bl_parent_id = "LFSIM_PT_side_camera"
    bl_options = {'DEFAULT_CLOSED'}
    bl_label = "毛玻璃预览的选项"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        draw_ui(self.layout, context.scene)


classes = (
    LFSIM_PT_view_camera,
    LFSIM_PT_side_camera,
    LFSIM_PT_groundglass,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
