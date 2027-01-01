# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-location copies of the LFSim compositor groups (film, false colour, ground glass, fog)."""
import bpy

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
