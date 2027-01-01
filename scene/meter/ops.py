# SPDX-License-Identifier: GPL-3.0-or-later
"""Meter operators and registration."""

import math
import bpy
from .. import refresh
from ... import i18n
from ..colls import ROLE, active as _colls_active, selected as _colls_selected
from bpy.props import EnumProperty, FloatProperty, IntProperty
from mathutils import Vector
from ...core import units
from .bake import render_irradiance
from .frame import ZONE_ITEMS, analyze_frame, face_spot, frame_readings, spot_reading
from .fresh import _forget_keys
from .points import _meter_at_face, add_meter_point, flash_light_objects, meter_points, sync_person_meters
from .readings import _flash_rescale, face_ratio, light_contributions, measure_all


class LFSIM_OT_place_zone(bpy.types.Operator):
    bl_idname = "lfsim.place_zone"
    bl_label = "放到第 N 区"
    bl_description = ("Spot-meter the selected object in the camera view and change the shutter "
                      "(or aperture) so it lands on the zone you choose, as with a spot meter")
    bl_options = {'REGISTER', 'UNDO'}

    zone: EnumProperty(name="放到", items=ZONE_ITEMS, default="6")
    mode: EnumProperty(name="调整", items=(
        ("SHUTTER", "快门", "Change the shutter (flash is not affected)"),
        ("APERTURE", "光圈", "Change the aperture (affects ambient and flash)")), default="SHUTTER")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=320)

    def execute(self, context):
        from .. import exposure
        scene = context.scene
        ob = _colls_active(context)
        if scene.camera is None or ob is None:
            i18n.report(self, {'ERROR'}, "需要场景相机和选中的物体")
            return {'CANCELLED'}
        _stats, stops = analyze_frame(scene)
        target = ob
        if ob.get(ROLE) == "PERSON":
            for c in ob.children:
                if c.type == 'MESH':
                    target = c
                    break
        person = ob
        while person is not None and person.get(ROLE) != "PERSON":
            person = person.parent
        r = face_spot(scene, stops, person) if person is not None else None
        if r is None:
            r = spot_reading(scene, stops, ob if ob.type == 'MESH' else target)
        if r is None:
            i18n.report(self, {'ERROR'}, "物体不在画面里")
            return {'CANCELLED'}
        delta = (int(self.zone) - 5) - r
        if self.mode == 'SHUTTER':
            from ..exposure import solve_shutter_for
            t0, t = solve_shutter_for(scene, delta)
            msg = "%s点测 %+.1f 档 → 放到 %s 区：快门 %s → %s" % ("脸部" if person is not None else "", 
                r, self.zone, units.shutter_str(t0), units.shutter_str(t))
            if flash_light_objects(scene):
                msg += "（闪光不受快门影响，闪光为主时请用光圈模式）"
        else:
            cam = scene.camera.data
            n0, _bf = exposure.aperture(scene)
            n = units.snap_aperture(n0 * 2.0 ** (-delta / 2.0))
            from .. import camera as lfcam
            if lfcam.is_lfsim(cam):
                cam.lfsim.f_number = n
            else:
                scene.lfsim_exp.fallback_aperture = n
            msg = "%s点测 %+.1f 档 → 放到 %s 区：光圈 %s → %s" % ("脸部" if person is not None else "", 
                r, self.zone, units.fstop_str(n0), units.fstop_str(n))
        refresh.exposure(scene)
        _stats, stops = analyze_frame(scene)
        scene["lfsim_spot"] = frame_readings(scene, stops, [ob])
        i18n.report(self, {'INFO'}, msg)
        return {'FINISHED'}


class LFSIM_OT_face_ratio(bpy.types.Operator):
    bl_idname = "lfsim.face_ratio"
    bl_label = "测脸部光比"
    bl_description = "Incident readings on both sides of the selected person's face: the lighting ratio"

    def execute(self, context):
        scene = context.scene
        ob = _colls_active(context)
        if ob is None:
            i18n.report(self, {'ERROR'}, "先选中人物")
            return {'CANCELLED'}
        while ob.parent is not None and ob.get(ROLE) != "PERSON":
            ob = ob.parent
        left, right, front = face_ratio(scene, ob)
        hi, lo = max(left, right), max(min(left, right), 1e-6)
        stops = math.log2(hi / lo)
        ob["lfsim_ratio"] = (left, right, front, stops)
        bright = "画面左侧" if left > right else "画面右侧"
        i18n.report(self, {'INFO'}, "%s亮：差 %.1f 档 (光比 1:%.1f)，正面 %.0f lux" % (
            bright, stops, 2 ** stops, front))
        return {'FINISHED'}


class LFSIM_OT_add_meter(bpy.types.Operator):
    bl_idname = "lfsim.add_meter"
    bl_label = "添加测光点"
    bl_description = ("人物选中时：放在他/她脸前 (像拿入射表对着相机)。"
                      "没选人物时：在 3D 视图里点一下要测的位置，右键或 Esc 取消")
    bl_options = {'REGISTER', 'UNDO'}

    def invoke(self, context, event):
        ob = _colls_active(context)
        while ob is not None and ob.get(ROLE) != "PERSON":
            ob = ob.parent
        if ob is not None:
            mp = _meter_at_face(context, ob)
            i18n.report(self, {'INFO'}, "%s 已放在 %s 脸前" % (mp.name, ob.name))
            return {'FINISHED'}
        if context.area is None or context.area.type != 'VIEW_3D':
            add_meter_point(context)
            i18n.report(self, {'INFO'}, "测光点放在 3D 游标处")
            return {'FINISHED'}
        context.window_manager.modal_handler_add(self)
        context.area.header_text_set("在场景里点一下要测光的位置 (会自动朝向相机) · 右键 / Esc 取消")
        context.window.cursor_modal_set('EYEDROPPER')
        return {'RUNNING_MODAL'}

    def _done(self, context):
        context.area.header_text_set(None)
        context.window.cursor_modal_restore()

    def modal(self, context, event):
        if event.type in {'RIGHTMOUSE', 'ESC'}:
            self._done(context)
            return {'CANCELLED'}
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            from bpy_extras import view3d_utils
            region, rv3d = context.region, context.region_data
            if region is None or rv3d is None or region.type != 'WINDOW':
                return {'PASS_THROUGH'}
            co = (event.mouse_region_x, event.mouse_region_y)
            origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, co)
            direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, co)
            for _k in range(8):             # look through the hazer's volume box
                hit, loc, normal, _i, hob, _m = context.scene.ray_cast(
                    context.view_layer.depsgraph, origin, direction)
                if not hit or hob is None or hob.get(ROLE) != "HAZE":
                    break
                origin = loc + direction.normalized() * 1e-3
            self._done(context)
            if not hit:
                i18n.report(self, {'WARNING'}, "没点到物体，请点在地面、墙或人身上")
                return {'CANCELLED'}
            person = hob
            while person is not None and person.get(ROLE) != "PERSON":
                person = person.parent
            if person is None and hob is not None and hob.get("lfsim_real_human") is None:
                p = hob.parent
                while p is not None and not p.get("lfsim_real_human"):
                    p = p.parent
                person = p.parent if p is not None else None
            if person is not None and person.get(ROLE) == "PERSON":
                mp = _meter_at_face(context, person)
            else:
                mp = add_meter_point(context, loc + normal * 0.05)
            for o in context.view_layer.objects:
                o.select_set(False)
            mp.select_set(True)
            context.view_layer.objects.active = mp
            i18n.report(self, {'INFO'}, "已添加 %s，点「测光」读数" % mp.name)
            return {'FINISHED'}
        return {'RUNNING_MODAL'}


class LFSIM_OT_meter_remove(bpy.types.Operator):
    bl_idname = "lfsim.meter_remove"
    bl_label = "删除测光点"
    bl_options = {'REGISTER', 'UNDO'}
    name: bpy.props.StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if ob is not None and ob.get(ROLE) == "METER":
            bpy.data.objects.remove(ob, do_unlink=True)
        return {'FINISHED'}


class LFSIM_OT_meter_select(bpy.types.Operator):
    bl_idname = "lfsim.meter_select"
    bl_label = "选中测光点"
    bl_description = "选中它 (然后按 G 可以移动)"
    bl_options = {'REGISTER', 'UNDO'}
    name: bpy.props.StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if ob is None:
            return {'CANCELLED'}
        for o in context.view_layer.objects:
            o.select_set(False)
        ob.hide_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {'FINISHED'}


class LFSIM_OT_measure(bpy.types.Operator):
    bl_idname = "lfsim.measure"
    bl_label = "测光"
    bl_description = "对所有测光点做入射测光 (朝向相机)，几秒钟"

    samples: IntProperty(name="采样", default=256, min=16, max=4096)

    def execute(self, context):
        scene = context.scene
        pts = meter_points(scene)
        if not pts:
            i18n.report(self, {'WARNING'}, "没有测光点：先添加测光点")
            return {'CANCELLED'}
        sync_person_meters(scene)
        from .. import perf
        perf.backup()
        with perf.timed(scene, "测光"):
            res = measure_all(scene, pts, self.samples)
        for ob, (amb, fl, n) in res.items():
            i18n.report(self, {'INFO'}, "%s: 环境 %.0f lux (EV %.1f), 闪光 %.0f lux·s → %s" % (
                ob.name, amb, units.ev100_from_lux(amb, scene.lfsim_exp.meter_c), fl, units.fstop_str(n)))
        return {'FINISHED'}


class LFSIM_OT_analyze(bpy.types.Operator):
    bl_idname = "lfsim.analyze"
    bl_label = "曝光分区分析"
    bl_description = ("Render the camera view small and map every pixel to stops from "
                      "mid grey, against the film's latitude")

    def execute(self, context):
        scene = context.scene
        if scene.camera is None:
            return {'CANCELLED'}
        stats, stops = analyze_frame(scene)
        readings = frame_readings(scene, stops, _colls_selected(context))
        scene["lfsim_spot"] = readings
        msg = "中位 %+.1f 档, 高光过曝 %.1f%%, 暗部死黑 %.1f%%" % (
            stats["median"], stats["over"], stats["under"])
        i18n.report(self, {'INFO'}, msg)
        for area in context.screen.areas if context.screen else []:
            if area.type == 'IMAGE_EDITOR':
                area.spaces.active.image = bpy.data.images.get("LFSim 曝光分区")
        return {'FINISHED'}


class LFSIM_OT_calibrate_sky(bpy.types.Operator):
    bl_idname = "lfsim.calibrate_sky"
    bl_label = "按实测校准天空"
    bl_description = ("Enter your real incident reading taken at the location; the sky "
                      "and sun are scaled so the active meter point reads the same")
    bl_options = {'REGISTER', 'UNDO'}

    measured_ev: FloatProperty(name="实测 EV (ISO 100, 入射)", default=12.0)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        scene = context.scene
        ob = _colls_active(context)
        if ob is None or ob.get(ROLE) != "METER":
            pts = meter_points(scene)
            if not pts:
                i18n.report(self, {'ERROR'}, "需要一个测光点")
                return {'CANCELLED'}
            ob = pts[0]
        lights = [o for o in scene.objects if o.type == 'LIGHT' and o.get(ROLE) != "SUN"]
        cam = scene.camera
        loc = ob.matrix_world.translation.copy()
        normal = (cam.matrix_world.translation - loc) if cam else Vector((0, 0, 1))
        e = render_irradiance(scene, loc, normal, 256, hidden=lights)
        sim = units.w_to_lux(e)
        target = units.lux_from_ev100(self.measured_ev, scene.lfsim_exp.meter_c)
        if sim <= 0:
            return {'CANCELLED'}
        sk = scene.lfsim_sky
        sk.calibration *= target / sim
        i18n.report(self, {'INFO'}, "天空校准系数 ×%.2f" % sk.calibration)
        return {'FINISHED'}


class LFSIM_OT_power_by_ratio(bpy.types.Operator):
    bl_idname = "lfsim.power_by_ratio"
    bl_label = "按光比设功率"
    bl_description = ("Set the active LFSim light's power so that, at the meter point, it is "
                      "N stops brighter (or darker) than the natural light alone")
    bl_options = {'REGISTER', 'UNDO'}

    stops: FloatProperty(name="灯比自然光 (档)", default=1.0, min=-6.0, max=10.0, step=33)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        from .. import gear
        scene = context.scene
        light = _colls_active(context)
        if light is None or light.type != 'LIGHT' or not light.data.lfsim.head:
            i18n.report(self, {'ERROR'}, "先选中一盏 LFSim 灯")
            return {'CANCELLED'}
        pts = meter_points(scene)
        if not pts:
            i18n.report(self, {'ERROR'}, "需要一个测光点")
            return {'CANCELLED'}
        if light.hide_render:
            i18n.report(self, {'ERROR'}, "这盏灯关着 (渲染隐藏)")
            return {'CANCELLED'}
        cache = light_contributions(scene, pts[:1])
        i = cache["pts"][pts[0].name]
        e_nat = cache["nat"][i]
        c = cache["per"].get(light.name)
        e_one = (c["e"][i] * 2.0 ** (light.data.lfsim.power_stops - c["stops"]) * _flash_rescale(scene, c, light)
                 if c else 0.0)
        if e_one <= 0 or e_nat <= 0:
            i18n.report(self, {'ERROR'}, "灯没有照到测光点")
            return {'CANCELLED'}
        ls = light.data.lfsim
        want = e_nat * 2.0 ** self.stops
        new = ls.power_stops + math.log2(want / e_one)
        lo = ls.power_min if ls.kind else (gear.head(light.data) or {}).get("power_min_stops", -10.0)
        ls.power_stops = max(lo, min(0.0, new))
        if new > 0.0:
            i18n.report(self, {'WARNING'}, "满功率也不够：差 %.1f 档，把灯移近或换更强的灯" % new)
        elif new < lo:
            i18n.report(self, {'WARNING'}, "最低功率仍太亮：多 %.1f 档，把灯移远、加 ND 或柔光" % (lo - new))
        else:
            i18n.report(self, {'INFO'}, "功率设为 %s" % units.fraction_str(ls.power_stops))
        return {'FINISHED'}


classes = (
    LFSIM_OT_add_meter,
    LFSIM_OT_meter_remove,
    LFSIM_OT_meter_select,
    LFSIM_OT_measure,
    LFSIM_OT_analyze,
    LFSIM_OT_calibrate_sky,
    LFSIM_OT_power_by_ratio,
    LFSIM_OT_place_zone,
    LFSIM_OT_face_ratio,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    for h in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.load_post):
        if _forget_keys not in h:
            h.append(_forget_keys)


def unregister():
    for h in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.load_post):
        if _forget_keys in h:
            h.remove(_forget_keys)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
