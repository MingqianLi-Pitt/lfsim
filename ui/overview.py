# SPDX-License-Identifier: GPL-3.0-or-later
"""Overview panel, one preview-mode switch, collected warnings, a status
line in the 3D view header and a pie menu (Alt+Shift+Q)."""

import math

import bpy
from ..scene import refresh

from .. import i18n
from bpy.props import EnumProperty, IntProperty

from ..core import units, expocalc, sun
from . import camera_panel
from ..scene.checks import collect_warnings
from ..scene.farenv import IMAGE, is_fresh
import json


# What the renders look like (scene.lfsim_preview, used by preview renders and plans)
PREVIEW_ITEMS = (
    ("SOLID", "实体", "", 'SHADING_SOLID', 0),
    ("QUICK", "快速", "", 'SHADING_TEXTURE', 5),
    ("RENDER", "照片", "精确渲染，不加胶片曲线", 'SHADING_RENDERED', 1),
    ("FILM", "胶片", "加上胶片的颜色和反差：最接近冲出来的样子", 'IMAGE_RGB', 2),
    ("FALSE", "伪色", "用颜色标出每处比中灰亮或暗几档：哪里过曝、哪里死黑", 'COLOR', 3),
    ("GG", "毛玻璃", "黑布下看到的对焦屏：上下左右颠倒、暗、中间亮", 'HIDE_OFF', 4),
)
# What the viewport shows: never Cycles, so Blender stays responsive
VIEW_ITEMS = (
    ("SOLID", "摆位置", "只有形状，最快：摆人、摆灯、构图", 'SHADING_SOLID', 0),
    ("QUICK", "看光", "EEVEE 实时显示灯和天空，拖灯马上看到变化 (近似；准确的看「出一张预览」)", 'SHADING_TEXTURE', 1),
)
LOOK_ITEMS = [i for i in PREVIEW_ITEMS if i[0] in {"RENDER", "FILM", "FALSE", "GG"}]


def _view3d_spaces():
    wm = bpy.context.window_manager
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type == 'VIEW_3D':
                yield area.spaces.active


def _get_preview(self):
    sc = self
    gg = getattr(sc, "lfsim_gg", None)
    fs = getattr(sc, "lfsim_film", None)
    if gg is not None and gg.enabled:
        return 4
    if fs is not None and fs.false_colour:
        return 3
    if fs is not None and fs.enabled:
        return 2
    return sc.get("lfsim_preview_base", 0)


def _mode_of(value):
    return next(k for k, _n, _d, _i, v in PREVIEW_ITEMS if v == value)


def _set_preview(self, value):
    sc = self
    mode = _mode_of(value)
    sc["lfsim_preview_base"] = value if value in (0, 1, 5) else 1
    gg, fs = sc.lfsim_gg, sc.lfsim_film
    # switch everything off first, then the one that was asked for
    if gg.enabled and mode != "GG":
        gg.enabled = False
    if fs.false_colour and mode != "FALSE":
        fs.false_colour = False
    if fs.enabled and mode != "FILM":
        fs.enabled = False
    if mode == "FILM":
        fs.enabled = True
    elif mode == "FALSE":
        fs.false_colour = True
    elif mode == "GG":
        gg.enabled = True
    if mode in {"SOLID", "QUICK"}:
        set_view(sc, mode)
    from ..scene import camera as lfcam
    refresh.exposure(sc)
    cam = sc.camera
    if cam is not None and cam.type == 'CAMERA' and lfcam.is_lfsim(cam.data):
        lfcam.push_params(cam.data)


def set_view(scene, mode):
    """Viewport shading: solid or EEVEE material preview. Never rendered
    (Cycles in the viewport re-renders the whole site on every click)."""
    if mode == "QUICK":
        _setup_eevee(scene)
    for sp in _view3d_spaces():
        if mode == "QUICK":
            sp.shading.type = 'MATERIAL'
            sp.shading.use_scene_lights = True
            sp.shading.use_scene_world = True
        else:
            sp.shading.type = 'SOLID'
        sp.shading.use_compositor = 'DISABLED'


def _get_view(self):
    for sp in _view3d_spaces():
        return 1 if sp.shading.type in {'MATERIAL', 'RENDERED'} else 0
    return 0


def _set_view(self, value):
    set_view(self, "QUICK" if value == 1 else "SOLID")


def _setup_eevee(scene):
    """Material preview draws with the scene's EEVEE settings: soft shadows,
    screen-space light bouncing, enough for judging light while moving it."""
    ee = getattr(scene, "eevee", None)
    if ee is None:
        return
    for k, v in (("use_shadows", True), ("shadow_ray_count", 1), ("shadow_step_count", 6),
                 ("use_raytracing", True), ("ray_tracing_method", 'SCREEN'),
                 ("fast_gi_method", 'GLOBAL_ILLUMINATION'), ("use_fast_gi", True),
                 ("taa_samples", 16)):
        if hasattr(ee, k):
            try:
                setattr(ee, k, v)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Warnings collected from every module
# ---------------------------------------------------------------------------


def summary_lines(scene):
    from ..scene import exposure
    es = scene.lfsim_exp
    n, bf = exposure.aperture(scene)
    t = expocalc.shutter_seconds(es)
    film = units.FILMS[es.film][0]
    exp = "%s · %s · %s ISO %d" % (units.fstop_str(n), units.shutter_str(t), film, es.iso)
    if math.log2(bf) >= 0.05:
        exp += " · 皮腔 +%.1f 档" % math.log2(bf)
    lines = [exp]
    sk = scene.lfsim_sky
    if sk.enabled:
        cond = dict((k, v) for k, v, _d in sun.CONDITIONS)[sk.condition]
        lines.append("%d/%d %s · %s" % (sk.month, sk.day, sun.hm(sk.hour), cond))
    return lines


# ---------------------------------------------------------------------------
# Operators and UI
# ---------------------------------------------------------------------------

class LFSIM_OT_preview(bpy.types.Operator):
    bl_idname = "lfsim.preview"
    bl_label = "画面显示"
    bl_description = "摆位置 (实体) 或看光 (EEVEE)"

    mode: EnumProperty(items=[i[:3] for i in VIEW_ITEMS])

    def execute(self, context):
        context.scene.lfsim_preview = self.mode
        return {'FINISHED'}


_RESTORE = {}


def _restore_after_render(scene, *_a):
    st = _RESTORE.pop(scene.name, None)
    if st is not None:
        try:
            scene.render.resolution_percentage = st["pct"]
            scene.lfsim_preview = st["look"]
        except Exception as ex:
            print("LFSim preview restore:", ex)
    for h in (bpy.app.handlers.render_complete, bpy.app.handlers.render_cancel):
        while _restore_handler in h:
            h.remove(_restore_handler)


@bpy.app.handlers.persistent
def _restore_handler(scene, *_a):
    # Called on the render thread: changing scene data here crashes Blender. Do it on the main thread.
    name = scene.name

    def later():
        sc = bpy.data.scenes.get(name)
        if sc is not None:
            _restore_after_render(sc)
        return None
    if bpy.app.background:
        _restore_after_render(scene)
    else:
        bpy.app.timers.register(later, first_interval=0.0)


def exposure_warning(scene):
    """Plain words when the exposure is unmeasured or off by a stop or more (the picture will look washed out or dark)."""
    from ..scene import meter
    pts = meter.meter_points(scene)
    if not pts:
        return None
    ob = pts[0]
    if "lfsim_amb_lux" not in ob or not meter.is_fresh(scene, ob.get("lfsim_key")):
        return "还没测光：图可能太亮 (发白、像起雾) 或太暗。先到 ⑤ 点「测光」，按建议改光圈或快门"
    dev = float(ob.get("lfsim_dev_stops", 0.0))
    if abs(dev) >= 1.0:
        return "曝光差 %.1f 档，图会%s。⑤ 里按建议改光圈或快门" % (abs(dev), "发白、像起雾" if dev > 0 else "偏暗")
    return None


class LFSIM_OT_preview_render(bpy.types.Operator):
    """Render one picture of the camera view in its own window. Blender stays usable; Esc stops it"""
    bl_idname = "lfsim.preview_render"
    bl_label = "出一张预览"

    look: EnumProperty(name="样子", items=[i[:3] for i in LOOK_ITEMS], default="FILM")
    long_side: IntProperty(name="长边 (像素)", default=800, min=200, max=4000)

    def execute(self, context):
        scene = context.scene
        if scene.camera is None:
            i18n.report(self, {'WARNING'}, "场景里还没有相机：先在 ③ 相机里新建大画幅相机")
            return {'CANCELLED'}
        if bpy.app.is_job_running('RENDER'):
            i18n.report(self, {'WARNING'}, "上一张还在渲染：等它出来，或者在渲染窗口里按 Esc 停掉")
            return {'CANCELLED'}
        warn = exposure_warning(scene)
        if warn:
            i18n.report(self, {'WARNING'}, warn)
        from ..scene import farenv
        r = scene.render
        _RESTORE[scene.name] = {"pct": r.resolution_percentage, "look": scene.lfsim_preview}
        r.resolution_percentage = max(1, min(100, round(100 * self.long_side / max(r.resolution_x, r.resolution_y))))
        scene.lfsim_preview = self.look
        try:
            farenv.apply(scene)     # use the far environment if it is baked; never bake here
        except Exception as ex:
            print("LFSim far env:", ex)
        if bpy.app.background:
            try:
                bpy.ops.render.render(scene=scene.name)
            finally:
                _restore_after_render(scene)
            return {'FINISHED'}
        for h in (bpy.app.handlers.render_complete, bpy.app.handlers.render_cancel):
            if _restore_handler not in h:
                h.append(_restore_handler)
        bpy.ops.render.render('INVOKE_DEFAULT', scene=scene.name)
        return {'FINISHED'}


class LFSIM_OT_restore_view(bpy.types.Operator):
    """Back to a normal view: solid display, no wireframe or x-ray, nothing selected, looking at the person"""
    bl_idname = "lfsim.restore_view"
    bl_label = "恢复正常"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if context.mode != 'OBJECT':
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass
        set_view(context.scene, "SOLID")
        for win in context.window_manager.windows:
            for area in win.screen.areas:
                if area.type != 'VIEW_3D':
                    continue
                sp = area.spaces.active
                sh = sp.shading
                sh.show_xray = False
                sh.show_xray_wireframe = False
                sp.show_region_ui = True
                sp.overlay.show_overlays = True
                if getattr(sp, "local_view", None):
                    region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                    with context.temp_override(window=win, area=area, region=region):
                        bpy.ops.view3d.localview()
        for o in context.selected_objects:
            o.select_set(False)
        try:
            bpy.ops.lfsim.view(mode="PERSON")
        except Exception:
            try:
                bpy.ops.lfsim.view(mode="ALL")
            except Exception:
                pass
        msg = "已恢复：实体显示、没有选中、视角在人物上"
        if bpy.app.is_job_running('RENDER'):
            msg += "；预览还在渲染，要停就在渲染窗口里按 Esc"
        i18n.report(self, {'INFO'}, msg)
        return {'FINISHED'}


class LFSIM_OT_quick_check(bpy.types.Operator):
    bl_idname = "lfsim.quick_check"
    bl_label = "一键检查"
    bl_description = "Meter every meter point, check for gear in the frame and analyse the zones"

    def execute(self, context):
        from ..scene import meter, gear
        scene = context.scene
        pts = meter.meter_points(scene)
        if pts:
            meter.measure_all(scene, pts, 128)
        hits = gear.frame_check(context)
        scene["lfsim_frame_hits"] = sorted({"%s (%s)" % (o, gear.ROLE_NAMES.get(r, r)) for o, r in hits})
        if scene.camera is not None:
            meter.analyze_frame(scene)
        n = len(collect_warnings(scene))
        i18n.report(self, {'INFO'} if n == 0 else {'WARNING'},
                    "检查完毕：%s" % ("没有问题" if n == 0 else "%d 条提醒，见总览" % n))
        return {'FINISHED'}


def status_lines(scene):
    """Three lines: where and when, the camera and exposure, the face reading."""
    from ..scene import meter
    out = []
    sk = scene.lfsim_sky
    cond = dict((k, v) for k, v, _d in sun.CONDITIONS).get(sk.condition, "")
    out.append(("%s · %d/%d %s · %s" % (scene.name, sk.month, sk.day, sun.hm(sk.hour), cond), 'WORLD'))
    lines = summary_lines(scene)
    if lines:
        out.append((lines[0], 'CAMERA_DATA'))
    pts = meter.meter_points(scene)
    if not pts:
        out.append(("还没放测光点 (⑤)", 'LIGHT_SUN'))
    else:
        ob = pts[0]
        if "lfsim_amb_lux" not in ob:
            out.append(("还没测光 (⑤ → 测光)", 'LIGHT_SUN'))
        elif not meter.is_fresh(scene, ob.get("lfsim_key")):
            out.append(("测光读数过期了：⑤ 里再测一次", 'TIME'))
        else:
            dev = ob.get("lfsim_dev_stops", 0.0)
            verdict = "曝光正好" if abs(dev) < 0.17 else "%s %.1f 档" % ("过曝" if dev > 0 else "欠曝", abs(dev))
            out.append(("%s %.0f lux · %s" % (ob.name.replace("测光点 · ", ""), ob["lfsim_amb_lux"], verdict),
                        'CHECKMARK' if abs(dev) < 0.17 else 'ERROR'))
    return out


def next_step(scene):
    """What to do next, in plain words, from what the scene already has."""
    from ..scene import meter
    from ..scene.camera import is_lfsim
    if not scene.camera or scene.camera.type != 'CAMERA' or not is_lfsim(scene.camera.data):
        return "点上面的「新建」开始一个项目，或者先点「示例」看看", 'ADD'
    sk = scene.lfsim_sky
    if abs(sk.latitude) < 1e-6 and abs(sk.longitude) < 1e-6:
        return "① 里填地址点「找」，再点「导入真实场地」", 'WORLD'
    if not any(o.get("lfsim_role") == "PERSON" for o in scene.objects):
        return "① 里点「添加人物」，再在地面上点一下放下", 'USER'
    pts = meter.meter_points(scene)
    if not pts:
        return "⑤ 里点「放测光点」", 'LIGHT_SUN'
    ob = pts[0]
    if "lfsim_amb_lux" not in ob or not meter.is_fresh(scene, ob.get("lfsim_key")):
        return "构图满意了就到 ⑤ 点「测光」(③ 先「水平对准」「对焦选中」)", 'LIGHT_SUN'
    if abs(ob.get("lfsim_dev_stops", 0.0)) >= 0.17:
        return "⑤ 里按建议改快门或光圈，再点一次「测光」", 'LIGHT_SUN'
    if not len(scene.lfsim_shots):
        return "⑥ 里填名字，点「存为新镜头」", 'BOOKMARKS'
    return "⑥ 里点「这个地点的拍摄方案」导出，或再做一个镜头", 'EXPORT'


class LFSIM_PT_overview(bpy.types.Panel):
    bl_order = 0
    bl_label = "LFSim 总览"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        scene = context.scene
        lay = self.layout
        row = lay.row(align=True)
        row.operator("lfsim.restore_view", icon='LOOP_BACK')
        row.operator("lfsim.new_project", text="新建", icon='ADD')
        if hasattr(bpy.types, "LFSIM_OT_open_demo"):
            row.operator("lfsim.open_demo", text="示例", icon='FILE_BLEND')
        row.operator("lfsim.open_manual", text="说明书", icon='HELP')
        row.operator("lfsim.beginner_setup", text="新手设置", icon='PREFERENCES')
        draw_env_notes(lay, context)
        box = lay.box().column(align=True)
        for text, icon in status_lines(scene):
            box.label(text=text, icon=icon)
        text, icon = next_step(scene)
        nb = lay.box()
        nb.alert = False
        nb.label(text="下一步：" + text, icon=icon)
        lay.row().prop(scene, "lfsim_view", expand=True)
        row = lay.row(align=True)
        row.operator("lfsim.preview_render", icon='RENDER_STILL').look = scene.lfsim_look
        row.prop(scene, "lfsim_look", text="")
        lay.operator("lfsim.render_setup", text="出一张布光图 (看灯、灯架、机位)", icon='OUTLINER_OB_LIGHT')
        camera_panel.draw_view_buttons(lay)
        draw_toggle(lay, scene)
        lay.operator("lfsim.quick_check", text="一键检查 (穿帮、宽容度、器材)", icon='CHECKMARK')
        warns = collect_warnings(scene)
        if warns:
            wb = lay.box().column(align=True)
            for cat, w in warns[:7]:
                wb.label(text="%s：%s" % (cat, w), icon='ERROR')
            if len(warns) > 7:
                wb.label(text="还有 %d 条" % (len(warns) - 7))


def draw_header(self, context):
    scene = context.scene
    if not hasattr(scene, "lfsim_exp"):
        return
    from ..scene import camera as lfcam
    cam = scene.camera
    if cam is None or cam.type != 'CAMERA' or not lfcam.is_lfsim(cam.data):
        return
    lines = summary_lines(scene)
    n = len(collect_warnings(scene))
    row = self.layout.row(align=True)
    row.label(text="  " + "  ·  ".join(lines), icon='OUTLINER_OB_CAMERA')
    if n:
        row.label(text="%d" % n, icon='ERROR')


class VIEW3D_MT_lfsim_pie(bpy.types.Menu):
    bl_idname = "VIEW3D_MT_lfsim_pie"
    bl_label = "LFSim"

    def draw(self, context):
        pie = self.layout.menu_pie()
        # west, east, south, north, NW, NE, SW, SE
        pie.operator("lfsim.view", text="相机视角", icon='VIEW_CAMERA').mode = "CAMERA"
        pie.operator("lfsim.view", text="俯视", icon='AXIS_TOP').mode = "TOP"
        pie.operator("lfsim.quick_check", icon='CHECKMARK')
        pie.operator("lfsim.restore_view", icon='LOOP_BACK')
        pie.operator("lfsim.preview_render", text="出一张预览 (胶片)", icon='IMAGE_RGB').look = "FILM"
        pie.operator("lfsim.preview", text="看光", icon='SHADING_TEXTURE').mode = "QUICK"
        pie.operator("lfsim.preview", text="摆位置", icon='SHADING_SOLID').mode = "SOLID"
        pie.operator("lfsim.shot_add", text="保存镜头", icon='ADD')


_keymaps = []
_HEADER = None


def draw_toggle(layout, scene):
    row = layout.row(align=True)
    row.prop(scene, "lfsim_gravity", text="移动时贴地", icon='SNAP_FACE')
    row.operator("lfsim.drop_to_ground", text="落到地面", icon='TRIA_DOWN_BAR')


def draw_far_env(layout, scene):
    rs = scene.lfsim_real
    row = layout.row(align=True)
    row.prop(rs, "far_env", toggle=True)
    sub = row.row(align=True)
    sub.enabled = rs.far_env
    sub.prop(rs, "far_radius", text="近处半径")
    if rs.far_env:
        info = scene.get("lfsim_farenv_info")
        if bpy.data.images.get(IMAGE) is None:
            layout.label(text="还没烘焙：测光或出图前会自动烘焙", icon='INFO')
        elif not is_fresh(scene):
            layout.label(text="远景过期了：下次测光或出图会自动重烘", icon='TIME')
        elif info:
            layout.label(text="远景：近处 %d / 远处 %d 个物体 (R %.0f m)" % (info["near"], info["far"], info["radius"]),
                         icon='CHECKMARK')
        layout.operator("lfsim.far_env_bake", icon='WORLD')


def draw_render_settings(layout, context):
    rs = context.scene.lfsim_real
    col = layout.column(align=True)
    col.row(align=True).prop(rs, "quality", expand=True)
    row = col.row(align=True)
    row.operator("lfsim.real_materials", icon='MATERIAL')
    row = col.row(align=True)
    row.prop(rs, "haze", toggle=True)
    sub = row.row(align=True)
    sub.enabled = rs.haze
    sub.prop(rs, "visibility_km")
    if rs.haze:
        col.label(text="薄雾只改变成片的样子，不影响测光读数 (要参与光路用 ④ 的造雾机)", icon='INFO')
    col.prop(rs, "wet", toggle=True)
    draw_far_env(layout.box().column(align=True), context.scene)
    t = context.scene.get("lfsim_timing")
    if t:
        layout.label(text="耗时：" + "  ".join("%s %.1fs" % (k, v) for k, v in list(t.items())[-4:]), icon='TIME')
    n = sum(1 for m in bpy.data.materials if m.get("lfsim_real"))
    t = sum(1 for m in bpy.data.materials if m.get("lfsim_texture"))
    layout.label(text="真实材质 %d 种 (照片纹理 %d)" % (n, t) if n else "还是简单材质：点“真实材质”",
                 icon='CHECKMARK' if n else 'INFO')


class LFSIM_PT_real(bpy.types.Panel):
    bl_order = 3
    bl_parent_id = "LFSIM_PT_overview"
    bl_label = "出图设置"
    bl_options = {'DEFAULT_CLOSED'}
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        draw_render_settings(self.layout, context)


def draw_env_notes(layout, context):
    """Problems that block work: leftover default objects, a failed environment check."""
    col = layout.column(align=True)
    sc = context.scene
    left = [n for n, k in (("Cube", 'MESH'), ("Light", 'LIGHT'), ("Camera", 'CAMERA'))
            if sc.objects.get(n) is not None and sc.objects[n].type == k]
    if left:
        col.operator("lfsim.remove_defaults", text="删掉 Blender 默认的 %s" % " / ".join(
            {"Cube": "灰方块", "Light": "灯", "Camera": "相机"}[n] for n in left), icon='TRASH')
    raw = sc.get("lfsim_env")
    if raw:
        for ok, t in json.loads(raw):
            # the stored check can be old: drop what has been fixed since
            if t.startswith("联网") and getattr(bpy.app, "online_access", True):
                continue
            if t.startswith("文件还没保存") and bpy.data.filepath:
                continue
            if not ok:
                col.label(text=t, icon='ERROR')


classes = (
    LFSIM_OT_preview,
    LFSIM_OT_preview_render,
    LFSIM_OT_restore_view,
    LFSIM_OT_quick_check,
    LFSIM_PT_overview,
    VIEW3D_MT_lfsim_pie,
    LFSIM_PT_real,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.lfsim_preview = EnumProperty(name="预览", items=PREVIEW_ITEMS,
                                                 get=_get_preview, set=_set_preview)
    bpy.types.Scene.lfsim_view = EnumProperty(name="画面显示", items=VIEW_ITEMS, get=_get_view, set=_set_view)
    bpy.types.Scene.lfsim_look = EnumProperty(name="预览的样子", items=[i[:3] for i in LOOK_ITEMS], default="FILM")
    from .. import i18n
    global _HEADER
    _HEADER = i18n.wrap_header(draw_header)
    bpy.types.VIEW3D_HT_header.append(_HEADER)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc is not None:
        km = kc.keymaps.new(name="3D View", space_type='VIEW_3D')
        kmi = km.keymap_items.new("wm.call_menu_pie", 'Q', 'PRESS', alt=True, shift=True)
        kmi.properties.name = VIEW3D_MT_lfsim_pie.bl_idname
        _keymaps.append((km, kmi))


def unregister():
    for km, kmi in _keymaps:
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    _keymaps.clear()
    bpy.types.VIEW3D_HT_header.remove(_HEADER)
    del bpy.types.Scene.lfsim_preview
    del bpy.types.Scene.lfsim_view
    del bpy.types.Scene.lfsim_look
    for h in (bpy.app.handlers.render_complete, bpy.app.handlers.render_cancel):
        while _restore_handler in h:
            h.remove(_restore_handler)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
