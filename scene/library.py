# SPDX-License-Identifier: GPL-3.0-or-later
"""Libraries shared by every project, kept in your user folder (not in a
.blend): locations, lighting recipes, people, and your personal
calibration (film bias, sky factor) learned from shoot reviews."""

import json
import os

import bpy
from .. import paths





BUILTIN_RECIPES = {
    "阴天 45° 柔光箱补光": {
        "note": "阴天下午：主光从相机一侧 45°、略高，比环境光亮 1/3–1 档，色温与天空一致",
        "lights": [{"head": "cob_300", "modifier": "softbox_60x90", "stand": "stand_260",
                    "gel1": "NONE", "power_stops": -2.0, "cct": 6500.0, "az": -45.0, "el": 25.0, "dist": 1.5}],
        "reflectors": [], "panels": []},
    "蓝调暖色聚光": {
        "note": "蓝调：栅格聚光加 1/2 CTO，从侧前方高处打在人身上，环境光压暗 1–2 档",
        "lights": [{"head": "cob_300", "modifier": "reflector_grid20", "stand": "stand_c_300",
                    "gel1": "CTO_HALF", "power_stops": -3.3, "cct": 5600.0, "az": 35.0, "el": 35.0, "dist": 4.0}],
        "reflectors": [], "panels": []},
    "反光板补光 (阴天)": {
        "note": "只用反光板：白面从下方侧前方补脸部暗面",
        "lights": [],
        "reflectors": [{"reflector": "reflector_5in1_110", "face": "WHITE", "az": 55.0, "el": -15.0, "dist": 0.9}],
        "panels": []},
    "柔光布 + 负补光": {
        "note": "主光透过全档柔光布，另一侧黑旗压暗暗面，立体感强",
        "lights": [{"head": "cob_300", "modifier": "std_reflector", "stand": "stand_260",
                    "gel1": "NONE", "power_stops": -1.0, "cct": 5600.0, "az": -50.0, "el": 30.0, "dist": 2.5}],
        "reflectors": [],
        "panels": [{"panel": "SILK_FULL_120", "between_light": 0, "gap": 0.9},
                   {"panel": "FLOPPY_120", "az": 70.0, "el": 0.0, "gap": 0.9}]},
}


def lib_dir():
    try:
        d = bpy.utils.user_resource('CONFIG', path="lfsim", create=True)
    except Exception:
        d = os.path.join(paths.ROOT, "_user")
        os.makedirs(d, exist_ok=True)
    return d


def lib_path():
    return os.path.join(lib_dir(), "library.json")


_LIB = None


def load(reload=False):
    global _LIB
    if _LIB is None or reload:
        data = {"sites": {}, "recipes": {}, "people": {}, "lenses": {}, "film_bias": {}, "sky_factor": {},
                "reviews": []}
        p = lib_path()
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as fh:
                    data.update(json.load(fh))
            except Exception as ex:
                print("LFSim: library:", ex)
        _LIB = data
    return _LIB


def save():
    p = lib_path()
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(load(), fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def all_recipes():
    r = dict(BUILTIN_RECIPES)
    r.update(load()["recipes"])
    return r


def film_bias(film):
    try:
        return float(load()["film_bias"].get(film, 0.0))
    except Exception:
        return 0.0


# ---------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Lighting recipes (relative to the camera–subject axis)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------


class LFSIM_OT_lib_open(bpy.types.Operator):
    bl_idname = "lfsim.lib_open"
    bl_label = "打开资料库文件夹"

    def execute(self, context):
        bpy.ops.wm.path_open(filepath=lib_dir())
        return {'FINISHED'}


classes = (
    LFSIM_OT_lib_open,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
