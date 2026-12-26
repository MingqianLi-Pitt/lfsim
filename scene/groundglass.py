# SPDX-License-Identifier: GPL-3.0-or-later
"""Ground glass view: what you see under the dark cloth.

- upside down and left-right reversed (a 180° turn),
- the lens wide open for focusing (shallow depth of field, brightest) or
  stopped down to the taking aperture (true depth of field, much darker),
- real brightness: image-plane illuminance falls with N_eff²; at blue hour
  the glass is nearly black,
- hot spot and corner fall-off, with or without a Fresnel lens,
- the etched grid and the clipped corners of the glass,
- a loupe: magnify around the selected subject to check focus.
"""

import math

import bpy
from . import refresh

from .. import i18n

from .colls import active as _colls_active
from bpy.props import BoolProperty, EnumProperty, FloatProperty

from ..core import units, optics

GROUP = "LFSim Ground Glass"
VERSION = 3

# Ground glass luminance that looks like mid grey once the eye has adapted
# under the dark cloth (cd/m²). Brightness of the glass relative to an ideal
# diffuser when seen along the lens axis (forward scattering).
ADAPT_CD = 2.0
ADAPT_MIN, ADAPT_MAX = 0.05, 20.0
GAIN = 1.6
VIEW_DISTANCE_MM = 300.0


def _m(nt, op, a=None, b=None, name=None):
    n = nt.nodes.new('ShaderNodeMath')
    n.operation = op
    if a is not None:
        n.inputs[0].default_value = a
    if b is not None:
        n.inputs[1].default_value = b
    if name:
        n.name = name
    return n


def _loupe(nt, rl):
    """Loupe zoom and brightness: the output pixel at normalized p shows the input at target + (p - 0.5) / zoom."""
    N, L = nt.nodes.new, nt.links.new
    icl = N('CompositorNodeImageCoordinates')
    L(rl.outputs['Image'], icl.inputs[0])
    sub = N('ShaderNodeVectorMath')
    sub.operation = 'SUBTRACT'
    sub.inputs[1].default_value = (0.5, 0.5, 0.0)
    L(icl.outputs['Normalized'], sub.inputs[0])
    zs = N('ShaderNodeVectorMath')
    zs.operation = 'SCALE'
    zs.name = "LOUPE_Z"
    L(sub.outputs[0], zs.inputs[0])
    ad = N('ShaderNodeVectorMath')
    ad.operation = 'ADD'
    ad.name = "LOUPE_T"
    L(zs.outputs[0], ad.inputs[0])
    tr = N('CompositorNodeMapUV')
    tr.name = "LOUPE"
    L(rl.outputs['Image'], tr.inputs['Image'])
    L(ad.outputs[0], tr.inputs['UV'])
    # brightness
    br = N('ShaderNodeVectorMath')
    br.operation = 'SCALE'
    br.name = "BRIGHT"
    L(tr.outputs[0], br.inputs[0])
    return br


def _falloff(nt, rl, br):
    """Light fall-off across the glass (lens angle + viewing angle, softened by a Fresnel).
    Returns the dimmed image and the film-mm coordinates the grid is drawn in."""
    N, L = nt.nodes.new, nt.links.new
    ic = N('CompositorNodeImageCoordinates')
    L(rl.outputs['Image'], ic.inputs[0])
    sc = N('ShaderNodeVectorMath')
    sc.operation = 'SCALE'
    sc.name = "MM_SCALE"          # uniform coords -> film mm (half long side)
    L(ic.outputs['Uniform'], sc.inputs[0])
    ln = N('ShaderNodeVectorMath')
    ln.operation = 'LENGTH'
    L(sc.outputs[0], ln.inputs[0])
    t_lens = _m(nt, 'DIVIDE', name="R_OVER_E")       # r / e
    L(ln.outputs['Value'], t_lens.inputs[0])
    a_lens = _m(nt, 'ARCTANGENT')
    L(t_lens.outputs[0], a_lens.inputs[0])
    t_eye = _m(nt, 'DIVIDE', b=VIEW_DISTANCE_MM)
    L(ln.outputs['Value'], t_eye.inputs[0])
    a_eye = _m(nt, 'ARCTANGENT')
    L(t_eye.outputs[0], a_eye.inputs[0])
    add = _m(nt, 'ADD')
    L(a_lens.outputs[0], add.inputs[0])
    L(a_eye.outputs[0], add.inputs[1])
    k = _m(nt, 'MULTIPLY', name="FRESNEL_K")        # 1 = plain glass, ~0.35 with a Fresnel
    L(add.outputs[0], k.inputs[0])
    dv = _m(nt, 'DIVIDE', name="SIGMA", b=0.6)
    L(k.outputs[0], dv.inputs[0])
    sq = _m(nt, 'POWER', b=2.0)
    L(dv.outputs[0], sq.inputs[0])
    ng = _m(nt, 'MULTIPLY', b=-1.0)
    L(sq.outputs[0], ng.inputs[0])
    ex = _m(nt, 'EXPONENT')
    L(ng.outputs[0], ex.inputs[0])
    fall = N('ShaderNodeVectorMath')
    fall.operation = 'SCALE'
    L(br.outputs[0], fall.inputs[0])
    L(ex.outputs[0], fall.inputs['Scale'])
    return fall, sc


def _grid_mask(nt, sc):
    """Grid lines and cut corners as a multiplier (1 = clear glass)."""
    N, L = nt.nodes.new, nt.links.new
    sep = N('ShaderNodeSeparateXYZ')
    L(sc.outputs[0], sep.inputs[0])

    def line_mask(comp, spacing_name, width_name):
        q = _m(nt, 'DIVIDE', name=spacing_name)
        L(sep.outputs[comp], q.inputs[0])
        rd = _m(nt, 'ROUND')
        L(q.outputs[0], rd.inputs[0])
        sb = _m(nt, 'SUBTRACT')
        L(q.outputs[0], sb.inputs[0])
        L(rd.outputs[0], sb.inputs[1])
        ab = _m(nt, 'ABSOLUTE')
        L(sb.outputs[0], ab.inputs[0])
        lt = _m(nt, 'LESS_THAN', name=width_name)
        L(ab.outputs[0], lt.inputs[0])
        return lt
    gx = line_mask(0, "GRID_SX", "GRID_WX")
    gy = line_mask(1, "GRID_SY", "GRID_WY")
    g = _m(nt, 'MAXIMUM')
    L(gx.outputs[0], g.inputs[0])
    L(gy.outputs[0], g.inputs[1])
    # clipped corners: |x| + |y| > limit
    axv = _m(nt, 'ABSOLUTE')
    L(sep.outputs[0], axv.inputs[0])
    ayv = _m(nt, 'ABSOLUTE')
    L(sep.outputs[1], ayv.inputs[0])
    sxy = _m(nt, 'ADD')
    L(axv.outputs[0], sxy.inputs[0])
    L(ayv.outputs[0], sxy.inputs[1])
    corner = _m(nt, 'GREATER_THAN', name="CORNER")
    L(sxy.outputs[0], corner.inputs[0])
    on = _m(nt, 'MULTIPLY', name="GRID_ON")
    L(g.outputs[0], on.inputs[0])
    dark = _m(nt, 'MULTIPLY', b=0.55)
    L(on.outputs[0], dark.inputs[0])
    keep = _m(nt, 'SUBTRACT', a=1.0)
    L(dark.outputs[0], keep.inputs[1])
    cm = _m(nt, 'MULTIPLY', name="CORNER_ON")
    L(corner.outputs[0], cm.inputs[0])
    cmk = _m(nt, 'SUBTRACT', a=1.0)
    L(cm.outputs[0], cmk.inputs[1])
    tot = _m(nt, 'MULTIPLY')
    L(keep.outputs[0], tot.inputs[0])
    L(cmk.outputs[0], tot.inputs[1])
    return tot


def _build(nt):
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    if not nt.interface.items_tree:
        nt.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    N, L = nt.nodes.new, nt.links.new
    rl = N('CompositorNodeRLayers')
    br = _loupe(nt, rl)
    fall, sc = _falloff(nt, rl, br)
    tot = _grid_mask(nt, sc)
    gl = N('ShaderNodeVectorMath')
    gl.operation = 'SCALE'
    L(fall.outputs[0], gl.inputs[0])
    L(tot.outputs[0], gl.inputs['Scale'])
    # slight softness of the ground glass grain
    bl = N('CompositorNodeBlur')
    bl.name = "GRAIN"
    L(gl.outputs[0], bl.inputs['Image'])
    flip = N('CompositorNodeFlip')
    flip.name = "FLIP"
    L(bl.outputs[0], flip.inputs['Image'])
    go = N('NodeGroupOutput')
    L(flip.outputs[0], go.inputs[0])
    nt["lfsim_version"] = VERSION


def group():
    nt = bpy.data.node_groups.get(GROUP)
    if nt is None or nt.bl_idname != 'CompositorNodeTree':
        nt = bpy.data.node_groups.new(GROUP, 'CompositorNodeTree')
    if nt.get("lfsim_version") != VERSION:
        _build(nt)
    return nt


def viewing_aperture(scene):
    """(marked f-number you look through, N_eff with bellows)."""
    from . import camera as lfcam
    cam = scene.camera
    g = scene.lfsim_gg
    if cam is None or not lfcam.is_lfsim(cam.data):
        from . import exposure
        n, bf = exposure.aperture(scene)
        return n, n * math.sqrt(bf)
    s = cam.data.lfsim
    n = s.max_aperture if g.aperture == 'OPEN' and s.max_aperture > 0 else s.f_number
    e = optics.bellows_draw(s)
    return n, n * e / s.focal_length


def brightness_multiplier(scene):
    """Render radiance (W/m²/sr, ×683 = cd/m²) -> display value."""
    g = scene.lfsim_gg
    _n, n_eff = viewing_aperture(scene)
    if g.auto_brightness:
        from . import exposure
        return 2.0 ** exposure.exposure_stops(scene) * 2.0 ** g.adapt_stops
    l_gg_per_unit = units.LM_PER_W * GAIN / (4.0 * n_eff * n_eff)
    return l_gg_per_unit * units.MID_GREY / adaptation_cd(scene) * 2.0 ** g.adapt_stops


def adaptation_cd(scene):
    """The eye under the dark cloth adapts to the glass, but only so far:
    between ADAPT_MIN and ADAPT_MAX cd/m². Uses the first meter reading."""
    from . import meter
    pts = meter.meter_points(scene)
    if pts and "lfsim_amb_lux" in pts[0]:
        mid = glass_luminance(scene, units.MID_GREY * pts[0]["lfsim_amb_lux"] / math.pi)
        return max(ADAPT_MIN, min(ADAPT_MAX, mid))
    return ADAPT_CD


def glass_luminance(scene, scene_cd):
    _n, n_eff = viewing_aperture(scene)
    return scene_cd * GAIN / (4.0 * n_eff * n_eff)


def update(scene):
    """Configure the group from the camera; returns False when off."""
    g = getattr(scene, "lfsim_gg", None)
    if g is None or not g.enabled:
        return False
    from . import camera as lfcam
    from .film import for_scene
    nt = for_scene(scene, group())
    cam = scene.camera
    w, h, e = 120.0, 95.0, 150.0
    if cam is not None and lfcam.is_lfsim(cam.data):
        s = cam.data.lfsim
        w, h = optics.film_size(s)
        e = optics.bellows_draw(s)
    long_mm = max(w, h)
    rx = scene.render.resolution_x * scene.render.resolution_percentage / 100.0
    px_mm = long_mm / max(rx if w >= h else scene.render.resolution_y * scene.render.resolution_percentage / 100.0, 1)
    nd = nt.nodes
    nd["MM_SCALE"].inputs['Scale'].default_value = long_mm / 2.0
    nd["R_OVER_E"].inputs[1].default_value = e
    nd["FRESNEL_K"].inputs[1].default_value = 0.35 if g.fresnel else 1.0
    nd["BRIGHT"].inputs['Scale'].default_value = brightness_multiplier(scene)
    for a in ("X", "Y"):
        nd["GRID_S" + a].inputs[1].default_value = g.grid_mm
        # half line width as a fraction of the spacing; at least 0.7 px
        nd["GRID_W" + a].inputs[1].default_value = max(0.15, 0.7 * px_mm) / g.grid_mm
    nd["GRID_ON"].inputs[1].default_value = 1.0 if g.grid else 0.0
    nd["CORNER"].inputs[1].default_value = w / 2.0 + h / 2.0 - 9.0
    nd["CORNER_ON"].inputs[1].default_value = 1.0 if g.cut_corners else 0.0
    nd["GRAIN"].inputs['Size'].default_value = (1.0, 1.0)
    flip = nd["FLIP"]
    flip.inputs['Flip X'].default_value = g.inverted
    flip.inputs['Flip Y'].default_value = g.inverted
    z = g.loupe_zoom if g.loupe else 1.0
    nd["LOUPE_Z"].inputs['Scale'].default_value = 1.0 / z
    # MapUV reads the third component as alpha
    nd["LOUPE_T"].inputs[1].default_value = (g.loupe_u, g.loupe_v, 1.0) if g.loupe else (0.5, 0.5, 1.0)
    scene.compositing_node_group = nt
    scene.render.use_compositing = True
    try:
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
        scene.view_settings.exposure = 0.0
    except TypeError:
        pass
    return True


def _push_camera(scene):
    from . import camera as lfcam
    cam = scene.camera
    if cam is not None and lfcam.is_lfsim(cam.data):
        lfcam.push_params(cam.data)


def _on_update(self, context):
    scene = context.scene if context else bpy.context.scene
    _push_camera(scene)
    refresh.exposure(scene)


class LFSimGroundGlassSettings(bpy.types.PropertyGroup):
    enabled: BoolProperty(name="毛玻璃视图", default=False, update=_on_update,
                          description="Show the camera view as the ground glass looks under the dark cloth")
    aperture: EnumProperty(name="看片光圈", items=(
        ("OPEN", "全开对焦", "Lens wide open, as when focusing: brightest, shallowest depth of field"),
        ("TAKING", "收到拍摄光圈", "Stopped down to the taking aperture: true depth of field, darker")),
        default="OPEN", update=_on_update)
    inverted: BoolProperty(name="上下左右颠倒", default=True, update=_on_update)
    fresnel: BoolProperty(name="有菲涅尔透镜", default=True, update=_on_update,
                          description="A Fresnel lens evens out the brightness; without it the corners go dark")
    grid: BoolProperty(name="网格线", default=True, update=_on_update)
    grid_mm: FloatProperty(name="网格间距 (mm)", default=20.0, min=2.0, max=60.0, update=_on_update)
    cut_corners: BoolProperty(name="切角", default=True, update=_on_update,
                              description="Clipped corners of the glass (used to check vignetting)")
    auto_brightness: BoolProperty(name="自动亮度", default=False, update=_on_update,
                                  description="Off: real brightness of the glass (blue hour is nearly black)")
    adapt_stops: FloatProperty(name="眼睛适应 (档)", default=0.0, min=-4.0, max=8.0, step=50,
                               update=_on_update,
                               description="How far your eye has adapted under the dark cloth")
    loupe: BoolProperty(name="放大镜", default=False, update=_on_update)
    loupe_zoom: FloatProperty(name="倍率", default=4.0, min=1.5, max=12.0, update=_on_update)
    loupe_u: FloatProperty(default=0.5, min=0.0, max=1.0, update=_on_update)
    loupe_v: FloatProperty(default=0.5, min=0.0, max=1.0, update=_on_update)


class LFSIM_OT_loupe_here(bpy.types.Operator):
    bl_idname = "lfsim.loupe_here"
    bl_label = "放大镜对准选中物体"
    bl_description = "Put the loupe on the selected object (a person's face) to check focus"

    def execute(self, context):
        from . import camera as lfcam
        scene = context.scene
        ob = _colls_active(context)
        if ob is None or scene.camera is None:
            return {'CANCELLED'}
        p = lfcam._target_point(ob)
        u, v, front = lfcam.project_point(scene, scene.camera, p)
        if not front or not (0 <= u <= 1 and 0 <= v <= 1):
            i18n.report(self, {'ERROR'}, "物体不在画面里")
            return {'CANCELLED'}
        g = scene.lfsim_gg
        g.loupe_u, g.loupe_v = u, v
        g.loupe = True
        g.enabled = True
        return {'FINISHED'}


classes = (
    LFSimGroundGlassSettings,
    LFSIM_OT_loupe_here,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.lfsim_gg = bpy.props.PointerProperty(type=LFSimGroundGlassSettings)


def unregister():
    del bpy.types.Scene.lfsim_gg
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
