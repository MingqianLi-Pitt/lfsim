# SPDX-License-Identifier: GPL-3.0-or-later
"""View camera: custom OSL camera with front and rear standards."""

import math
import re
import os

import bpy
from .colls import face_point as _face_point
from .. import paths
from . import refresh

from .. import i18n

from .colls import active as _colls_active, selected as _colls_selected

from bpy.props import StringProperty, BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty
from mathutils import Vector
from ..core.optics import (
    BODIES,
    BODY_LIMITS,
    FORMAT_BODY,
    COC_DEFAULT,
    CONVERTIBLE,
    FORMATS,
    LENSES,
    bellows_draw,
    film_size,
    limit_violations,
    _film_frame,
    _rts,
    _conjugate,
    dof_delta,
)

SHADER_FILE = os.path.join(paths.ROOT, "shaders", "view_camera.osl")
SHADER_TEXT_NAME = "lfsim_view_camera.osl"

# ---------------------------------------------------------------------------
# Presets. Image circles are approximate published or typical values;
# edit them in the panel if you know better figures for your copy.
# ---------------------------------------------------------------------------


# Shader parameter name -> property name on LFSimCameraSettings
PARAM_MAP = {
    "focal_length": "focal_length",
    "f_number": "f_number",
    "focus_distance": "focus_distance",
    "bellows_override": "bellows_override",
    "image_circle": "image_circle",
    "front_rise": "front_rise",
    "front_shift": "front_shift",
    "front_tilt": "front_tilt",
    "front_swing": "front_swing",
    "rear_rise": "rear_rise",
    "rear_shift": "rear_shift",
    "rear_tilt": "rear_tilt",
    "rear_swing": "rear_swing",
    "use_dof": "use_dof",
    "natural_vignetting": "natural_vignetting",
    "bellows_falloff": "bellows_falloff",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def ensure_shader_text():
    txt = bpy.data.texts.get(SHADER_TEXT_NAME)
    with open(SHADER_FILE, "r", encoding="utf-8") as fh:
        src = fh.read()
    if txt is None:
        txt = bpy.data.texts.new(SHADER_TEXT_NAME)
    if txt.as_string() != src:
        txt.clear()
        txt.write(src)
    return txt


def compile_camera_shader(cam, report):
    try:
        from cycles import osl as cycles_osl
    except Exception as ex:  # pragma: no cover
        report({'ERROR'}, "Cycles OSL module not available: %s" % ex)
        return False
    return bool(cycles_osl.update_custom_camera_shader(cam, report))


def push_params(cam):
    """Copy LFSim settings into the custom camera shader parameters."""
    s = cam.lfsim
    cc = getattr(cam, "cycles_custom", None)
    if cc is None:
        return
    w, h = film_size(s)
    values = {k: getattr(s, v) for k, v in PARAM_MAP.items()}
    try:
        gg = getattr(bpy.context.scene, "lfsim_gg", None)
        if (gg is not None and gg.enabled and gg.aperture == 'OPEN' and not SUSPEND
                and bpy.context.scene.camera is not None and bpy.context.scene.camera.data == cam
                and s.max_aperture > 0):
            values["f_number"] = s.max_aperture
    except Exception:
        pass
    values["film_width"] = w
    values["film_height"] = h
    for key, val in values.items():
        if key in cc.keys():
            cur = cc[key]
            try:
                cc[key] = type(cur)(val)
            except Exception:
                cc[key] = val
    # Approximate guide for the solid-mode camera frame (ignores tilts).
    e = bellows_draw(s)
    cam.sensor_fit = 'HORIZONTAL' if w >= h else 'VERTICAL'
    cam.sensor_width = max(w, h) if w >= h else w
    cam.sensor_height = h
    cam.lens = e
    # Cycles adds the Blender camera shift to the custom camera's raster
    # position, which would apply rise/shift twice. Movements live in the
    # shader only; the viewport overlay shows the true frame.
    sx = sy = 0.0
    if _quick_preview() and not RENDERING:
        # EEVEE quick preview has no custom camera: show rise/shift as Blender
        # lens shift (tilts and swings are not shown; the true-frame overlay is)
        big = max(w, h)
        sx = (s.front_shift - s.rear_shift) / big
        sy = (s.front_rise - s.rear_rise) / big
    if abs(cam.shift_x - sx) > 1e-9:
        cam.shift_x = sx
    if abs(cam.shift_y - sy) > 1e-9:
        cam.shift_y = sy
    cam.update_tag()


RENDERING = False


def _quick_preview():
    try:
        sc = bpy.context.scene
        return sc is not None and sc.get("lfsim_preview_base", 0) == 5
    except Exception:
        return False


@bpy.app.handlers.persistent
def _render_pre(scene, *_a):
    global RENDERING
    RENDERING = True
    cam = scene.camera
    if cam is not None and cam.type == 'CAMERA' and is_lfsim(cam.data):
        cam.data.shift_x = cam.data.shift_y = 0.0


@bpy.app.handlers.persistent
def _render_post(scene, *_a):
    global RENDERING
    RENDERING = False
    if bpy.app.background:
        _push_after_render(scene.name)
    else:   # on the render thread: change camera data on the main thread instead
        bpy.app.timers.register(lambda n=scene.name: _push_after_render(n), first_interval=0.0)


def _push_after_render(name):
    scene = bpy.data.scenes.get(name)
    cam = scene.camera if scene is not None else None
    if cam is not None and cam.type == 'CAMERA' and is_lfsim(cam.data):
        push_params(cam.data)
    return None


def set_render_resolution(scene, s):
    w, h = film_size(s)
    long_px = s.long_side_px
    if w >= h:
        scene.render.resolution_x = long_px
        scene.render.resolution_y = round(long_px * h / w)
    else:
        scene.render.resolution_y = long_px
        scene.render.resolution_x = round(long_px * w / h)
    scene.render.resolution_percentage = 100


def is_lfsim(cam):
    """Our view camera, also after a file import or scene copy renamed the shader text
    (lfsim_view_camera.osl.001)."""
    if cam is None or cam.type != 'CUSTOM' or cam.custom_shader is None:
        return False
    return re.sub(r"\.\d{3,}$", "", cam.custom_shader.name) == SHADER_TEXT_NAME


def _notify_exposure(context):
    scene = getattr(context, "scene", None) if context else None
    scene = scene or bpy.context.scene
    try:
        refresh.exposure(scene)
    except Exception as ex:  # pragma: no cover
        print("LFSim exposure update failed:", ex)


def _on_change(self, context):
    cam = self.id_data
    if is_lfsim(cam):
        push_params(cam)
    _notify_exposure(context)
    _tag_redraw()


# ---------------------------------------------------------------------------
# Projection: world point -> raster (0..1, origin bottom-left), matching the
# shader's chief ray through the lens centre. Cycles camera space is
# (x, y, -z) of Blender camera local space.
# ---------------------------------------------------------------------------


def project_point(scene, cam_obj, world_co):
    """Return (u, v, in_front) for a world-space point."""
    cam = cam_obj.data
    if not is_lfsim(cam):
        from bpy_extras.object_utils import world_to_camera_view
        p = world_to_camera_view(scene, cam_obj, Vector(world_co))
        return p.x, p.y, p.z > 0.0
    s = cam.lfsim
    w, h = film_size(s)
    e = bellows_draw(s)
    pl = cam_obj.matrix_world.inverted() @ Vector(world_co)
    pm = Vector((pl.x, pl.y, -pl.z)) * 1000.0
    s0 = Vector((s.rear_shift, s.rear_rise, -e))
    ex = _rts((1, 0, 0), -s.rear_tilt, s.rear_swing)
    ey = _rts((0, 1, 0), -s.rear_tilt, s.rear_swing)
    nf = ex.cross(ey)
    lens = Vector((s.front_shift, s.front_rise, 0.0))
    den = (lens - pm).dot(nf)
    if abs(den) < 1e-9:
        return -1.0, -1.0, False
    lam = (s0 - pm).dot(nf) / den
    x = pm + lam * (lens - pm)
    q = x - s0
    u = 0.5 - q.dot(ex) / w
    v = 0.5 - q.dot(ey) / h
    n = _rts((0, 0, 1), s.front_tilt, s.front_swing)
    in_front = (pm - lens).dot(n) > 0.0
    return u, v, in_front


def lens_axis(cam_obj):
    """World position of the lens centre and the lens axis direction."""
    s = cam_obj.data.lfsim
    lens = Vector((s.front_shift, s.front_rise, 0.0))
    n = _rts((0, 0, 1), s.front_tilt, s.front_swing)
    return _to_world(cam_obj, lens), _to_world(cam_obj, n, False)


def frame_rays(cam_obj):
    """Chief rays through the four film corners: [(origin, direction)]."""
    s = cam_obj.data.lfsim
    w, h = film_size(s)
    e = bellows_draw(s)
    lens = Vector((s.front_shift, s.front_rise, 0.0))
    out = []
    for rx, ry in ((0, 0), (1, 0), (1, 1), (0, 1)):
        fx = -(rx - 0.5) * w
        fy = -(ry - 0.5) * h
        film = _rts((fx, fy, 0.0), -s.rear_tilt, s.rear_swing)
        sp = Vector((s.rear_shift, s.rear_rise, -e)) + film
        out.append((_to_world(cam_obj, lens), _to_world(cam_obj, lens - sp, False)))
    return out


# ---------------------------------------------------------------------------
# Depth of field. A point is acceptably sharp when its image lies within
# +/- delta of the film, delta = N * c * e / f (blur circle = c). The two
# limiting image planes are parallel to the film; their conjugates through
# the (possibly tilted) lens are the near and far DOF planes, which meet the
# plane of focus at the hinge line: the DOF wedge.
# ---------------------------------------------------------------------------


def solve_focus_three_points(cam_obj, world_pts, iters=60):
    """Front tilt, front swing and bellows so that the plane of sharp focus
    passes through three world points (rear standard unchanged)."""
    s = cam_obj.data.lfsim
    f = s.focal_length
    inv = cam_obj.matrix_world.inverted()
    pts = []
    for p in world_pts:
        pl = inv @ Vector(p)
        pts.append(Vector((pl.x, pl.y, -pl.z)) * 1000.0)
    _w, _h, _e, ex, ey, nf, _s0 = _film_frame(s)
    lens = Vector((s.front_shift, s.front_rise, 0.0))

    def resid(x):
        t, sw, e = x
        n = _rts((0, 0, 1), t, sw)
        s0 = Vector((s.rear_shift, s.rear_rise, -e))
        r = []
        for p in pts:
            so = (p - lens).dot(n)
            if so <= f * 1.001:
                r.append(1e4)
                continue
            si = 1.0 / (1.0 / f - 1.0 / so)
            q = lens - (p - lens) * (si / so)
            r.append((q - s0).dot(nf))
        return r

    x = [s.front_tilt, s.front_swing, bellows_draw(s)]
    lam = 1e-3
    for _ in range(iters):
        r0 = resid(x)
        c0 = sum(v * v for v in r0)
        if c0 < 1e-8:
            break
        steps = (1e-3, 1e-3, 1e-2)
        J = []
        for k in range(3):
            xk = list(x)
            xk[k] += steps[k]
            rk = resid(xk)
            J.append([(rk[i] - r0[i]) / steps[k] for i in range(3)])
        # J[k][i] = d r_i / d x_k ; solve (JtJ + lam I) dx = -Jt r
        A = [[sum(J[a][i] * J[b][i] for i in range(3)) + (lam if a == b else 0.0) for b in range(3)] for a in range(3)]
        g = [sum(J[a][i] * r0[i] for i in range(3)) for a in range(3)]
        try:
            from mathutils import Matrix as _M
            dx = _M(A).inverted() @ Vector([-v for v in g])
        except ValueError:
            break
        xn = [x[0] + dx[0], x[1] + dx[1], max(f * 1.001, x[2] + dx[2])]
        cn = sum(v * v for v in resid(xn))
        if cn < c0:
            x, lam = xn, max(lam * 0.3, 1e-9)
        else:
            lam *= 10.0
    err = max(abs(v) for v in resid(x))
    return x[0], x[1], x[2], err


# ---------------------------------------------------------------------------
# Viewport overlay: the real frame (with movements) as a frustum
# ---------------------------------------------------------------------------

_draw_handle = None


def _overlay_lines(scene):
    cam_obj = scene.camera
    if cam_obj is None or cam_obj.type != 'CAMERA' or not is_lfsim(cam_obj.data):
        return [], []
    s = cam_obj.data.lfsim
    rays = frame_rays(cam_obj)
    _l, axis = lens_axis(cam_obj)
    depth = max(s.focus_distance, 1.0)
    pts_near, pts_far = [], []
    for o, d in rays:
        c = max(d.dot(axis), 1e-3)
        pts_near.append(o + d * (depth / c))
        pts_far.append(o + d * (depth * 3.0 / c))
    frame = []
    for i in range(4):
        frame += [pts_near[i], pts_near[(i + 1) % 4]]
    edges = []
    for (o, _d), pf in zip(rays, pts_far):
        edges += [o, pf]
    return frame, edges


def north_arrow_lines(scene, length=5.0):
    sk = getattr(scene, "lfsim_sky", None)
    off = math.radians(sk.north_offset) if sk else 0.0
    d = Vector((-math.sin(off), math.cos(off), 0.0))
    side = Vector((d.y, -d.x, 0.0))
    o = Vector((0.0, 0.0, 0.02))
    tip = o + d * length
    return [o, tip, tip, tip - d * 0.8 + side * 0.4, tip, tip - d * 0.8 - side * 0.4,
            # letter N beyond the tip
            tip + d * 0.6 - side * 0.3, tip + d * 1.4 - side * 0.3,
            tip + d * 1.4 - side * 0.3, tip + d * 0.6 + side * 0.3,
            tip + d * 0.6 + side * 0.3, tip + d * 1.4 + side * 0.3]


def _draw_overlay():
    scene = bpy.context.scene
    try:
        import gpu
        from gpu_extras.batch import batch_for_shader
        sh = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        vp = gpu.state.viewport_get()
        sh.uniform_float("viewportSize", (vp[2], vp[3]))
        gpu.state.blend_set('ALPHA')

        def lines(pts, col, wdt):
            if not pts:
                return
            batch = batch_for_shader(sh, 'LINES', {"pos": [tuple(p) for p in pts]})
            sh.uniform_float("lineWidth", wdt)
            sh.uniform_float("color", col)
            batch.draw(sh)

        if getattr(scene, "lfsim_north_arrow", False):
            lines(north_arrow_lines(scene), (0.95, 0.25, 0.25, 1.0), 2.0)
        cam = scene.camera
        lf = cam is not None and cam.type == 'CAMERA' and is_lfsim(cam.data)
        if lf and getattr(scene, "lfsim_overlay", False):
            frame, edges = _overlay_lines(scene)
            lines(edges, (1.0, 0.75, 0.2, 0.55), 1.0)
            lines(frame, (1.0, 0.85, 0.1, 1.0), 2.5)
        if lf and getattr(scene, "lfsim_dof_overlay", False):
            planes = dof_planes(cam)
            fq = planes["focus"]
            tri = gpu.shader.from_builtin('UNIFORM_COLOR')
            b = batch_for_shader(tri, 'TRIS', {"pos": [tuple(fq[i]) for i in (0, 1, 2, 0, 2, 3)]})
            tri.uniform_float("color", (1.0, 0.9, 0.2, 0.10))
            b.draw(tri)
            for name, col in (("focus", (1.0, 0.85, 0.1, 0.9)), ("near", (0.2, 0.8, 1.0, 0.9)),
                              ("far", (1.0, 0.35, 0.8, 0.9))):
                q = planes[name]
                lines([q[0], q[1], q[1], q[2], q[2], q[3], q[3], q[0]], col, 1.6)
        gpu.state.blend_set('NONE')
    except Exception as ex:  # pragma: no cover
        print("LFSim overlay:", ex)


def _tag_redraw():
    try:
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()
    except Exception:
        pass


def _on_format_change(self, context):
    _on_change(self, context)
    if context and context.scene and self.id_data.type == 'CUSTOM':
        set_render_resolution(context.scene, self)


def _on_film_format(self, context):
    # each format brings its generic bellows and movement limits (all editable)
    body = FORMAT_BODY.get(self.film_format)
    if body and self.body != body:
        self.body = body          # runs _on_body
        return
    _on_coc_format(self)
    _on_format_change(self, context)


def _on_body(self, context):
    label, fmt, max_b, _note = BODIES[self.body]
    if fmt and self.film_format != fmt:
        self.film_format = fmt
    if max_b:
        self.max_bellows = max_b
    _apply_limits(self)
    _on_coc_format(self)
    _on_format_change(self, context)


def _on_lens(self, context):
    label, f, n, ic = LENSES[self.lens]
    if f:
        if self.lens_rear_only and self.lens in CONVERTIBLE:
            f, n, ic, _note = CONVERTIBLE[self.lens]
        self.focal_length = f
        self.f_number = max(self.f_number, n) if self.f_number else n
        self.max_aperture = n
        self.image_circle = ic
    _on_change(self, context)


def _apply_limits(self):
    lim = BODY_LIMITS.get(self.body, BODY_LIMITS["CUSTOM"])
    (self.lim_front_rise, self.lim_front_fall, self.lim_front_shift, self.lim_front_tilt,
     self.lim_front_swing, self.lim_rear_rise, self.lim_rear_shift, self.lim_rear_tilt,
     self.lim_rear_swing) = lim


def _on_coc_format(self):
    self.coc = COC_DEFAULT.get(self.film_format, 0.1)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

class LFSimCameraSettings(bpy.types.PropertyGroup):
    body: EnumProperty(
        name="机身", items=[(k, v[0], v[3]) for k, v in BODIES.items()],
        default="GENERIC_45", update=_on_body)
    lens: EnumProperty(
        name="镜头", items=[(k, v[0], "") for k, v in LENSES.items()],
        default="GEN_150", update=_on_lens)
    film_format: EnumProperty(
        name="画幅", items=[(k, v[0], "") for k, v in FORMATS.items()],
        default="4X5", update=_on_film_format)
    orientation: EnumProperty(
        name="方向",
        items=[('LANDSCAPE', "横幅", ""), ('PORTRAIT', "竖幅", "")],
        default='PORTRAIT', update=_on_format_change)
    long_side_px: IntProperty(
        name="渲染长边 (px)", default=1600, min=64, max=16384,
        update=_on_format_change)

    focal_length: FloatProperty(name="焦距 (mm)", default=300.0, min=1.0,
                                unit='NONE', update=_on_change, description="mm")
    f_number: FloatProperty(name="光圈 f/", default=5.6, min=0.5, max=256.0,
                            update=_on_change)
    max_aperture: FloatProperty(name="最大光圈", default=5.6, min=0.5)
    focus_distance: FloatProperty(name="对焦距离 (m)", default=5.0,
                                  min=0.05, update=_on_change,
                                  description="Lens-to-subject distance along the lens axis")
    bellows_override: FloatProperty(name="直接设皮腔 (mm)", default=0.0,
                                    min=0.0, update=_on_change,
                                    description="If > 0, set the bellows draw directly instead of the focus distance")
    image_circle: FloatProperty(name="像场 (mm)", default=380.0, min=1.0,
                                update=_on_change)
    max_bellows: FloatProperty(name="最长皮腔 (mm)", default=500.0, min=0.0, update=_on_change)

    front_rise: FloatProperty(name="升降", default=0.0, update=_on_change, description="mm")
    front_shift: FloatProperty(name="横移", default=0.0, update=_on_change, description="mm")
    front_tilt: FloatProperty(name="俯仰", default=0.0, min=-45.0, max=45.0,
                              update=_on_change,
                              description="Degrees. + = top of lens forward")
    front_swing: FloatProperty(name="摇摆", default=0.0, min=-45.0, max=45.0,
                               update=_on_change,
                               description="Degrees. + = lens turns right")
    rear_rise: FloatProperty(name="升降", default=0.0, update=_on_change, description="mm")
    rear_shift: FloatProperty(name="横移", default=0.0, update=_on_change, description="mm")
    rear_tilt: FloatProperty(name="俯仰", default=0.0, min=-45.0, max=45.0,
                             update=_on_change,
                             description="Degrees. + = top of back leans backward")
    rear_swing: FloatProperty(name="摇摆", default=0.0, min=-45.0, max=45.0,
                              update=_on_change,
                              description="Degrees. + = right side of back moves backward")

    use_dof: BoolProperty(name="渲染景深", default=True, update=_on_change)
    natural_vignetting: BoolProperty(name="自然暗角 (cos⁴)", default=True,
                                     update=_on_change)
    lens_name: StringProperty(name="镜头名", default="",
                              description="Name shown in plans when the lens is Custom (from My lenses)")
    lens_rear_only: BoolProperty(name="只用后组 (可变焦距镜头)", default=False, update=_on_lens,
                                 description="Convertible lens: remove the front cell for the longer focal length")
    coc: FloatProperty(name="弥散圆 (mm)", default=0.10, min=0.005, max=1.0, precision=3, update=_on_change,
                       description="Circle of confusion on the film. 4x5: 0.1 mm for ~5x enlargement")
    lim_front_rise: FloatProperty(name="前组升", default=60.0, min=0.0)
    lim_front_fall: FloatProperty(name="前组降", default=40.0, min=0.0)
    lim_front_shift: FloatProperty(name="前组移 ±", default=50.0, min=0.0)
    lim_front_tilt: FloatProperty(name="前组俯仰 ±", default=30.0, min=0.0)
    lim_front_swing: FloatProperty(name="前组摇摆 ±", default=30.0, min=0.0)
    lim_rear_rise: FloatProperty(name="后组升降 ±", default=40.0, min=0.0)
    lim_rear_shift: FloatProperty(name="后组移 ±", default=40.0, min=0.0)
    lim_rear_tilt: FloatProperty(name="后组俯仰 ±", default=30.0, min=0.0)
    lim_rear_swing: FloatProperty(name="后组摇摆 ±", default=30.0, min=0.0)
    show_limits: BoolProperty(name="显示移轴极限", default=False)
    bellows_falloff: BoolProperty(name="着色器里算皮腔损失", default=False,
                                  update=_on_change,
                                  description="Leave off: the LFSim exposure panel already applies the bellows factor")


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class LFSIM_OT_make_view_camera(bpy.types.Operator):
    bl_idname = "lfsim.make_view_camera"
    bl_label = "设为大画幅相机"
    bl_description = "Turn the active camera into an LFSim view camera (Cycles custom camera)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return getattr(context, 'camera', None) is not None or (
            context.scene.camera is not None and context.scene.camera.type == 'CAMERA')

    def execute(self, context):
        cam = getattr(context, 'camera', None) or context.scene.camera.data
        txt = ensure_shader_text()
        cam.type = 'CUSTOM'
        cam.custom_mode = 'INTERNAL'
        cam.custom_shader = txt
        if not compile_camera_shader(cam, self.report):
            i18n.report(self, {'ERROR'}, "Could not compile the LFSim camera shader")
            return {'CANCELLED'}
        scene = context.scene
        scene.render.engine = 'CYCLES'
        if scene.cycles.device == 'GPU':
            i18n.report(self, {'INFO'}, "Custom cameras need OptiX or CPU rendering")
        push_params(cam)
        set_render_resolution(scene, cam.lfsim)
        _notify_exposure(context)
        return {'FINISHED'}


class LFSIM_OT_recompile(bpy.types.Operator):
    bl_idname = "lfsim.recompile"
    bl_label = "重新编译着色器"
    bl_description = "Reload and recompile the LFSim camera shader"

    def execute(self, context):
        cam = getattr(context, 'camera', None) or context.scene.camera.data
        ensure_shader_text()
        if compile_camera_shader(cam, self.report):
            push_params(cam)
            return {'FINISHED'}
        return {'CANCELLED'}


class LFSIM_OT_focus_plane_on_ground(bpy.types.Operator):
    bl_idname = "lfsim.tilt_onto_ground"
    bl_label = "俯仰对焦到地面"
    bl_description = ("Set front tilt and bellows so the plane of sharp focus lies on the "
                      "ground under the camera (Scheimpflug). The camera must be level")

    def execute(self, context):
        cam = getattr(context, 'camera', None) or context.scene.camera.data
        obj = next((o for o in context.scene.objects if o.data == cam), None)
        if obj is None:
            return {'CANCELLED'}
        from . import gravity
        # height of the lens above the ground under the camera, not above the scene origin
        height_mm = gravity.height_above_ground(context.scene, obj) * 1000.0
        s = cam.lfsim
        if height_mm <= s.focal_length:
            i18n.report(self, {'ERROR'}, "相机离地面太近，这支镜头没法让焦平面贴地")
            return {'CANCELLED'}
        t = math.asin(s.focal_length / height_mm)
        s.front_tilt = math.degrees(t)
        s.bellows_override = height_mm * math.tan(t)
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Panel
# ---------------------------------------------------------------------------

def target_point(ob):
    if ob.get("lfsim_role") == "PERSON":
        return _face_point(ob)
    if ob.type == 'MESH' and len(ob.data.vertices):
        mw = ob.matrix_world
        c = sum((mw @ Vector(b) for b in ob.bound_box), Vector()) / 8.0
        return c
    return ob.matrix_world.translation.copy()


class LFSIM_OT_focus_selected(bpy.types.Operator):
    bl_idname = "lfsim.focus_selected"
    bl_label = "对焦到选中物体"
    bl_description = ("Set the focus distance to the active object (a person's face, or the "
                      "centre of a mesh), measured along the lens axis")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        cam_obj = scene.camera
        ob = _colls_active(context)
        if cam_obj is None or not is_lfsim(cam_obj.data):
            i18n.report(self, {'ERROR'}, "场景相机不是 LFSim 大画幅相机")
            return {'CANCELLED'}
        if ob is None or ob == cam_obj:
            i18n.report(self, {'ERROR'}, "先选中要对焦的物体")
            return {'CANCELLED'}
        lens, axis = lens_axis(cam_obj)
        d = (target_point(ob) - lens).dot(axis)
        s = cam_obj.data.lfsim
        if d * 1000.0 <= s.focal_length * 1.01:
            i18n.report(self, {'ERROR'}, "物体太近，无法对焦")
            return {'CANCELLED'}
        s.bellows_override = 0.0
        s.focus_distance = d
        i18n.report(self, {'INFO'}, "对焦 %.2f m，皮腔 %.0f mm" % (d, bellows_draw(s)))
        return {'FINISHED'}


class LFSIM_OT_aim_level(bpy.types.Operator):
    bl_idname = "lfsim.aim_level"
    bl_label = "水平对准选中物体"
    bl_description = ("Turn the camera to face the active object while keeping it perfectly "
                      "level (no pitch or roll), as with a view camera; use rise/fall to frame")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        cam_obj = scene.camera
        ob = _colls_active(context)
        if cam_obj is None or ob is None or ob == cam_obj:
            i18n.report(self, {'ERROR'}, "先选中要对准的物体")
            return {'CANCELLED'}
        d = target_point(ob) - cam_obj.matrix_world.translation
        cam_obj.rotation_mode = 'XYZ'
        cam_obj.rotation_euler = (math.radians(90.0), 0.0, math.atan2(-d.x, d.y))
        return {'FINISHED'}


class LFSIM_OT_focus_three(bpy.types.Operator):
    bl_idname = "lfsim.focus_three_points"
    bl_label = "三点对焦"
    bl_description = ("Select three objects (people's faces count as their face point): set front "
                      "tilt, swing and bellows so the plane of sharp focus passes through all three")
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        cam_obj = scene.camera
        if cam_obj is None or not is_lfsim(cam_obj.data):
            i18n.report(self, {'ERROR'}, "场景相机不是 LFSim 大画幅相机")
            return {'CANCELLED'}
        sel = [o for o in _colls_selected(context) if o != cam_obj]
        if len(sel) != 3:
            i18n.report(self, {'ERROR'}, "需要正好选中 3 个物体 (现在 %d 个)" % len(sel))
            return {'CANCELLED'}
        pts = [target_point(o) for o in sel]
        t, sw, e, err = solve_focus_three_points(cam_obj, pts)
        if err > 0.05 or e <= cam_obj.data.lfsim.focal_length:
            i18n.report(self, {'ERROR'}, "这三个点无法同时对焦 (误差 %.2f mm)" % err)
            return {'CANCELLED'}
        s = cam_obj.data.lfsim
        s.front_tilt = t
        s.front_swing = sw
        s.bellows_override = e
        msg = "前组俯仰 %+.2f°，摇摆 %+.2f°，皮腔 %.1f mm" % (t, sw, e)
        bad = limit_violations(s)
        if bad:
            msg += "；超出移轴极限：" + "，".join(bad)
            i18n.report(self, {'WARNING'}, msg)
        else:
            i18n.report(self, {'INFO'}, msg)
        return {'FINISHED'}


def _on_overlay(self, context):
    _tag_redraw()


class LFSIM_OT_view(bpy.types.Operator):
    bl_idname = "lfsim.view"
    bl_label = "视图"
    bl_description = "Switch the 3D view: through the camera, top view (floor plan), rendered or solid"

    mode: EnumProperty(items=(("CAMERA", "相机视角", "从相机里看取景"), ("TOP", "俯视", "从上往下看"),
                              ("RENDERED", "渲染预览", ""), ("SOLID", "实体", ""),
                              ("PERSON", "看人物", "视角转到人物身上 (选中的人，没选就第一个人)"),
                              ("CURSOR", "看游标", "视角中心移到 3D 游标"),
                              ("ALL", "看全部", "缩放到看得见整个场景")))

    def execute(self, context):
        area = context.area
        if area is None or area.type != 'VIEW_3D':
            area = next((a for a in context.screen.areas if a.type == 'VIEW_3D'), None) if context.screen else None
        if area is None:
            return {'CANCELLED'}
        space = area.spaces.active
        region = next((r for r in area.regions if r.type == 'WINDOW'), None)
        if self.mode in {"RENDERED", "SOLID"}:
            space.shading.type = 'SOLID'   # never Cycles in the viewport
            return {'FINISHED'}
        rv = space.region_3d
        if self.mode == "PERSON":
            person = None
            for o in _colls_selected(context):
                while o is not None and o.get("lfsim_role") != "PERSON":
                    o = o.parent
                if o is not None:
                    person = o
                    break
            if person is None:
                person = next((o for o in context.scene.objects
                               if o.get("lfsim_role") == "PERSON" and o.visible_get()), None)
            if person is None:
                i18n.report(self, {'WARNING'}, "场景里还没有人物")
                return {'CANCELLED'}
            if rv.view_perspective == 'CAMERA':
                rv.view_perspective = 'PERSP'
            h = person.get("lfsim_height", 1.7)
            rv.view_location = person.matrix_world @ Vector((0.0, 0.0, 0.55 * h))
            rv.view_distance = max(3.0, 2.2 * h)
            i18n.report(self, {'INFO'}, "看着：%s" % person.name)
            return {'FINISHED'}
        with context.temp_override(area=area, region=region, space_data=space):
            if self.mode == "CURSOR":
                if rv.view_perspective == 'CAMERA':
                    rv.view_perspective = 'PERSP'
                bpy.ops.view3d.view_center_cursor()
                return {'FINISHED'}
            if self.mode == "ALL":
                if rv.view_perspective == 'CAMERA':
                    rv.view_perspective = 'PERSP'
                bpy.ops.view3d.view_all(center=False)
                return {'FINISHED'}
            if self.mode == "CAMERA":
                if space.region_3d.view_perspective != 'CAMERA':
                    bpy.ops.view3d.view_camera()
            else:
                bpy.ops.view3d.view_axis(type='TOP')
                bpy.ops.view3d.view_selected() if _colls_selected(context) else None
        return {'FINISHED'}


class LFSIM_OT_reset_movements(bpy.types.Operator):
    bl_idname = "lfsim.reset_movements"
    bl_label = "移轴归零"
    bl_description = "Set all front and rear movements back to zero"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        cam = context.scene.camera
        if cam is None or not is_lfsim(cam.data):
            return {'CANCELLED'}
        s = cam.data.lfsim
        for k in ("front_rise", "front_shift", "front_tilt", "front_swing",
                  "rear_rise", "rear_shift", "rear_tilt", "rear_swing"):
            setattr(s, k, 0.0)
        return {'FINISHED'}


classes = (
    LFSimCameraSettings,
    LFSIM_OT_make_view_camera,
    LFSIM_OT_recompile,
    LFSIM_OT_focus_plane_on_ground,
    LFSIM_OT_focus_selected,
    LFSIM_OT_aim_level,
    LFSIM_OT_focus_three,
    LFSIM_OT_view,
    LFSIM_OT_reset_movements,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Camera.lfsim = PointerProperty(type=LFSimCameraSettings)
    bpy.types.Scene.lfsim_overlay = BoolProperty(
        name="真实画框", default=True, update=_on_overlay,
        description="Draw the real (shifted/tilted) frame of the LFSim camera in the 3D view")
    bpy.types.Scene.lfsim_dof_overlay = BoolProperty(
        name="景深范围", default=False, update=_on_overlay,
        description="Draw the plane of focus and the near/far limits of depth of field")
    bpy.types.Scene.lfsim_north_arrow = BoolProperty(
        name="指北箭头", default=True, update=_on_overlay,
        description="Draw a north arrow at the scene origin (uses the sky's north offset)")
    global _draw_handle
    if _draw_handle is None and not bpy.app.background:
        _draw_handle = bpy.types.SpaceView3D.draw_handler_add(_draw_overlay, (), 'WINDOW', 'POST_VIEW')
    for h, f in ((bpy.app.handlers.render_pre, _render_pre), (bpy.app.handlers.render_post, _render_post),
                 (bpy.app.handlers.render_cancel, _render_post)):
        if f not in h:
            h.append(f)


def unregister():
    global _draw_handle
    if _draw_handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_draw_handle, 'WINDOW')
        _draw_handle = None
    for h, f in ((bpy.app.handlers.render_pre, _render_pre), (bpy.app.handlers.render_post, _render_post),
                 (bpy.app.handlers.render_cancel, _render_post)):
        if f in h:
            h.remove(f)
    del bpy.types.Scene.lfsim_overlay
    del bpy.types.Scene.lfsim_dof_overlay
    del bpy.types.Scene.lfsim_north_arrow
    del bpy.types.Camera.lfsim
    for c in reversed(classes):
        bpy.utils.unregister_class(c)


def dof_planes(cam_obj):
    """World quads of the focus plane and the near/far DOF limits."""
    s = cam_obj.data.lfsim
    w, h, e, ex, ey, nf, s0 = _film_frame(s)
    delta = dof_delta(s)
    out = {}
    for name, off in (("focus", 0.0), ("near", -delta), ("far", delta)):
        quad = []
        for rx, ry in ((0, 0), (1, 0), (1, 1), (0, 1)):
            q = s0 + ex * (-(rx - 0.5) * w) + ey * (-(ry - 0.5) * h) + nf * off
            p, _inf = _conjugate(s, q)
            quad.append(_to_world(cam_obj, p))
        out[name] = quad
    return out


def _to_world(cam_obj, v_cycles_mm, is_point=True):
    """Cycles camera-space (mm) -> world. Cycles space is (x, y, -z) of
    Blender camera local space."""
    v = Vector((v_cycles_mm[0], v_cycles_mm[1], -v_cycles_mm[2])) * 0.001
    if is_point:
        return cam_obj.matrix_world @ v
    return (cam_obj.matrix_world.to_3x3() @ v).normalized()


SUSPEND = 0   # >0 while meter renders run: the shader keeps the taking aperture


def bearing_from_camera(scene, subj, p):
    cam = scene.camera
    c = (cam.matrix_world.translation - subj) if cam else Vector((0, -1, 0))
    c.z = 0
    l = p - subj
    lh = Vector((l.x, l.y, 0))
    if c.length < 1e-6 or lh.length < 1e-6:
        az = 0.0
    else:
        az = math.degrees(c.angle(lh))
        if c.x * lh.y - c.y * lh.x < 0:
            az = -az
    el = math.degrees(math.atan2(l.z, max(lh.length, 1e-6)))
    side = "正面" if abs(az) < 8 else ("相机右 %.0f°" % az if az > 0 else "相机左 %.0f°" % -az)
    return side, el, l.length
