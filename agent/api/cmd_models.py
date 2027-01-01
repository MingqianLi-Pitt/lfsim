# SPDX-License-Identifier: GPL-3.0-or-later
"""Own body models and their automatic skeletons; real locations as Gaussian splats."""

import os

from .cmd_base import Error, _desc, _obj, _person, _scene


def use_own_model(path, name=None, facing="NEG_Y"):
    """Put a model file (.glb .gltf .fbx .obj .ply .vrm) on a person, at her height and place.
    facing: where the model looks in its file, NEG_Y (most glTF/FBX), POS_Y, POS_X, NEG_X."""
    from ...scene import ownmodel
    ob = _person(name)
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.exists(path):
        raise Error("文件不存在：%s" % path)
    try:
        ownmodel.attach_file(ob, path, facing)
    except (ValueError, RuntimeError) as ex:
        raise Error(str(ex))
    d = _desc(ob)
    d["face_bone"] = ob.get("lfsim_face_bone_used", "")
    return d


def auto_rig(name=None):
    """Give the person's own model a skeleton with the rigging tool set in LFSim's preferences (SkinTokens,
    UniRig or a custom command). Runs in the background: poll rig_status."""
    from ...scene import autorig
    ob = _person(name)
    try:
        autorig.start(ob)
    except (RuntimeError, ValueError) as ex:
        raise Error(str(ex))
    return autorig.status(ob.name)


def rig_status(name=None):
    from ...scene import autorig
    ob = _person(name)
    st = autorig.status(ob.name)
    if st is None:
        from ...scene.ownmodel import model_root, model_armature
        root = model_root(ob)
        return {"state": "none", "has_own_model": root is not None,
                "has_skeleton": bool(root is not None and model_armature(root) is not None)}
    if st["state"] == "done":
        st["person"] = _desc(ob)
    return st


def _splat_desc(ob):
    st = ob.lfsim_splat
    files = ob.get("lfsim_splat_files") or []
    planes = ob.get("lfsim_planes") or []
    return {"name": ob.name, "points": len(ob.data.points), "planes_found": len(planes), "floor_plane": st.plane,
            "flip": st.flip, "scale": round(st.scale, 4), "turn_deg": round(st.turn, 1),
            "position": [round(v, 3) for v in st.anchor], "brightness_stops": round(st.brightness, 2),
            "frames": len(files), "frame": st.frame,
            "note": "backdrop only: LFSim's lights don't light it, it blocks and bounces nothing, meters ignore it"}


def import_splat(path, x=None, y=None, z=None, brightness_stops=0.0, floor=False, floor_reflectance=0.2):
    """A capture of the real location (.ply or .spz Gaussian splat; a numbered sequence = 4D) as the
    backdrop, levelled on its floor, floor at (x, y, z) (default the 3D cursor)."""
    from ...scene import splatsite
    sc = _scene()
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.exists(path):
        raise Error("文件不存在：%s" % path)
    anchor = None
    if x is not None or y is not None or z is not None:
        c = sc.cursor.location
        anchor = (c.x if x is None else x, c.y if y is None else y, c.z if z is None else z)
    try:
        ob = splatsite.import_splat(sc, path, anchor)
        if brightness_stops:
            ob.lfsim_splat.brightness = brightness_stops
        if floor:
            splatsite.add_floor(sc, ob, floor_reflectance)
    except (ValueError, RuntimeError) as ex:
        raise Error(str(ex))
    return _splat_desc(ob)


def set_splat(name, floor_plane=None, flip=None, scale=None, turn_deg=None, x=None, y=None, z=None,
              brightness_stops=None, frame=None, floor=None, floor_reflectance=0.2):
    """Adjust a splat location: which plane is the floor, flip, scale (captures have no true size), turn,
    position of the floor, backdrop brightness, frame of a 4D capture; floor=True adds a reflecting floor."""
    from ...scene import splatsite
    ob = _obj(name)
    if not splatsite.is_splat(ob):
        raise Error("「%s」不是泼溅场地" % name)
    st = ob.lfsim_splat
    if floor_plane is not None:
        st.plane = int(floor_plane)
    if flip is not None:
        st.flip = bool(flip)
    if scale is not None:
        if not scale > 0:
            raise Error("scale 要大于 0")
        st.scale = float(scale)
    if turn_deg is not None:
        st.turn = float(turn_deg)
    if x is not None or y is not None or z is not None:
        a = list(st.anchor)
        for i, v in enumerate((x, y, z)):
            if v is not None:
                a[i] = float(v)
        st.anchor = a
    if brightness_stops is not None:
        st.brightness = float(brightness_stops)
    if frame is not None:
        st.frame = int(frame)
    if floor:
        try:
            splatsite.add_floor(_scene(), ob, floor_reflectance)
        except ValueError as ex:
            raise Error(str(ex))
    return _splat_desc(ob)
