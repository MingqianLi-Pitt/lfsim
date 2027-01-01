# SPDX-License-Identifier: GPL-3.0-or-later
"""Colour temperature advice from a measured meter point."""

from ...core import units
from ..gear.output import effective_cct, lamp_kelvin
from .points import artificial_light_objects


def colour_report(scene, ob):
    """Plain-words colour reading of a measured meter point, or None.
    {"kelvin", "tint_cc", "delta_mired", "lines": [...], "filter": id or None, "gels": {light: gel id}}"""
    if "lfsim_cct" not in ob:
        return None
    from ...core import expocalc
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
            lamp_k = lamp_kelvin(ls)                  # what leaves the light now, gels included
            if abs(units.mired(lamp_k) - units.mired(nat_k)) < 15.0:
                continue                                    # already matches the daylight
            bare_k = effective_cct(ls)                 # the lamp with no colour gel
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


def _short(name):
    return name.split(" · ")[0]
