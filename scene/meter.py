# SPDX-License-Identifier: GPL-3.0-or-later
"""Virtual light meter, frame exposure analysis and calibration.

Readings are made by rendering a tiny white Lambertian sensor with Cycles,
so every light, the sky, shadows and bounce light (reflectors) count, the
same way a real incident meter sees them.
"""

import math
import os
import tempfile

import bpy
from .colls import face_point as _face_point
from . import refresh

from .. import i18n

from .colls import ROLE, active as _colls_active, selected as _colls_selected

import numpy as np
from bpy.props import EnumProperty, FloatProperty, IntProperty
from mathutils import Vector

from ..core import units, expocalc
from ..core.expocalc import LATITUDE, ZONE_COLOURS
from .renderstate import _RenderState

SENSOR_SIZE = 0.02


# ---------------------------------------------------------------------------
# Low level rendering helpers
# ---------------------------------------------------------------------------

def _tmp(name):
    return os.path.join(tempfile.gettempdir(), "lfsim_%s_%d.exr" % (name, os.getpid()))


def _load_exr(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    try:
        os.remove(path)
    except OSError:
        pass
    return buf.reshape(h, w, 4)


def _render(scene, path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True, scene=scene.name)
    return _load_exr(path)


def _white_material():
    m = bpy.data.materials.get("LFSim Sensor")
    if m is None:
        m = bpy.data.materials.new("LFSim Sensor")
        m.use_nodes = True
        nt = m.node_tree
        for n in list(nt.nodes):
            if n.bl_idname != 'ShaderNodeOutputMaterial':
                nt.nodes.remove(n)
        d = nt.nodes.new('ShaderNodeBsdfDiffuse')
        d.inputs['Color'].default_value = (1, 1, 1, 1)
        d.inputs['Roughness'].default_value = 0.0
        out = next(n for n in nt.nodes if n.bl_idname == 'ShaderNodeOutputMaterial')
        nt.links.new(d.outputs[0], out.inputs['Surface'])
    return m


def _bake_material():
    m = bpy.data.materials.get("LFSim Sensor Bake")
    if m is None:
        m = bpy.data.materials.new("LFSim Sensor Bake")
        nt = m.node_tree
        for n in list(nt.nodes):
            if n.type != 'OUTPUT_MATERIAL':
                nt.nodes.remove(n)
        d = nt.nodes.new('ShaderNodeBsdfDiffuse')
        d.inputs['Color'].default_value = (1, 1, 1, 1)
        d.inputs['Roughness'].default_value = 0.0
        nt.links.new(d.outputs[0], next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL').inputs['Surface'])
        t = nt.nodes.new('ShaderNodeTexImage')
        t.name = "LFSIM_BAKE_TARGET"
    return m


def irradiance_many(scene, specs, samples=256, hidden=(), rgb=False):
    """Irradiance (Blender W/m^2) at many points in ONE Cycles bake.

    specs: [(location, normal)]. Each becomes a small white square in one
    temporary mesh that nothing else can see; the diffuse light falling on it
    is baked into its own cell of a tiny float image (E = pi x baked value)."""
    if not specs:
        return []
    cell = 4
    n = len(specs)
    w, h = n * cell, cell
    half = SENSOR_SIZE / 2
    verts, faces, uvs = [], [], []
    for i, (loc, nor) in enumerate(specs):
        rot = Vector(nor).normalized().to_track_quat('Z', 'Y').to_matrix()
        b = len(verts)
        for x, y in ((-half, -half), (half, -half), (half, half), (-half, half)):
            verts.append(tuple(Vector(loc) + rot @ Vector((x, y, 0.0))))
        faces.append((b, b + 1, b + 2, b + 3))
        u0, u1 = (i * cell + 0.5) / w, ((i + 1) * cell - 0.5) / w
        v0, v1 = 0.5 / h, (cell - 0.5) / h
        uvs += [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    me = bpy.data.meshes.new("lfsim_sensors")
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new()
    for li, lp in enumerate(me.loops):
        uv.data[li].uv = uvs[lp.vertex_index]
    mat = _bake_material()
    me.materials.append(mat)
    img = bpy.data.images.new("lfsim_sensor_bake", w, h, float_buffer=True, alpha=False)
    tgt = mat.node_tree.nodes["LFSIM_BAKE_TARGET"]
    tgt.image = img
    mat.node_tree.nodes.active = tgt
    ob = bpy.data.objects.new("lfsim_sensors", me)
    scene.collection.objects.link(ob)
    for k in ("visible_camera", "visible_shadow", "visible_diffuse", "visible_glossy",
              "visible_transmission", "visible_volume_scatter"):
        setattr(ob, k, False)
    restore = [(o, o.hide_render) for o in hidden]
    for o in hidden:
        o.hide_render = True
    ctx = bpy.context
    vl = ctx.view_layer
    sel = [o for o in vl.objects if o.select_get()]
    act = vl.objects.active
    try:
        if ctx.mode != 'OBJECT' and act is not None:
            bpy.ops.object.mode_set(mode='OBJECT')
        for o in sel:
            o.select_set(False)
        ob.select_set(True)
        vl.objects.active = ob
        with _RenderState(scene):
            scene.cycles.samples = samples
            bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, margin=0,
                                use_clear=True, target='IMAGE_TEXTURES')
        a = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(a)
        a = a.reshape(h, w, 4)
    finally:
        for o, v in restore:
            o.hide_render = v
        ob.select_set(False)
        for o in sel:
            try:
                o.select_set(True)
            except Exception:
                pass
        vl.objects.active = act
        tgt.image = None
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.meshes.remove(me)
        bpy.data.images.remove(img)
    out = []
    for i in range(n):
        px = a[1:cell - 1, i * cell + 1:(i + 1) * cell - 1, :3].reshape(-1, 3).mean(0)
        e = math.pi * float(np.dot(px, units.LUMA))
        out.append((e, tuple(math.pi * float(c) for c in px)) if rgb else e)
    return out


def render_irradiance(scene, loc, normal, samples=256, hidden=()):
    """Irradiance (Blender W/m^2) on a small plane at loc facing normal."""
    return irradiance_many(scene, [(loc, normal)], samples, hidden)[0]


@refresh.provide_light_meter
def light_irradiance_per_watt(light_data, distance=1.0):
    """On-axis irradiance (W/m^2) at `distance` per watt of light energy.

    Spot and point lights are analytic (I = P / 4 pi). Area lights, whose
    on-axis intensity depends on size and spread in Cycles, are measured with
    a bake far away from the scene, with everything else and the sky hidden.
    (Same bake as the meter, so lights and meter readings agree.)"""
    if light_data.type in {'POINT', 'SPOT'}:
        return 1.0 / (4.0 * math.pi * distance * distance)
    if light_data.type == 'SUN':
        return 1.0
    from . import gear
    key = (gear.geometry_key(light_data), round(distance, 3))
    if key in _CALIB_CACHE:
        return _CALIB_CACHE[key]
    scene = bpy.context.scene
    world = scene.world
    ld = light_data.copy()
    ld.energy = 100.0
    ld.use_temperature = False
    ld.color = (1, 1, 1)
    lo = bpy.data.objects.new("lfsim_calib_light", ld)
    far = Vector((0.0, 0.0, 50000.0))
    try:
        # 50 km above the site with no sky: nothing else reaches the meter, so the
        # scene does not need hiding (hiding every object forces a full re-sync)
        scene.world = None
        scene.collection.objects.link(lo)
        lo.location = far + Vector((0, 0, distance))
        e = irradiance_many(scene, [(far, Vector((0, 0, 1)))], 64)[0]
    finally:
        scene.world = world
        bpy.data.objects.remove(lo, do_unlink=True)
        bpy.data.lights.remove(ld)
    _CALIB_CACHE[key] = e / 100.0
    return _CALIB_CACHE[key]


_CALIB_CACHE = {}   # same modifier geometry → same calibration, measured once per session


# ---------------------------------------------------------------------------
# Meter points
# ---------------------------------------------------------------------------

def meter_points(scene):
    return [o for o in scene.objects if o.get(ROLE) == "METER"]


def flash_light_objects(scene):
    out = []
    for o in scene.objects:
        if o.type == 'LIGHT' and getattr(o.data, "lfsim", None) and o.data.lfsim.head:
            from . import gear
            if gear.is_flash(o.data):
                out.append(o)
    return out


def artificial_light_objects(scene):
    return [o for o in scene.objects
            if o.type == 'LIGHT' and getattr(o.data, "lfsim", None) and o.data.lfsim.head]


def meter_normal(scene, ob):
    cam = scene.camera
    loc = ob.matrix_world.translation.copy()
    if ob.get("lfsim_face_camera", True) and cam is not None:
        normal = (cam.matrix_world.translation - loc)
    else:
        normal = ob.matrix_world.to_3x3() @ Vector((0, 0, 1))
    if normal.length < 1e-6:
        normal = Vector((0, 0, 1))
    return loc, normal


_KEY_CACHE = {}


PHYS_CACHE = {}     # checks.physical_warnings per scene, same lifetime as _KEY_CACHE


@bpy.app.handlers.persistent
def _forget_keys(*_a):
    _KEY_CACHE.clear()
    PHYS_CACHE.clear()


def state_key(scene):
    """Cached between scene changes: panels ask for it on every redraw."""
    k = _KEY_CACHE.get(scene.name)
    if k is None:
        k = _KEY_CACHE[scene.name] = _state_key(scene)
    return k


def _state_key(scene):
    """Everything that changes a reading, rounded: readings taken under another key are out of date."""
    from . import exposure
    sk, t = scene.lfsim_sky, scene.lfsim_exp
    parts = [sk.year, sk.month, sk.day, round(sk.hour, 2), sk.condition, round(sk.calibration, 3),
             t.film, round(expocalc.shutter_seconds(t), 5), t.filter1, t.filter2, round(t.exposure_comp, 2)]
    try:
        n, _bf = exposure.aperture(scene)
        parts.append(round(n, 2))
    except Exception:
        pass
    cam = scene.camera
    if cam is not None:
        parts += [round(x, 3) for x in cam.matrix_world.translation]
        parts += [round(x, 4) for x in cam.matrix_world.to_quaternion()]
        cs = getattr(cam.data, "lfsim", None)
        if cs is not None:
            for p in cs.bl_rna.properties.keys():
                v = getattr(cs, p, None)
                if isinstance(v, float):
                    parts.append(round(v, 4))
                elif isinstance(v, (int, str, bool)):
                    parts.append(v)
    parts += [scene.render.resolution_x, scene.render.resolution_y]
    for o in sorted(artificial_light_objects(scene), key=lambda o: o.name):
        ls = getattr(o.data, "lfsim", None)
        parts += [o.name, round(getattr(ls, "power_stops", 0.0), 2), o.hide_render]
        parts += [round(x, 2) for x in o.matrix_world.translation]
    for o in scene.objects:
        if o.get(ROLE) in {"PERSON", "METER"}:
            parts += [o.name] + [round(x, 2) for x in o.matrix_world.translation]
    # everything the light bake depends on (gels, modifiers, aim, reflectors, silks, haze …)
    import hashlib
    parts.append(hashlib.md5(_contrib_key(scene).encode()).hexdigest()[:16])
    return "|".join(str(p) for p in parts)


def is_fresh(scene, stored):
    return bool(stored) and stored == state_key(scene)


def light_contributions(scene, pts, samples=256):
    """Per point: natural light and each artificial light's irradiance at its
    current power. Light transport is linear, so after this any change of power
    or on/off is arithmetic. Cached until anything but light powers changes.
    Costs 1 + number of lights bakes for ALL points together."""
    arts = artificial_light_objects(scene)
    gkey = _contrib_key(scene)
    cache = scene.get("lfsim_contrib")
    names = [o.name for o in pts]
    if (cache and cache.get("key") == gkey and "nat_rgb" in cache and all(n in cache["pts"] for n in names)
            and all("flash_t" in c for c in cache["per"].values())):     # caches from before 1.4.1: bake again
        pass
    else:
        # always every meter point of the scene: later single-point calls hit the cache
        allp = list(pts) + [o for o in meter_points(scene) if o not in pts]
        pts, names = allp, [o.name for o in allp]
        from . import farenv
        if farenv.ensure(scene):
            gkey = _contrib_key(scene)
        specs = [meter_normal(scene, o) for o in pts]
        nat_full = irradiance_many(scene, specs, samples, hidden=arts, rgb=True)
        nat = [e for e, _c in nat_full]
        nat_rgb = [list(c) for _e, c in nat_full]
        per = {}
        for L in arts:
            others = [o for o in arts if o is not L]
            was = L.hide_render
            L.hide_render = False   # measured even when off, so switching it on costs nothing
            try:
                # this light alone on top of nature, minus nature
                full = irradiance_many(scene, specs, samples, hidden=others, rgb=True)
            finally:
                L.hide_render = was
            lsl = getattr(L.data, "lfsim", None)
            per[L.name] = {"stops": lsl.power_stops if lsl is not None else 0.0,
                           "flash_t": _flash_time(scene),
                           "k": gear_lamp_kelvin(lsl) if lsl is not None else 0.0,
                           "e": [max(0.0, a - b) for (a, _c), b in zip(full, nat)],
                           "rgb": [[max(0.0, x - y) for x, y in zip(c, nc)] for (_a, c), nc in zip(full, nat_rgb)]}
        cache = {"key": gkey, "pts": {nm: i for i, nm in enumerate(names)}, "nat": nat, "nat_rgb": nat_rgb,
                 "per": per}
        scene["lfsim_contrib"] = cache
        _KEY_CACHE.clear()
    return cache


def _contrib_key(scene):
    """state_key without the power and on/off of artificial lights."""
    sk = scene.lfsim_sky
    parts = [sk.year, sk.month, sk.day, round(sk.hour, 2), sk.condition, round(sk.calibration, 3),
             sk.ground, sk.use_sun]
    rs = getattr(scene, "lfsim_real", None)
    if rs is not None:
        parts += [rs.haze, round(rs.visibility_km, 2), rs.wet, getattr(rs, "far_env", False)]
        if getattr(rs, "far_env", False):
            parts.append(scene.get("lfsim_farenv_key", ""))
    for o in sorted(artificial_light_objects(scene), key=lambda o: o.name):
        ld = o.data
        ls = getattr(ld, "lfsim", None)
        if ls is not None:
            for p in ls.bl_rna.properties.keys():
                if p not in ("rna_type", "name", "power_stops") and not p.startswith("calib"):
                    v = getattr(ls, p, None)
                    if isinstance(v, float):
                        parts.append(round(v, 4))
                    elif isinstance(v, (int, str, bool)):
                        parts.append(v)
                    elif hasattr(v, "__len__"):     # colours and other vectors
                        parts.append(",".join("%.3f" % x for x in v))
                    else:
                        parts.append("")
        parts += [o.name, ld.type, round(getattr(ld, "size", 0.0), 3), round(getattr(ld, "spot_size", 0.0), 3)]
        parts += [round(x, 3) for x in o.matrix_world.translation]
        parts += [round(x, 3) for x in o.matrix_world.to_quaternion()]
    for o in scene.objects:
        if o.get(ROLE) in {"PERSON", "METER", "REFLECTOR", "PANEL", "HAZE"}:
            parts += [o.name] + [round(x, 3) for x in o.matrix_world.translation]
            if o.get(ROLE) == "HAZE":
                parts += [round(x, 2) for x in o.scale] + [round(o.lfsim_haze_vis, 2)]
    cam = scene.camera
    if cam is not None:
        parts += [round(x, 2) for x in cam.matrix_world.translation]
    parts.append(len(scene.objects))
    return "|".join(str(p) for p in parts)


def _flash_time(scene):
    """Shutter time over reciprocity boost: a flash's render power is its output times 2^recip / t
    (see gear.py), so the baked irradiance of a flash only holds for this value."""
    es = scene.lfsim_exp
    return expocalc.shutter_seconds(es) * 2.0 ** (-expocalc.reciprocity(es))


def _flash_rescale(scene, c, o):
    """Factor from a flash's baked render irradiance to what it would be now (shutter or film
    changed since the bake). 1 for continuous lights."""
    if o not in flash_light_objects(scene) or not c.get("flash_t"):
        return 1.0
    return c["flash_t"] / max(_flash_time(scene), 1e-12)


def readings_from_contrib(scene, cache, name):
    """Natural, ambient (natural + continuous) and flash irradiance at one point now."""
    i = cache["pts"][name]
    e_nat = cache["nat"][i]
    e_cont = e_flash = 0.0
    for o in artificial_light_objects(scene):
        c = cache["per"].get(o.name)
        if c is None or o.hide_render:
            continue
        now = o.data.lfsim.power_stops if getattr(o.data, "lfsim", None) else 0.0
        e = c["e"][i] * 2.0 ** (now - c["stops"])
        if o in flash_light_objects(scene):
            e_flash += e * _flash_rescale(scene, c, o)
        else:
            e_cont += e
    return e_nat, e_nat + e_cont, e_flash


def colour_from_contrib(scene, cache, name):
    """Colour of the light falling on one point now, as the film sees it:
    (kelvin, tint_cc, natural-light kelvin or None). Flash and continuous light are weighted
    by what they put on the film (render irradiance already includes shutter and reciprocity)."""
    i = cache["pts"][name]
    nat = list(cache.get("nat_rgb", [[0, 0, 0]])[i])
    tot = list(nat)
    for o in artificial_light_objects(scene):
        c = cache["per"].get(o.name)
        if c is None or o.hide_render or "rgb" not in c:
            continue
        ls = getattr(o.data, "lfsim", None)
        now = ls.power_stops if ls is not None else 0.0
        k = 2.0 ** (now - c["stops"]) * _flash_rescale(scene, c, o)
        col = c["rgb"][i]
        if ls is not None and ls.emitter == 'TUNGSTEN' and c.get("k"):
            # dimmed or raised since the bake: the filament changed colour too
            a, b = units.kelvin_to_rgb(c["k"]), units.kelvin_to_rgb(gear_lamp_kelvin(ls))
            col = [x * bb / aa for x, aa, bb in zip(col, a, b)]
        tot = [a + b * k for a, b in zip(tot, col)]
    t = units.rgb_to_cct(tot)
    nk = units.rgb_to_cct(nat)
    if t is None:
        return None, 0.0, None
    nat_share = sum(nat) / max(sum(tot), 1e-12)
    return t[0], t[1], (nk[0] if nk is not None and nat_share > 0.1 else None)


def colour_report(scene, ob):
    """Plain-words colour reading of a measured meter point, or None.
    {"kelvin", "tint_cc", "delta_mired", "lines": [...], "filter": id or None, "gels": {light: gel id}}"""
    if "lfsim_cct" not in ob:
        return None
    from ..core import expocalc
    es = scene.lfsim_exp
    k = float(ob["lfsim_cct"])
    tint = float(ob.get("lfsim_tint_cc", 0.0))
    film_k = units.FILMS[es.film][2]
    colour = [f for f in (es.filter1, es.filter2) if f in units.LENS_FILTERS and units.LENS_FILTERS[f][1] != 0.0]
    # what the film sees now (with the filters on the lens) …
    delta, _f, tint_txt = units.colour_advice(k, tint, film_k, expocalc.filter_mired(es))
    # … and the one colour filter that fits best with no colour filter on (the button swaps to it)
    other = expocalc.filter_mired(es) - sum(units.LENS_FILTERS[f][1] for f in colour)
    _d, fid, _t = units.colour_advice(k, tint, film_k, other)
    lines = []
    if abs(delta) < 9.0:
        lines.append("色温 %.0f K · 跟胶片 (%d K) 对得上" % (k, film_k))
    else:
        lines.append(("色温 %.0f K · 比胶片暖 %.0f mired" if delta > 0 else "色温 %.0f K · 比胶片冷 %.0f mired")
                     % (k, abs(delta)))
    if fid and colour == [fid]:
        lines.append(("镜头前的 %s 正合适" if abs(delta) < 9.0 else "镜头前的 %s 已是最接近的一片")
                     % units.LENS_FILTERS[fid][0])
        fid = None
    elif fid and abs(delta) >= 9.0:
        f = units.LENS_FILTERS[fid]
        lines.append(("镜头前换成 %s 可修正 (损失 %.1f 档)" if colour else "镜头前加 %s 可修正 (损失 %.1f 档)")
                     % (f[0], f[2]))
    elif colour and not fid:
        lines.append("镜头前的色温滤镜可以拿掉")
    else:
        fid = None
    if tint_txt:
        lines.append(tint_txt)
    gels = {}
    nat_k = ob.get("lfsim_nat_cct")
    if nat_k:
        for o in artificial_light_objects(scene):
            ls = getattr(o.data, "lfsim", None)
            if ls is None or o.hide_render or (ls.emitter == 'RGB' and ls.rgb_mode == 'COLOR'):
                continue
            lamp_k = gear_lamp_kelvin(ls)                  # what leaves the light now, gels included
            if abs(units.mired(lamp_k) - units.mired(nat_k)) < 15.0:
                continue                                    # already matches the daylight
            bare_k = gear_effective_cct(ls)                 # the lamp with no colour gel
            gid = units.gel_to_match(bare_k, nat_k)
            on = [g for g in (ls.gel1, ls.gel2) if g in units.GELS and units.GELS[g][1] != 0.0]
            if on and gid is None:
                lines.append("%s 不加色片就和自然光对得上，色片可以拿掉" % _short(o.name))
            elif gid and on != [gid]:
                gels[o.name] = gid
                lines.append(("%s 比自然光 (%.0f K) 冷，灯上加 %s 能配上" if lamp_k > nat_k else
                              "%s 比自然光 (%.0f K) 暖，灯上加 %s 能配上") % (_short(o.name), nat_k, units.GELS[gid][0]))
    return {"kelvin": round(k), "tint_cc": round(tint, 1), "delta_mired": round(delta), "filter": fid,
            "gels": gels, "lines": lines}


def gear_gel_mired(ls):
    from . import gear
    return gear.gel_loss_and_mired(ls)


def gear_lamp_kelvin(ls):
    from . import gear
    return gear.lamp_kelvin(ls)


def gear_effective_cct(ls):
    from . import gear
    return gear.effective_cct(ls)


def _short(name):
    return name.split(" · ")[0]


def measure_all(scene, pts=None, samples=256):
    """Incident readings for every meter point; one shared set of bakes."""
    from . import exposure
    sync_person_meters(scene)           # face meters sit at the face now (pose, face target, camera may have moved)
    bpy.context.view_layer.update()
    _KEY_CACHE.pop(scene.name, None)
    pts = meter_points(scene) if pts is None else list(pts)
    if not pts:
        return {}
    cache = light_contributions(scene, pts, samples)
    n_cur, _bf = exposure.aperture(scene)
    out = {}
    _KEY_CACHE.clear()
    key = state_key(scene)
    for ob in pts:
        e_nat, e_amb, e_flash = readings_from_contrib(scene, cache, ob.name)
        amb_lux = units.w_to_lux(e_amb)
        # render irradiance × shutter, minus the reciprocity boost the render gives the flash
        flash_lxs = units.w_to_lux(e_flash) * _flash_time(scene)
        n_rec = exposure.recommended_aperture(scene, amb_lux, flash_lxs)
        ob["lfsim_nat_lux"] = units.w_to_lux(e_nat)
        ob["lfsim_amb_lux"] = amb_lux
        ob["lfsim_flash_lxs"] = flash_lxs
        ob["lfsim_rec_n"] = n_rec
        ob["lfsim_dev_stops"] = 2.0 * math.log2(n_rec / n_cur)
        k, tint, nat_k = colour_from_contrib(scene, cache, ob.name)
        for prop_name, v in (("lfsim_cct", k), ("lfsim_tint_cc", tint), ("lfsim_nat_cct", nat_k)):
            if v is None:
                if prop_name in ob:
                    del ob[prop_name]
            else:
                ob[prop_name] = float(v)
        ob["lfsim_key"] = key
        out[ob] = (amb_lux, flash_lxs, n_rec)
    return out


def measure_point(scene, ob, samples=256):
    """Store ambient lux, flash lux·s and the recommended aperture on ob."""
    return measure_all(scene, [ob], samples)[ob]


def add_meter_point(context, location=None, name="测光点"):
    scene = context.scene
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = 'SPHERE'
    ob.empty_display_size = 0.05
    ob[ROLE] = "METER"
    ob["lfsim_face_camera"] = True
    ob.location = location if location is not None else scene.cursor.location
    coll = _gear_collection(scene)
    coll.objects.link(ob)
    return ob


def _gear_collection(scene, name="LFSim 测光"):
    from .colls import scene_coll
    coll = scene_coll(scene, name)
    return coll


# ---------------------------------------------------------------------------
# Frame analysis (zone map)
# ---------------------------------------------------------------------------


def analyze_frame(scene, long_side=240, samples=48):
    from . import exposure, farenv, perf
    cached = _ANALYSIS.get(scene.name)
    _KEY_CACHE.clear()
    if cached is not None and cached[0] == state_key(scene) and cached[1] == long_side:
        return cached[2], cached[3]
    farenv.ensure(scene)
    with perf.timed(scene, "曝光分析"), _RenderState(scene):
        rx, ry = scene.render.resolution_x, scene.render.resolution_y
        k = long_side / max(rx, ry)
        scene.render.resolution_x = max(8, round(rx * k))
        scene.render.resolution_y = max(8, round(ry * k))
        scene.cycles.samples = samples
        a = _render(scene, _tmp("frame"))
    rgb = a[:, :, :3]
    # Film balance and filters change colour, not the luminance zones much;
    # zones use the exposure multiplier only.
    m = 2.0 ** exposure.exposure_stops(scene)
    y = np.tensordot(rgb, np.array(units.LUMA, dtype=np.float32), axes=([2], [0])) * m
    stops = np.log2(np.maximum(y, 1e-8) / units.MID_GREY)
    film = units.FILMS[scene.lfsim_exp.film]
    lo, hi = LATITUDE[film[3]]
    stats = {
        "median": float(np.median(stops)),
        "p05": float(np.percentile(stops, 5)),
        "p95": float(np.percentile(stops, 95)),
        "over": float((stops > hi).mean() * 100.0),
        "under": float((stops < lo).mean() * 100.0),
        "lo": lo, "hi": hi,
    }
    # false colour image
    h, w = stops.shape
    col = np.zeros((h, w, 4), dtype=np.float32)
    col[:, :, 3] = 1.0
    prev = -1e9
    for ub, c, _lab in ZONE_COLOURS:
        mask = (stops > prev) & (stops <= ub)
        col[mask, 0:3] = c
        prev = ub
    name = "LFSim 曝光分区"
    img = bpy.data.images.get(name)
    if img is not None and tuple(img.size) != (w, h):
        bpy.data.images.remove(img)
        img = None
    if img is None:
        img = bpy.data.images.new(name, w, h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = 'Non-Color' if 'Non-Color' in [
        i.name for i in img.colorspace_settings.bl_rna.properties['name'].enum_items] else img.colorspace_settings.name
    img.pixels.foreach_set(col.ravel())
    img.update()
    scene["lfsim_zone_stats"] = stats
    _KEY_CACHE.clear()
    scene["lfsim_zone_key"] = state_key(scene)
    _ANALYSIS[scene.name] = (scene["lfsim_zone_key"], long_side, stats, stops)
    return stats, stops


_ANALYSIS = {}


def face_spot(scene, stops, person):
    """Median stops over the face of a person (about the size of the face)."""
    from . import camera as lfcam
    from mathutils import Vector
    cam = scene.camera
    h, w = stops.shape
    p = _face_point(person)
    u, v, front = lfcam.project_point(scene, cam, p)
    if not front or not (0 <= u <= 1 and 0 <= v <= 1):
        return None
    right = cam.matrix_world.to_3x3() @ Vector((1, 0, 0))
    u2, v2, _f = lfcam.project_point(scene, cam, p + right * 0.07)
    r = max(abs(u2 - u) * w, 1.0)
    x0, x1 = int(max(0, u * w - r)), int(min(w, u * w + r + 1))
    y0, y1 = int(max(0, v * h - r)), int(min(h, v * h + r + 1))
    if x1 <= x0 or y1 <= y0:
        return None
    return float(np.median(stops[y0:y1, x0:x1]))


def spot_reading(scene, stops, ob):
    """Median stops of the middle of an object's projected bounding box."""
    from . import camera as lfcam
    cam = scene.camera
    h, w = stops.shape
    if ob.type == 'MESH' and len(ob.data.vertices):
        mw = ob.matrix_world
        verts = ob.data.vertices
        step = max(1, len(verts) // 400)
        pts = [mw @ verts[i].co for i in range(0, len(verts), step)]
    else:
        pts = [ob.matrix_world.translation]
    uv = []
    for p in pts:
        u, v, front = lfcam.project_point(scene, cam, p)
        if front:
            uv.append((u, v))
    if not uv:
        return None
    us = sorted(u for u, _ in uv)
    vs = sorted(v for _, v in uv)
    u0, u1 = us[0], us[-1]
    v0, v1 = vs[0], vs[-1]
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    hu, hv = max((u1 - u0) * 0.25, 1.0 / w), max((v1 - v0) * 0.25, 1.0 / h)
    x0, x1 = int((cu - hu) * w), int(math.ceil((cu + hu) * w))
    y0, y1 = int((cv - hv) * h), int(math.ceil((cv + hv) * h))
    x0, x1 = max(0, x0), min(w, max(x1, x0 + 1))
    y0, y1 = max(0, y0), min(h, max(y1, y0 + 1))
    if x0 >= w or y0 >= h or x1 <= 0 or y1 <= 0:
        return None
    return float(np.median(stops[y0:y1, x0:x1]))


# ---------------------------------------------------------------------------
# Zone placement and face lighting ratio
# ---------------------------------------------------------------------------

ZONE_ITEMS = [("%d" % z, "%s 区 (%+d 档)" % (r, z - 5), d) for z, r, d in (
    (2, "II", "有纹理的最深黑"), (3, "III", "暗部细节"), (4, "IV", "深色衣物、阴影里的脸"),
    (5, "V", "中灰"), (6, "VI", "亚洲/白人肤色的亮面"), (7, "VII", "浅色皮肤高光、浅色衣物"),
    (8, "VIII", "白色有纹理 (白衬衫、雪)"), (9, "IX", "接近纯白"))]


def frame_readings(scene, stops, extra=()):
    """Faces of every person, every meter point and any extra objects, in stops from mid grey."""
    out = {}
    for ob in scene.objects:
        if ob.get(ROLE) == "PERSON" and ob.visible_get():
            r = face_spot(scene, stops, ob)
            if r is not None:
                out[ob.name + " · 脸"] = r
    for ob in extra:
        if ob.get(ROLE) in {"PERSON", "STAND", "STAND_BASE", "METER"}:
            continue
        if ob.type in {'MESH', 'EMPTY'}:
            r = spot_reading(scene, stops, ob)
            if r is not None:
                out[ob.name] = r
    return out


def solve_shutter_for(scene, delta_stops):
    """Custom shutter that adds delta stops of exposure, reciprocity included."""
    from . import exposure
    s = scene.lfsim_exp
    t0 = expocalc.shutter_seconds(s)
    base = exposure.exposure_stops(scene)
    want = base + delta_stops
    lo, hi = math.log2(1e-5), math.log2(3600.0)
    s["use_custom_shutter"] = True          # raw writes: no refresh on every step of the search
    for _ in range(50):
        mid = (lo + hi) / 2
        s["custom_shutter"] = 2.0 ** mid
        if exposure.exposure_stops(scene) < want:
            lo = mid
        else:
            hi = mid
    t = 2.0 ** ((lo + hi) / 2)
    s.use_custom_shutter = True             # one real update at the end
    s.custom_shutter = t
    return t0, t


def face_ratio(scene, ob, samples=256):
    """Incident readings on the two sides of a face (normals turned 70° either
    way from the camera direction). Returns (left lux, right lux, front lux)."""
    if ob.get(ROLE) == "PERSON":
        p = _face_point(ob)
    else:
        p = ob.matrix_world.translation.copy()
    cam = scene.camera
    d = (cam.matrix_world.translation - p) if cam else Vector((0, -1, 0))
    d.z = 0.0
    if d.length < 1e-6:
        d = Vector((0, -1, 0))
    d.normalize()
    specs = []
    for a in (-70.0, 70.0, 0.0):  # picture left, picture right, front
        r = math.radians(a)
        n = Vector((d.x * math.cos(r) - d.y * math.sin(r), d.x * math.sin(r) + d.y * math.cos(r), 0.0))
        # offset the sensor 12 cm out from the head centre along its normal
        specs.append((p + n * 0.12, n))
    return tuple(units.w_to_lux(e) for e in irradiance_many(scene, specs, samples))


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
        from . import exposure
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
            t0, t = solve_shutter_for(scene, delta)
            msg = "%s点测 %+.1f 档 → 放到 %s 区：快门 %s → %s" % ("脸部" if person is not None else "", 
                r, self.zone, units.shutter_str(t0), units.shutter_str(t))
            if flash_light_objects(scene):
                msg += "（闪光不受快门影响，闪光为主时请用光圈模式）"
        else:
            cam = scene.camera.data
            n0, _bf = exposure.aperture(scene)
            n = units.snap_aperture(n0 * 2.0 ** (-delta / 2.0))
            from . import camera as lfcam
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


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def _meter_at_face(context, person):
    loc = _face_point(person)
    cam = context.scene.camera
    if cam is not None:
        d = (cam.matrix_world.translation - loc)
        d.z = 0
        if d.length > 1e-6:
            loc = loc + d.normalized() * 0.15
    for o in meter_points(context.scene):
        if o.name == "测光点 · " + person.name:
            o.location = loc
            return o
    mp = add_meter_point(context, loc)
    mp.name = "测光点 · " + person.name
    return mp


def sync_person_meters(scene):
    """A person's own meter point (“测光点 · name”) always sits 15 cm in front of the face,
    toward the camera, even after the person, the camera or the person's look changes."""
    cam = scene.camera
    for o in meter_points(scene):
        if not o.name.startswith("测光点 · "):
            continue
        from .colls import find
        person = find(scene, o.name[len("测光点 · "):])
        if person is None or person.get(ROLE) != "PERSON":
            continue
        loc = _face_point(person)
        if cam is not None:
            d = cam.matrix_world.translation - loc
            d.z = 0
            if d.length > 1e-6:
                loc = loc + d.normalized() * 0.15
        o.matrix_world.translation = loc
        o.matrix_world = o.matrix_world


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
        from . import perf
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
        from . import gear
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
