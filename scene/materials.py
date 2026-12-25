# SPDX-License-Identifier: GPL-3.0-or-later
"""Plain colour materials for blocks, site and mannequins (reused by name)."""
import bpy


def flat(name, color, rough=0.85, alpha=1.0):
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    if b:
        b.inputs['Base Color'].default_value = (*color, 1.0)
        b.inputs['Roughness'].default_value = rough
        if alpha < 1.0:
            b.inputs['Alpha'].default_value = alpha
    m.diffuse_color = (*color, alpha)
    return m
