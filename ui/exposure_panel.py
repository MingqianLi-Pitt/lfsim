# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panels: ⑤ exposure, metering and film preview."""
from ..core.expocalc import (
    LATITUDE,
    filter_loss_stops,
    filter_mired,
    ratio_advice,
    reciprocity,
    shutter_seconds,
    zone_name,
)
from ..scene.exposure import aperture, exposure_stops, personal_bias, setting_ev, settings
from ..scene.meter import is_fresh, meter_points
import bpy
from ..scene.colls import ROLE, active as _colls_active
import math
from ..core import expocalc, units


class LFSIM_PT_exposure(bpy.types.Panel):
    bl_order = 6
    bl_label = "⑤ 曝光和测光"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        scene = context.scene
        s = settings(scene)
        lay = self.layout
        col = lay.column(align=True)
        col.prop(s, "film")
        row = col.row(align=True)
        row.prop(s, "iso")
        row.prop(s, "iso_follows_film", text="", icon='LINKED')
        if s.use_custom_shutter:
            col.prop(s, "custom_shutter")
        else:
            col.prop(s, "shutter")
        col.prop(s, "use_custom_shutter")
        n, bf = aperture(scene)
        cam_obj = scene.camera
        from ..scene import camera as lfcam
        if cam_obj and cam_obj.type == 'CAMERA' and lfcam.is_lfsim(cam_obj.data):
            row = col.row(align=True)
            row.operator("lfsim.aperture_step", text="", icon='TRIA_LEFT').step = -1
            row.prop(cam_obj.data.lfsim, "f_number", text="光圈 f/")
            row.operator("lfsim.aperture_step", text="", icon='TRIA_RIGHT').step = 1
            col.label(text="◀ ▶ 每次 1/3 档 · 镜头最大 f/%g" % cam_obj.data.lfsim.max_aperture)
        else:
            col.prop(s, "fallback_aperture")
        col = lay.column(align=True)
        col.prop(s, "filter1")
        col.prop(s, "filter2")
        col.prop(s, "exposure_comp")
        box = lay.box().column(align=True)
        t = shutter_seconds(s)
        box.label(text="%s  %s  ISO %d" % (units.fstop_str(n), units.shutter_str(t), s.iso))
        box.label(text="设定 EV %.1f (ISO 100)" % setting_ev(scene))
        if bf > 1.0001:
            box.label(text="皮腔补偿 +%.2f 档 (有效 %s)" % (math.log2(bf), units.fstop_str(n * math.sqrt(bf))))
        fl = filter_loss_stops(s)
        if fl:
            box.label(text="滤镜损失 −%.2f 档, 色温偏移 %+.0f mired" % (fl, filter_mired(s)))
        r = reciprocity(s)
        if r > 0.01:
            box.label(text="倒易律补偿 +%.2f 档" % r, icon='INFO')
        pb = personal_bias(s)
        if abs(pb) > 0.01:
            box.label(text="个人校准 (复盘得来) %+.2f 档" % pb, icon='DRIVER')
        box.label(text="曝光倍率 %+.2f 档%s" % (exposure_stops(scene),
                  " (在胶片曲线前应用)" if scene.lfsim_film.enabled else ""))


class LFSIM_PT_exposure_advanced(bpy.types.Panel):
    bl_order = 9
    bl_parent_id = "LFSIM_PT_exposure"
    bl_label = "高级"
    bl_options = {'DEFAULT_CLOSED'}
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        s = settings(context.scene)
        lay = self.layout
        col = lay.column(align=True)
        col.prop(s, "include_bellows")
        col.prop(s, "include_reciprocity")
        col.prop(s, "meter_c")
        lay.operator("lfsim.calibrate_sky", icon='WORLD')
        lay.operator("lfsim.apply_exposure", icon='FILE_REFRESH')


class LFSIM_PT_meter(bpy.types.Panel):
    bl_order = 1
    bl_parent_id = "LFSIM_PT_exposure"
    bl_label = "测光"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        scene = context.scene
        lay = self.layout
        col = lay.column(align=True)
        row = col.row(align=True)
        row.scale_y = 1.2
        row.operator("lfsim.add_meter", text="放测光点", icon='LIGHT_SUN')
        row.operator("lfsim.measure", text="测光", icon='PLAY')
        col.label(text="选中人物再放 = 放在脸前；什么都不选 = 去场景里点一下")
        c = scene.lfsim_exp.meter_c
        for ob in meter_points(scene):
            box = lay.box().column(align=True)
            head = box.row(align=True)
            head.operator("lfsim.meter_select", text=ob.name, icon='EMPTY_SINGLE_ARROW', emboss=False).name = ob.name
            head.operator("lfsim.meter_remove", text="", icon='X', emboss=False).name = ob.name
            if "lfsim_amb_lux" not in ob:
                box.label(text="还没测：点「测光」")
                continue
            if not is_fresh(scene, ob.get("lfsim_key")):
                box.label(text="读数过期了 (时间、曝光、灯或位置改过)：再点一次「测光」", icon='TIME')
            amb = ob["lfsim_amb_lux"]
            fl = ob["lfsim_flash_lxs"]
            box.label(text="环境光 %.0f lux · EV %.1f (ISO 100)" % (amb, units.ev100_from_lux(amb, c)))
            nat = ob.get("lfsim_nat_lux")
            if nat is not None and nat > 0:
                t = scene.lfsim_exp
                total = amb + fl / expocalc.shutter_seconds(t)
                art = max(total - nat, 0.0)
                if art > 0.01 * nat:
                    box.label(text="其中自然光 %.1f lux · 灯比自然光亮 %+.1f 档" % (nat, math.log2(art / nat)))
            if fl > 0:
                gn_like = math.sqrt(fl * 100.0 / c)
                box.label(text="闪光 %.0f lux·s (ISO 100 相当于 f/%.1f)" % (fl, gn_like))
            box.label(text="入射表建议光圈 %s" % units.fstop_str(ob["lfsim_rec_n"]))
            dev = ob.get("lfsim_dev_stops", 0.0)
            if abs(dev) < 0.17:
                box.label(text="现在的光圈快门正好", icon='CHECKMARK')
            else:
                box.label(text="现在的设定%s %.1f 档" % ("过曝" if dev > 0 else "欠曝", abs(dev)), icon='ERROR')
            from ..scene.meter import colour_report
            rep = colour_report(scene, ob)
            if rep:
                cb = box.column(align=True)
                for i, line in enumerate(rep["lines"]):
                    cb.label(text=line, icon='COLOR' if i == 0 else 'BLANK1')
                row = cb.row(align=True)
                if rep["filter"]:
                    row.operator("lfsim.apply_colour_filter", text="加 %s" % rep["filter"],
                                 icon='ADD').filter_id = rep["filter"]
                for lname, gid in rep["gels"].items():
                    op = row.operator("lfsim.apply_gel", text="%s 加 %s" % (lname.split(" · ")[0], units.GELS[gid][0]),
                                      icon='ADD')
                    op.light, op.gel = lname, gid
        lay.separator()
        col = lay.column(align=True)
        col.operator("lfsim.analyze", text="曝光分区分析 (整张照片哪里过曝、哪里死黑)", icon='IMAGE_RGB')
        st = scene.get("lfsim_zone_stats")
        if st:
            box = lay.box().column(align=True)
            if not is_fresh(scene, scene.get("lfsim_zone_key")):
                box.label(text="下面是旧结果：场景改过，重新分析", icon='TIME')
            box.label(text="画面中间亮度 %+.1f 档 (≈ %s)" % (st["median"], zone_name(st["median"])))
            box.label(text="胶片能记录 %+.1f ~ %+.1f 档" % (st["lo"], st["hi"]))
            box.label(text="%.0f%% 的画面会过曝 (一般是天空)" % st["over"],
                      icon='ERROR' if st["over"] > 2 else 'CHECKMARK')
            box.label(text="%.0f%% 的画面会死黑" % st["under"], icon='ERROR' if st["under"] > 10 else 'CHECKMARK')
            spots = scene.get("lfsim_spot")
            if spots:
                for k in spots.keys():
                    box.label(text="%s: %+.1f 档 (≈ %s)" % (k, spots[k], zone_name(spots[k])))
            box.label(text="要看彩色分区图：「出一张预览」选伪色")
        row = lay.row(align=True)
        row.operator("lfsim.place_zone", icon='EYEDROPPER')
        row.operator("lfsim.face_ratio", icon='USER')
        ob = _colls_active(context)
        p = ob
        while p is not None and p.get(ROLE) != "PERSON":
            p = p.parent
        if p is not None and "lfsim_ratio" in p:
            l, r, f, st = p["lfsim_ratio"]
            box = lay.box().column(align=True)
            box.label(text="%s 脸部：画面左 %.0f / 右 %.0f lux，差 %.1f 档" % (p.name, l, r, st))
            box.label(text=ratio_advice(st))
        if ob is not None and ob.type == 'LIGHT' and getattr(ob.data, "lfsim", None) and ob.data.lfsim.head:
            lay.operator("lfsim.power_by_ratio", icon='LIGHT')


class LFSIM_PT_film(bpy.types.Panel):
    bl_order = 2
    bl_parent_id = "LFSIM_PT_exposure"
    bl_options = {'DEFAULT_CLOSED'}
    bl_label = "胶片预览的选项"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        scene = context.scene
        fs = scene.lfsim_film
        lay = self.layout
        lay.label(text="「出一张预览」选胶片或伪色时用")
        lay.prop(fs, "show_filters")
        f = units.FILMS[scene.lfsim_exp.film]
        box = lay.box().column(align=True)
        if f[3] is True:
            box.label(text="反转片：按灯箱上看到的正片显示")
            box.label(text="日光平衡 %d K；阴天、蓝调会偏蓝" % f[2])
        elif f[3] is False:
            box.label(text="负片：按扫描后的正片显示")
        else:
            box.label(text="无胶片曲线（线性）")
        lo, hi = LATITUDE[f[3]]
        box.label(text="伪色：相对中灰的档数；宽容度 %+.1f ~ %+.1f 档" % (lo, hi))
        box.label(text="曲线为近似拟合，用于预览", icon='INFO')


class LFSIM_OT_apply_colour_filter(bpy.types.Operator):
    """Put this colour filter in front of the lens (in a free filter slot). Meter again afterwards"""
    bl_idname = "lfsim.apply_colour_filter"
    bl_label = "加滤镜"
    bl_options = {'REGISTER', 'UNDO'}

    filter_id: bpy.props.StringProperty()

    def execute(self, context):
        s = context.scene.lfsim_exp
        if self.filter_id not in units.LENS_FILTERS:
            return {'CANCELLED'}
        colour = [k for k, v in units.LENS_FILTERS.items() if v[1] != 0.0]
        # the suggestion is the one colour filter for the light as it is: swap, don't stack
        if s.filter2 in colour:
            s.filter2 = "NONE"
        if s.filter1 == "NONE" or s.filter1 in colour:
            s.filter1 = self.filter_id
        else:
            s.filter2 = self.filter_id
        from .. import i18n
        i18n.report(self, {'INFO'}, "已加 %s：再点一次「测光」" % self.filter_id)
        return {'FINISHED'}


class LFSIM_OT_apply_gel(bpy.types.Operator):
    """Put this gel on the light (first free gel slot). Meter again afterwards"""
    bl_idname = "lfsim.apply_gel"
    bl_label = "加色片"
    bl_options = {'REGISTER', 'UNDO'}

    light: bpy.props.StringProperty()
    gel: bpy.props.StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.light)
        if ob is None or ob.type != 'LIGHT' or self.gel not in units.GELS:
            return {'CANCELLED'}
        ls = ob.data.lfsim
        colour = [k for k, v in units.GELS.items() if v[1] != 0.0]
        if ls.gel2 in colour:               # swap the colour gel, don't stack a second one
            ls.gel2 = "NONE"
        if ls.gel1 == "NONE" or ls.gel1 in colour:
            ls.gel1 = self.gel
        else:
            ls.gel2 = self.gel
        from .. import i18n
        i18n.report(self, {'INFO'}, "已给灯加色片：再点一次「测光」")
        return {'FINISHED'}


class LFSIM_OT_aperture_step(bpy.types.Operator):
    """Open up or stop down by a third of a stop, on the marked scale"""
    bl_idname = "lfsim.aperture_step"
    bl_label = "光圈 1/3 档"
    bl_options = {'REGISTER', 'UNDO'}

    step: bpy.props.IntProperty(default=1)

    def execute(self, context):
        cam = context.scene.camera
        if cam is None or cam.type != 'CAMERA' or not hasattr(cam.data, "lfsim"):
            return {'CANCELLED'}
        s = cam.data.lfsim
        n = units.true_aperture(s.f_number)
        k = round(6.0 * math.log2(n)) + self.step      # f-number scale: 1/3 stop = factor 2^(1/6)
        new = units.snap_aperture(2.0 ** (k / 6.0))
        if new < s.max_aperture - 1e-6:
            new = s.max_aperture
        s.f_number = min(new, 256.0)
        return {'FINISHED'}


classes = (
    LFSIM_OT_apply_colour_filter,
    LFSIM_OT_apply_gel,
    LFSIM_OT_aperture_step,
    LFSIM_PT_exposure,
    LFSIM_PT_exposure_advanced,
    LFSIM_PT_meter,
    LFSIM_PT_film,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
