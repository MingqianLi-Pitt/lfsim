# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep enum choices by name across versions.

Blender saves an enum as its position in the item list. When a preset is added to the gear
library, or one of "my" modifiers is removed, every choice after it would silently move to the
next item on the next load (a 90 cm parabolic turning into a 60 cm one). On save we also write
each LFSim enum's identifier into the ID; on load we put back the item with that name.
"""
import bpy

SNAP = "lfsim_enums"
# enums whose items come from the gear library (Blender can't list them without a context)
DYNAMIC = {("LFSimLightSettings", "preset"): "heads",
           ("LFSimLightSettings", "modifier"): "modifiers",
           ("LFSimLightSettings", "stand"): "stands"}
# files from before 1.4.0 have no snapshot; 1.4.0 put this preset in the middle of the list
INSERTED_140 = ("modifiers", "para_60")


def _groups(idb):
    """(path, property group) for every LFSim pointer group on an ID."""
    for name in idb.bl_rna.properties.keys():
        if name.startswith("lfsim"):
            prop = idb.bl_rna.properties[name]
            if prop.type == 'POINTER':
                grp = getattr(idb, name, None)
                if isinstance(grp, bpy.types.PropertyGroup):
                    yield name, grp


def _enum_props(grp):
    for p in grp.bl_rna.properties:
        if p.type == 'ENUM' and not p.is_enum_flag and not p.is_readonly:
            yield p


def _ids():
    yield from bpy.data.scenes
    yield from bpy.data.lights
    yield from bpy.data.cameras
    yield from bpy.data.objects


def _values(grp, p):
    """{identifier: stored number}, in list order."""
    sec = DYNAMIC.get((type(grp).__name__, p.identifier))
    if sec is not None:
        from . import gear
        return {k: i for i, (k, _l, _d) in enumerate(gear._enum(sec))}
    return {e.identifier: e.value for e in p.enum_items}


@bpy.app.handlers.persistent
def _on_save(_dummy=None):
    for idb in _ids():
        if idb.library is not None:
            continue
        snap = {}
        for path, grp in _groups(idb):
            for p in _enum_props(grp):
                try:
                    snap["%s.%s" % (path, p.identifier)] = getattr(grp, p.identifier)
                except Exception:
                    pass
        if snap:
            idb[SNAP] = snap
        elif SNAP in idb:
            del idb[SNAP]


def _pre_140(scene):
    """A file saved before 1.4.0: a project with the sky on but no world of its own yet."""
    sk = getattr(scene, "lfsim_sky", None)
    if sk is None or not sk.enabled:
        return False
    w = scene.world
    return not (w is not None and w.get("lfsim_scene") == scene.name)


@bpy.app.handlers.persistent
def _on_load(_dummy=None):
    old = any(_pre_140(s) for s in bpy.data.scenes)
    for idb in _ids():
        if idb.library is not None:
            continue
        snap = idb.get(SNAP)
        snap = snap.to_dict() if snap is not None and hasattr(snap, "to_dict") else None
        for path, grp in _groups(idb):
            for p in _enum_props(grp):
                stored = grp.get(p.identifier)
                if not isinstance(stored, int):
                    continue                    # never set: the default, nothing to move
                vals = _values(grp, p)
                want = snap.get("%s.%s" % (path, p.identifier)) if snap else None
                if want is None and old and DYNAMIC.get((type(grp).__name__, p.identifier)) == INSERTED_140[0]:
                    cut = vals.get(INSERTED_140[1], len(vals))
                    if stored >= cut and stored + 1 < len(vals):
                        grp[p.identifier] = stored + 1      # raw write: no update callbacks on load
                    continue
                if want in vals and vals[want] != stored:
                    grp[p.identifier] = vals[want]


def register():
    if _on_save not in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.append(_on_save)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.insert(0, _on_load)   # before anything refreshes the scene


def unregister():
    if _on_save in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.remove(_on_save)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
