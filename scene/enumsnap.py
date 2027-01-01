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
    # Objects carry no LFSim property groups (only pointers to other objects): not walked, so saving
    # and loading a site with thousands of buildings costs nothing here
    yield from bpy.data.scenes
    yield from bpy.data.lights
    yield from bpy.data.cameras


def _values(grp, p):
    """{identifier: stored number}, in list order."""
    sec = DYNAMIC.get((type(grp).__name__, p.identifier))
    if sec is not None:
        from . import gear
        return {k: i for i, (k, _l, _d) in enumerate(gear.gear_enum(sec))}
    return {e.identifier: e.value for e in p.enum_items}


@bpy.app.handlers.persistent
def _on_save(_dummy=None):
    for idb in _ids():
        if idb.library is not None:
            continue
        snap = {}
        for path, grp in _groups(idb):
            for p in _enum_props(grp):
                raw = grp.get(p.identifier)
                if not isinstance(raw, int):
                    continue                    # never set: nothing that could move
                try:
                    # the name, and the number it had at this save: a later autosave or crash
                    # recovery that holds another number is left as it is
                    snap["%s.%s" % (path, p.identifier)] = {"id": getattr(grp, p.identifier), "n": raw}
                except Exception:
                    pass
        if snap:
            idb[SNAP] = snap
        elif SNAP in idb:
            del idb[SNAP]


def _pre_140():
    """A file saved before 1.4.0: a project with the sky on, and no world ever tagged with its
    location (1.4.0 gives each location its own tagged world; a later rename keeps the key)."""
    if not any(getattr(s, "lfsim_sky", None) is not None and s.lfsim_sky.enabled for s in bpy.data.scenes):
        return False
    return not any("lfsim_scene" in w for w in bpy.data.worlds)


def _proxy_says(ld, a, b):
    """Which of two modifier ids the light's saved proxy mesh was built for: a, b or None."""
    from . import gear
    from .colls import ROLE
    users = [o for o in bpy.data.objects if o.data == ld]
    kids = [c for o in users for c in o.children if c.get(ROLE) == "PROXY" and c.type == 'MESH']
    if not kids:
        return None
    me = kids[0].data
    def key(v):           # rounded for the order (float noise near 0 must not reorder), exact for the compare
        return tuple(round(c, 3) + 0.0 for c in v), tuple(v)

    have = sorted(key(tuple(v.co)) for v in me.vertices)
    mods = gear.db()["modifiers"]

    def fits(mid):
        m = mods.get(mid)
        if m is None:
            return False
        verts, _f = gear.proxy_mesh_for(m)
        want = sorted(key(tuple(map(float, v))) for v in verts)
        return len(want) == len(have) and all(
            abs(x - y) < 2e-3 for (_ka, a), (_kb, b) in zip(want, have) for x, y in zip(a, b))

    fa, fb = fits(a), fits(b)
    return a if fa and not fb else b if fb and not fa else None


@bpy.app.handlers.persistent
def _on_load(_dummy=None):
    old = _pre_140()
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
                entry = snap.get("%s.%s" % (path, p.identifier)) if snap else None
                if isinstance(entry, dict):
                    want, at_save = entry.get("id"), entry.get("n")
                    if at_save is not None and at_save != stored:
                        continue            # changed after the last real save (autosave, recovery): leave it
                else:
                    want = entry
                if snap is None and DYNAMIC.get((type(grp).__name__, p.identifier)) == INSERTED_140[0]:
                    # no snapshot: a file from 1.4.0 or before. The light's modifier proxy was built
                    # for the real choice, so it tells whether the number is the old or the new one.
                    cut = vals.get(INSERTED_140[1], len(vals))
                    if cut <= stored < len(vals) - 1:
                        names = list(vals)
                        says = _proxy_says(idb, names[stored], names[stored + 1]) \
                            if isinstance(idb, bpy.types.Light) else None
                        if says == names[stored + 1] or (says is None and old):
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
