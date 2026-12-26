# SPDX-License-Identifier: GPL-3.0-or-later
"""Film preview in the compositor: daylight balance, colour filters and a
characteristic curve (reversal films shown as the slide on a light box,
negatives as a straight scan)."""

import bpy
from . import refresh
from bpy.props import BoolProperty

from ..core import units, expocalc
from ..core.expocalc import ZONE_COLOURS

GROUP = "LFSim Film"


def _enable_depth_pass():
    for sc in bpy.data.scenes:
        for vl in sc.view_layers:
            if not vl.use_pass_z:
                vl.use_pass_z = True


def _build(nt):
    _enable_depth_pass()
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    if not nt.interface.items_tree:
        nt.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    N = nt.nodes.new
    L = nt.links.new
    rl = N('CompositorNodeRLayers')
    rl.location = (-1300, 0)
    fogged = _fog_nodes(nt, rl, (-1100, 0))
    bal = N('ShaderNodeVectorMath')
    bal.operation = 'MULTIPLY'
    bal.name = "BALANCE"
    bal.location = (-700, 0)
    L(fogged, bal.inputs[0])
    sep = N('CompositorNodeSeparateColor')
    sep.location = (-520, 0)
    L(bal.outputs[0], sep.inputs[0])
    comb = N('CompositorNodeCombineColor')
    comb.location = (1300, 0)
    for ci in range(3):
        y = 300 - ci * 300

        def m(op, x, name=None, a=None, b=None, c=None):
            n = N('ShaderNodeMath')
            n.operation = op
            n.location = (x, y)
            if name:
                n.name = name % ci
            for idx, val in ((0, a), (1, b), (2, c)):
                if val is not None:
                    n.inputs[idx].default_value = val
            return n
        mx = m('MAXIMUM', -340, b=1e-6)
        dv = m('DIVIDE', -200, b=units.MID_GREY)
        lg = m('LOGARITHM', -60, b=2.0)
        ma = m('MULTIPLY_ADD', 80, name="CURVE_MA%d")
        ex = m('EXPONENT', 220)
        ad = m('ADD', 360, b=1.0)
        rc = m('DIVIDE', 500, a=1.0)
        sc = m('MULTIPLY', 640, name="CURVE_RANGE%d")
        pw = m('POWER', 780, a=10.0)
        byp = N('ShaderNodeMix')
        byp.data_type = 'FLOAT'
        byp.name = "BYPASS%d" % ci
        byp.location = (960, y)
        L(sep.outputs[ci], mx.inputs[0])
        L(mx.outputs[0], dv.inputs[0])
        L(dv.outputs[0], lg.inputs[0])
        L(lg.outputs[0], ma.inputs[0])
        L(ma.outputs[0], ex.inputs[0])
        L(ex.outputs[0], ad.inputs[0])
        L(ad.outputs[0], rc.inputs[1])
        L(rc.outputs[0], sc.inputs[0])
        L(sc.outputs[0], pw.inputs[1])
        L(pw.outputs[0], byp.inputs[2])      # A = film
        L(sep.outputs[ci], byp.inputs[3])    # B = straight
        L(byp.outputs[0], comb.inputs[ci])
    comb.inputs[3].default_value = 1.0
    # film character: colour gain, then saturation (0 = black and white)
    tint = N('ShaderNodeVectorMath')
    tint.operation = 'MULTIPLY'
    tint.name = "LOOK_TINT"
    tint.inputs[1].default_value = (1.0, 1.0, 1.0)
    tint.location = (1450, 0)
    L(comb.outputs[0], tint.inputs[0])
    # split toning: shadows lean one way, highlights another, blended by brightness
    lum0 = N('ShaderNodeVectorMath')
    lum0.operation = 'DOT_PRODUCT'
    lum0.inputs[1].default_value = units.LUMA
    lum0.location = (1500, -300)
    L(tint.outputs[0], lum0.inputs[0])
    tone = N('ShaderNodeMix')
    tone.data_type = 'RGBA'
    tone.clamp_factor = True
    tone.name = "LOOK_TONE"
    tone.location = (1550, -150)
    ta = next(i for i in tone.inputs if i.name == "A" and i.type == 'RGBA')
    tb = next(i for i in tone.inputs if i.name == "B" and i.type == 'RGBA')
    ta.default_value = (1.0, 1.0, 1.0, 1.0)
    tb.default_value = (1.0, 1.0, 1.0, 1.0)
    L(lum0.outputs['Value'], tone.inputs[0])
    toned = N('ShaderNodeVectorMath')
    toned.operation = 'MULTIPLY'
    toned.location = (1620, 0)
    L(tint.outputs[0], toned.inputs[0])
    L(next(o for o in tone.outputs if o.type == 'RGBA'), toned.inputs[1])
    lum = N('ShaderNodeVectorMath')
    lum.operation = 'DOT_PRODUCT'
    lum.inputs[1].default_value = units.LUMA
    lum.location = (1700, -150)
    L(toned.outputs[0], lum.inputs[0])
    sat = N('ShaderNodeMix')
    sat.data_type = 'RGBA'
    sat.clamp_factor = False
    sat.name = "LOOK_SAT"
    sat.location = (1780, 0)
    sat.inputs[0].default_value = 1.0
    a = next(i for i in sat.inputs if i.name == "A" and i.type == 'RGBA')
    b = next(i for i in sat.inputs if i.name == "B" and i.type == 'RGBA')
    L(lum.outputs['Value'], a)
    L(toned.outputs[0], b)
    go = N('NodeGroupOutput')
    go.location = (1980, 0)
    L(next(o for o in sat.outputs if o.type == 'RGBA'), go.inputs[0])
    nt["lfsim_version"] = 5


def _fog_nodes(nt, rl, loc):
    """Aerial perspective from the depth pass: out = image * T + air * (1 - T),
    T = exp(-sigma * distance). Replaces a volume box: same look on buildings
    hundreds of metres away, no render cost. (No visible light shafts.)
    The sky keeps its own atmosphere (T = 1 where nothing was hit), and the T map is
    despeckled: the depth pass isn't anti-aliased, so leaves and thin branches against
    the sky would otherwise flicker between full haze and none, pixel by pixel."""
    N = nt.nodes.new
    L = nt.links.new
    x, y = loc
    depth = rl.outputs.get('Depth')
    clamp = N('ShaderNodeMath')
    clamp.operation = 'MINIMUM'
    clamp.inputs[1].default_value = 1.0e8
    clamp.location = (x - 600, y - 250)
    if depth is not None:
        L(depth, clamp.inputs[0])
    else:
        clamp.inputs[0].default_value = 0.0
    sky = N('ShaderNodeMath')
    sky.operation = 'GREATER_THAN'
    sky.inputs[1].default_value = 0.99e8          # Cycles gives the background a huge depth
    sky.location = (x - 450, y - 400)
    L(clamp.outputs[0], sky.inputs[0])
    mul = N('ShaderNodeMath')
    mul.operation = 'MULTIPLY'
    mul.name = "FOG_SIGMA"
    mul.inputs[1].default_value = 0.0
    mul.location = (x - 450, y - 250)
    L(clamp.outputs[0], mul.inputs[0])
    ex = N('ShaderNodeMath')
    ex.operation = 'EXPONENT'
    ex.location = (x - 300, y - 250)
    L(mul.outputs[0], ex.inputs[0])
    keep_sky = N('ShaderNodeMath')
    keep_sky.operation = 'MAXIMUM'
    keep_sky.location = (x - 150, y - 300)
    L(ex.outputs[0], keep_sky.inputs[0])
    L(sky.outputs[0], keep_sky.inputs[1])
    ds = N('CompositorNodeDespeckle')
    ds.name = "FOG_DESPECKLE"
    ds.location = (x - 150, y - 450)
    for i in ds.inputs:
        if i.name == "Color Threshold":
            i.default_value = 0.1
        elif i.name == "Neighbor Threshold":
            i.default_value = 0.5
    L(keep_sky.outputs[0], ds.inputs['Image'])
    inv = N('ShaderNodeMath')
    inv.operation = 'SUBTRACT'
    inv.inputs[0].default_value = 1.0
    inv.location = (x, y - 250)
    L(ds.outputs[0], inv.inputs[1])
    mix = N('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.name = "FOG_MIX"
    mix.location = (x + 150, y)
    L(inv.outputs[0], mix.inputs[0])
    a = next(i for i in mix.inputs if i.name == "A" and i.type == 'RGBA')
    b = next(i for i in mix.inputs if i.name == "B" and i.type == 'RGBA')
    b.default_value = (0.0, 0.0, 0.0, 1.0)
    L(rl.outputs['Image'], a)
    return next(o for o in mix.outputs if o.type == 'RGBA')


FOG_GROUP = "LFSim Fog"


def fog_group():
    nt = bpy.data.node_groups.get(FOG_GROUP)
    if nt is None or nt.bl_idname != 'CompositorNodeTree':
        nt = bpy.data.node_groups.new(FOG_GROUP, 'CompositorNodeTree')
    if nt.get("lfsim_version") != 2:
        _enable_depth_pass()
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        if not nt.interface.items_tree:
            nt.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
        rl = nt.nodes.new('CompositorNodeRLayers')
        out = _fog_nodes(nt, rl, (0, 0))
        go = nt.nodes.new('NodeGroupOutput')
        go.location = (400, 0)
        nt.links.new(out, go.inputs[0])
        nt["lfsim_version"] = 2
    return nt


def fog_params(scene):
    """(sigma per metre, air colour) or (0, None) when haze is off."""
    rs = getattr(scene, "lfsim_real", None)
    if rs is None or not rs.haze:
        return 0.0, None
    st = scene.get("lfsim_sky_state") or {}
    col = tuple(st.get("horizon_rgb", (0.5, 0.55, 0.6)))
    return 3.912 / (rs.visibility_km * 1000.0), col


def _set_fog(nt, scene):
    if nt is None or nt.nodes.get("FOG_SIGMA") is None:
        return
    sigma, col = fog_params(scene)
    nt.nodes["FOG_SIGMA"].inputs[1].default_value = -sigma
    if col is not None:
        b = next(i for i in nt.nodes["FOG_MIX"].inputs if i.name == "B" and i.type == 'RGBA')
        b.default_value = (*col, 1.0)


FC_GROUP = "LFSim False Colour"
FC_LO, FC_HI = -5.0, 3.5


def _build_false_colour(nt):
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    if not nt.interface.items_tree:
        nt.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    N = nt.nodes.new
    L = nt.links.new
    rl = N('CompositorNodeRLayers')
    ex = N('ShaderNodeVectorMath')
    ex.operation = 'SCALE'
    ex.name = "FC_EXP"
    L(rl.outputs['Image'], ex.inputs[0])
    dot = N('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    dot.inputs[1].default_value = units.LUMA
    L(ex.outputs[0], dot.inputs[0])
    mx = N('ShaderNodeMath')
    mx.operation = 'MAXIMUM'
    mx.inputs[1].default_value = 1e-6
    L(dot.outputs['Value'], mx.inputs[0])
    dv = N('ShaderNodeMath')
    dv.operation = 'DIVIDE'
    dv.inputs[1].default_value = units.MID_GREY
    L(mx.outputs[0], dv.inputs[0])
    lg = N('ShaderNodeMath')
    lg.operation = 'LOGARITHM'
    lg.inputs[1].default_value = 2.0
    L(dv.outputs[0], lg.inputs[0])
    mr = N('ShaderNodeMapRange')
    mr.clamp = True
    mr.inputs['From Min'].default_value = FC_LO
    mr.inputs['From Max'].default_value = FC_HI
    L(lg.outputs[0], mr.inputs['Value'])
    ramp = N('ShaderNodeValToRGB')
    cr = ramp.color_ramp
    cr.interpolation = 'CONSTANT'
    lowers = [FC_LO] + [ub for ub, _c, _l in ZONE_COLOURS[:-1]]
    cols = [c for _ub, c, _l in ZONE_COLOURS]
    while len(cr.elements) < len(cols):
        cr.elements.new(0.5)
    for el, lo, c in zip(cr.elements, lowers, cols):
        el.position = (lo - FC_LO) / (FC_HI - FC_LO)
        # ramp colours are scene-linear; the zone colours are display values
        el.color = tuple(x ** 2.2 for x in c) + (1.0,)
    L(mr.outputs['Result'], ramp.inputs['Fac'])
    go = N('NodeGroupOutput')
    L(ramp.outputs['Color'], go.inputs[0])
    nt["lfsim_version"] = 1


def fc_group():
    nt = bpy.data.node_groups.get(FC_GROUP)
    if nt is None or nt.bl_idname != 'CompositorNodeTree':
        nt = bpy.data.node_groups.new(FC_GROUP, 'CompositorNodeTree')
    if nt.get("lfsim_version") != 1:
        _build_false_colour(nt)
    return nt


def group():
    nt = bpy.data.node_groups.get(GROUP)
    if nt is None or nt.bl_idname != 'CompositorNodeTree':
        nt = bpy.data.node_groups.new(GROUP, 'CompositorNodeTree')
    if nt.get("lfsim_version") != 5:
        _build(nt)
    return nt


def balance_vector(scene):
    s = scene.lfsim_exp
    f = units.FILMS[s.film]
    ref = units.kelvin_to_rgb(f[2])
    bal = [1.0 / ref[i] for i in range(3)]
    if scene.lfsim_film.show_filters:
        filt = units.mired_filter_rgb(expocalc.filter_mired(s), f[2])
        bal = [bal[i] * filt[i] for i in range(3)]
    return bal


LFSIM_GROUPS = ("LFSim Film", "LFSim False Colour", "LFSim Ground Glass", "LFSim Fog")


def _base(nt):
    import re
    return nt.get("lfsim_base") or re.sub(r"\.\d{3,}$", "", nt.name)


def for_scene(scene, template):
    """This scene's own copy of an LFSim compositor group (film, false colour, ground glass, fog).
    Each location keeps its own film, exposure and Render Layers, so rendering several locations
    in a row never mixes them up. A copied or renamed scene gets a fresh copy of its own."""
    base = template.name
    key = "lfsim_cg_" + base
    nt = bpy.data.node_groups.get(scene.get(key, ""))
    if nt is not None and (nt.get("lfsim_scene") != scene.name or nt.get("lfsim_base") != base
                           or nt.get("lfsim_version") != template.get("lfsim_version")):
        nt = None
    if nt is None:
        nt = template.copy()
        nt.name = "%s · %s" % (base, scene.name)
        nt["lfsim_scene"] = scene.name
        nt["lfsim_base"] = base
        scene[key] = nt.name
    for n in nt.nodes:
        if n.bl_idname == 'CompositorNodeRLayers' and n.scene != scene:
            n.scene = scene
    for vl in scene.view_layers:          # the fog needs the depth pass in every location
        if not vl.use_pass_z:
            vl.use_pass_z = True
    return nt


def is_kind(scene, base):
    nt = getattr(scene, "compositing_node_group", None)
    return nt is not None and _base(nt) == base


def bind_render_layers(scene):
    """Safety net: the Render Layers node of the scene's LFSim group must point at this scene."""
    nt = getattr(scene, "compositing_node_group", None)
    if nt is None or _base(nt) not in LFSIM_GROUPS:
        return
    for n in nt.nodes:
        if n.bl_idname == 'CompositorNodeRLayers' and n.scene != scene:
            try:
                n.scene = scene
            except Exception:
                pass


@bpy.app.handlers.persistent
def _render_pre(scene, *_a):
    bind_render_layers(scene)


@bpy.app.handlers.persistent
def _depsgraph_post(scene, *_a):
    try:
        bind_render_layers(scene)
    except Exception:
        pass


def _update_core(scene):
    fs = getattr(scene, "lfsim_film", None)
    if fs is None:
        return
    from . import groundglass
    if groundglass.update(scene):
        return
    if is_kind(scene, groundglass.GROUP):
        scene.compositing_node_group = None
    if fs.false_colour:
        from . import exposure
        fc = for_scene(scene, fc_group())
        fc.nodes["FC_EXP"].inputs['Scale'].default_value = 2.0 ** exposure.exposure_stops(scene)
        scene.compositing_node_group = fc
        scene.render.use_compositing = True
        try:
            scene.view_settings.view_transform = 'Standard'
            scene.view_settings.look = 'None'
        except TypeError:
            pass
        return
    if is_kind(scene, FC_GROUP):
        scene.compositing_node_group = None
    if not fs.enabled:
        if is_kind(scene, GROUP):
            scene.compositing_node_group = None
        if fog_params(scene)[0] > 0.0:
            fg = for_scene(scene, fog_group())
            _set_fog(fg, scene)
            scene.compositing_node_group = fg
            scene.render.use_compositing = True
        elif is_kind(scene, FOG_GROUP):
            scene.compositing_node_group = None
        return
    nt = for_scene(scene, group())
    _set_fog(nt, scene)
    s = scene.lfsim_exp
    f = units.FILMS[s.film]
    from . import exposure
    m = 2.0 ** exposure.exposure_stops(scene)
    nt.nodes["BALANCE"].inputs[1].default_value = [c * m for c in balance_vector(scene)]
    reversal, dmin, dmax, k, s0 = f[3], f[4], f[5], f[6], f[7]
    for ci in range(3):
        ma = nt.nodes["CURVE_MA%d" % ci]
        ma.inputs[1].default_value = k
        ma.inputs[2].default_value = -k * s0
        nt.nodes["CURVE_RANGE%d" % ci].inputs[1].default_value = -(dmax - dmin)
        nt.nodes["BYPASS%d" % ci].inputs[0].default_value = 1.0 if reversal is None else 0.0
    sat, gain = units.film_look(s.film)
    nt.nodes["LOOK_SAT"].inputs[0].default_value = sat
    nt.nodes["LOOK_TINT"].inputs[1].default_value = gain
    sh, hi = units.film_tone(s.film)
    tone = nt.nodes["LOOK_TONE"]
    next(i for i in tone.inputs if i.name == "A" and i.type == 'RGBA').default_value = (*sh, 1.0)
    next(i for i in tone.inputs if i.name == "B" and i.type == 'RGBA').default_value = (*hi, 1.0)
    scene.compositing_node_group = nt
    scene.render.use_compositing = True
    try:
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
    except TypeError:
        pass


@refresh.on_exposure(30)
def update(scene):
    _update_core(scene)
    bind_render_layers(scene)


def _on_update(self, context):
    scene = context.scene if context else bpy.context.scene
    refresh.exposure(scene)  # sets display exposure, lights, then update()


class LFSimFilmSettings(bpy.types.PropertyGroup):
    enabled: BoolProperty(name="胶片预览", default=False, update=_on_update,
                          description="Daylight-balanced film response in render and viewport (compositor)")
    show_filters: BoolProperty(name="显示滤镜色彩", default=True, update=_on_update)
    false_colour: BoolProperty(name="伪色曝光图 (实时)", default=False, update=_on_update,
                               description="Live false colour: every pixel coloured by stops from mid grey, "
                                           "in the viewport (rendered shading) and in renders")


classes = (
    LFSimFilmSettings,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.app.handlers.render_pre.append(_render_pre)
    bpy.app.handlers.depsgraph_update_post.append(_depsgraph_post)
    bpy.types.Scene.lfsim_film = bpy.props.PointerProperty(type=LFSimFilmSettings)


def unregister():
    for h, f in ((bpy.app.handlers.render_pre, _render_pre), (bpy.app.handlers.depsgraph_update_post, _depsgraph_post)):
        if f in h:
            h.remove(f)
    del bpy.types.Scene.lfsim_film
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
