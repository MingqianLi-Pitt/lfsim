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


def base_name(name):
    """Name without Blender's copy suffix: "模特 A.002" -> "模特 A"."""
    import re
    return re.sub(r"\.\d{3,}$", "", name or "")


def find(scene, name):
    """The object called name in this scene; after a scene copy (names get .001, .002 …)
    the one in this scene with the same base name. None if not found or ambiguous."""
    if not name:
        return None
    ob = scene.objects.get(name)
    if ob is not None:
        return ob
    b = base_name(name)
    hits = [o for o in scene.objects if base_name(o.name) == b]
    return hits[0] if len(hits) == 1 else None


def face_point(person):
    """Where the face is, in world space. A face target (an Empty, or a bone of an armature such as
    the head or an eye) wins over the stored offset, so meters, light aim and focus follow the real
    face when the pose changes (sitting, looking down, turning round)."""
    from mathutils import Vector
    tgt = getattr(person, "lfsim_face_target", None)
    if tgt is not None:
        bone = getattr(person, "lfsim_face_bone", "")
        if tgt.type == 'ARMATURE' and bone and bone in tgt.pose.bones:
            return tgt.matrix_world @ tgt.pose.bones[bone].head
        return tgt.matrix_world.translation.copy()
    return person.matrix_world @ Vector(person.get("lfsim_face", (0.0, 0.0, 1.6)))
