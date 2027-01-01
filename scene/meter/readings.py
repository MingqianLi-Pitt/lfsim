# SPDX-License-Identifier: GPL-3.0-or-later
"""Light contributions per light (baked once), readings at the meter points."""

import math
import bpy
from ..colls import face_point as _face_point
from ..colls import ROLE
from mathutils import Vector
from ...core import units, expocalc
from .bake import irradiance_many
from ..gear.output import lamp_kelvin
from .fresh import _KEY_CACHE, _contrib_key, state_key
from .points import artificial_light_objects, flash_light_objects, meter_normal, meter_points, sync_person_meters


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
        from .. import farenv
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
                           "k": lamp_kelvin(lsl) if lsl is not None else 0.0,
                           "e": [max(0.0, a - b) for (a, _c), b in zip(full, nat)],
                           "rgb": [[max(0.0, x - y) for x, y in zip(c, nc)] for (_a, c), nc in zip(full, nat_rgb)]}
        cache = {"key": gkey, "pts": {nm: i for i, nm in enumerate(names)}, "nat": nat, "nat_rgb": nat_rgb,
                 "per": per}
        scene["lfsim_contrib"] = cache
        _KEY_CACHE.clear()
    return cache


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
            a, b = units.kelvin_to_rgb(c["k"]), units.kelvin_to_rgb(lamp_kelvin(ls))
            col = [x * bb / aa for x, aa, bb in zip(col, a, b)]
        tot = [a + b * k for a, b in zip(tot, col)]
    t = units.rgb_to_cct(tot)
    nk = units.rgb_to_cct(nat)
    if t is None:
        return None, 0.0, None
    nat_share = sum(nat) / max(sum(tot), 1e-12)
    return t[0], t[1], (nk[0] if nk is not None and nat_share > 0.1 else None)


def measure_all(scene, pts=None, samples=256):
    """Incident readings for every meter point; one shared set of bakes."""
    from .. import exposure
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
