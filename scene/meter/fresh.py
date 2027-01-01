# SPDX-License-Identifier: GPL-3.0-or-later
"""Cache keys: a reading is fresh while nothing that changes the light has changed."""

import bpy
from ..colls import ROLE
from ...core import expocalc
from .points import artificial_light_objects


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
    from .. import exposure
    sk, t = scene.lfsim_sky, scene.lfsim_exp
    st = scene.get("lfsim_sky_state") or {}
    parts = [sk.year, sk.month, sk.day, round(sk.hour, 2), sk.condition, round(sk.calibration, 3),
             round(float(st.get("diffuse", 0.0))), round(float(st.get("beam", 0.0))), sk.ground, sk.use_sun,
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


def _contrib_key(scene):
    """state_key without the power and on/off of artificial lights."""
    sk = scene.lfsim_sky
    st = scene.get("lfsim_sky_state") or {}
    parts = [sk.year, sk.month, sk.day, round(sk.hour, 2), sk.condition, round(sk.calibration, 3),
             round(float(st.get("diffuse", 0.0))), round(float(st.get("beam", 0.0))), sk.ground, sk.use_sun,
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
