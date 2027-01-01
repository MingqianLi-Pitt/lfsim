# SPDX-License-Identifier: GPL-3.0-or-later
"""Plain-words summaries of a light and the in-frame check."""

import math
from ..colls import ROLE
from mathutils import Vector
from ...core import units
from .catalog import db
from .output import current_output


def frame_check(context):
    from .. import camera as lfcam
    scene = context.scene
    cam = scene.camera
    if cam is None:
        return []
    dg = context.evaluated_depsgraph_get()
    hits = []
    for ob in scene.objects:
        role = ob.get(ROLE)
        if role not in {"LIGHT", "PROXY", "STAND", "STAND_BASE", "REFLECTOR", "PANEL"}:
            continue
        ev = ob.evaluated_get(dg)
        mw = ev.matrix_world
        pts = []
        if ob.type == 'MESH':
            me = ev.data
            step = max(1, len(me.vertices) // 200)
            pts = [mw @ me.vertices[i].co for i in range(0, len(me.vertices), step)]
            if role == "STAND":
                pts += [mw @ Vector((0, 0, z / 10.0)) for z in range(11)]
        else:
            pts = [mw.translation]
            if ob.type == 'LIGHT' and ob.data.type == 'AREA':
                sx, sy = ob.data.size / 2, (ob.data.size_y if ob.data.shape in {'RECTANGLE', 'ELLIPSE'} else ob.data.size) / 2
                pts += [mw @ Vector((x, y, 0)) for x in (-sx, sx) for y in (-sy, sy)]
        for p in pts:
            u, v, front = lfcam.project_point(scene, cam, p)
            if front and 0.0 <= u <= 1.0 and 0.0 <= v <= 1.0:
                owner = ob.get("lfsim_owner") or (ob.parent.name if role == "PROXY" and ob.parent else ob.name)
                hits.append((owner, role))
                break
    return hits


ROLE_NAMES = {"LIGHT": "灯", "PROXY": "附件", "STAND": "灯架", "STAND_BASE": "灯架脚",
              "REFLECTOR": "反光板", "PANEL": "柔光布/黑旗"}


def light_summary(ld, scene):
    """Flash: rated Ws, the power setting and what it gives now; continuous: percent and lux. Never the
    render light's W (that is a Blender unit, not a flash's Ws)."""
    kind, out = current_output(ld, scene)
    ls = ld.lfsim
    if kind == "lxs":
        n = math.sqrt(out * 100.0 / scene.lfsim_exp.meter_c)
        txt = "%s · 1 米 ISO100 %s" % (units.fraction_str(ls.power_stops), units.fstop_str(n))
        if ls.ws > 0:
            txt = "额定 %.0f Ws · %s = %.0f Ws · 1 米 ISO100 %s" % (
                ls.ws, units.fraction_str(ls.power_stops), ls.ws * 2 ** ls.power_stops, units.fstop_str(n))
        return txt
    return "%d%% · 1 米 %.0f lux" % (round(100 * 2 ** ls.power_stops), out)


def modifier_summary(ls):
    """One line about the modifier, marked when its numbers are estimates."""
    from ... import i18n
    tr = i18n.tr
    m = db()["modifiers"].get(ls.modifier)
    if not m or ls.modifier == "none":
        return None
    size = m.get("size_x", m.get("size_m"))
    parts = []
    if size:
        parts.append(tr("口径 %.2f m" if m.get("shape") == "DISK" else "宽 %.2f m") % size)
    if m.get("depth_m"):
        parts.append(tr("深 %.2f m") % m["depth_m"])
    beam = m.get("beam_deg", m.get("spread_deg"))
    if beam:
        parts.append(tr("光束约 %.0f°") % beam)
    parts.append(tr("损失 %.1f 档") % m.get("loss_stops", 0.0))
    return " · ".join(parts) + tr(" (估计)" if m.get("estimate", True) else " (实测)")
