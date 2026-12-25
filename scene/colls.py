# SPDX-License-Identifier: GPL-3.0-or-later
"""Collections per scene. Every location is its own scene, so the gear,
people and site of one location must never show up in another."""

import bpy

ROLE = "lfsim_role"   # custom property that says what an LFSim object is


def scene_coll(scene, base, parent=None, create=True):
    """The collection called `base` that belongs to this scene (searched in
    the whole scene), created under `parent` (default: the scene) if missing."""
    for c in scene.collection.children_recursive:
        tag = c.get("lfsim_base")
        if tag == base or (tag is None and c.name == base):
            if tag is None:
                try:
                    c["lfsim_base"] = base
                except Exception:
                    pass
            return c
    if not create:
        return None
    name = base if base not in bpy.data.collections else "%s · %s" % (base, scene.name)
    c = bpy.data.collections.new(name)
    c["lfsim_base"] = base
    (parent or scene.collection).children.link(c)
    return c


def selected(context):
    """Selected objects, also when an operator runs without a 3D view context."""
    vl = getattr(context, "view_layer", None) or bpy.context.view_layer
    return [o for o in vl.objects if o.select_get(view_layer=vl)]



def active(context):
    """Active object, also when an operator runs without a 3D view context."""
    ob = getattr(context, "active_object", None)
    if ob is not None:
        return ob
    vl = getattr(context, "view_layer", None) or bpy.context.view_layer
    return vl.objects.active
