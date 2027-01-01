# SPDX-License-Identifier: GPL-3.0-or-later
"""Shot list: save the whole set-up (camera, movements, exposure, time and
weather, lights, reflectors) as named shots, switch between them, and
export every shot into one printable sheet."""

import json

import bpy
from .colls import ROLE
from . import refresh


from ..core import units, expocalc, sun
from bpy.props import CollectionProperty, IntProperty, StringProperty
from mathutils import Matrix


CAM_KEYS = ("body", "lens", "lens_rear_only", "coc", "film_format", "orientation", "long_side_px", "focal_length",
            "f_number", "max_aperture", "focus_distance", "bellows_override", "image_circle",
            "max_bellows", "front_rise", "front_shift", "front_tilt", "front_swing",
            "rear_rise", "rear_shift", "rear_tilt", "rear_swing", "use_dof",
            "natural_vignetting", "bellows_falloff")
EXP_KEYS = ("film", "iso_follows_film", "iso", "shutter", "use_custom_shutter",
            "custom_shutter", "filter1", "filter2", "exposure_comp", "include_bellows",
            "include_reciprocity", "meter_c", "fallback_aperture")
SKY_KEYS = ("enabled", "latitude", "longitude", "utc_offset", "tz_name", "north_offset",
            "year", "month", "day", "hour", "condition", "ground", "use_sun", "calibration")
LIGHT_KEYS = ("modifier", "gel1", "gel2", "power_stops", "cct", "measured_ref")


def _mat(m):
    return [list(r) for r in m]


def shot_props(pg, keys):
    return {k: getattr(pg, k) for k in keys}


def set_props(pg, values, order=None):
    for k in (order or values.keys()):
        if k in values:
            try:
                setattr(pg, k, values[k])
            except Exception as ex:
                print("LFSim shots: could not set", k, ex)


def capture(scene):
    cam = scene.camera
    d = {"camera": cam.name if cam else None}
    if cam is not None:
        d["camera_matrix"] = _mat(cam.matrix_world)
        if cam.type == 'CAMERA' and hasattr(cam.data, "lfsim"):
            d["camera_lfsim"] = shot_props(cam.data.lfsim, CAM_KEYS)
    d["exposure"] = shot_props(scene.lfsim_exp, EXP_KEYS)
    d["sky"] = shot_props(scene.lfsim_sky, SKY_KEYS)
    d["film"] = scene.lfsim_film.enabled
    d["shot_name"] = scene.lfsim_shot.name
    d["notes"] = scene.lfsim_shot.notes
    d["sheets"] = scene.lfsim_shot.sheets
    d["bracket"] = scene.lfsim_shot.bracket
    objs = []
    for ob in scene.objects:
        role = ob.get(ROLE)
        if role in {"LIGHT", "REFLECTOR", "METER", "PERSON", "PANEL"}:
            e = {"name": ob.name, "role": role, "matrix": _mat(ob.matrix_world),
                 "hide_render": ob.hide_render}
            if role == "LIGHT" and ob.type == 'LIGHT':
                e["light"] = shot_props(ob.data.lfsim, LIGHT_KEYS)
            if role == "REFLECTOR":
                e["face"] = ob.get("lfsim_face", "WHITE")
            objs.append(e)
    d["objects"] = objs
    return d


def restore(scene, d):
    from . import gear, sky
    from .colls import find
    cam = find(scene, d.get("camera") or "")
    if cam is not None:
        scene.camera = cam
        cam.matrix_world = Matrix(d["camera_matrix"])
        if "camera_lfsim" in d and hasattr(cam.data, "lfsim"):
            # body/lens first: their update callbacks overwrite other fields
            order = ["body", "lens"] + [k for k in CAM_KEYS if k not in ("body", "lens")]
            set_props(cam.data.lfsim, d["camera_lfsim"], order)
    order = ["film"] + [k for k in EXP_KEYS if k != "film"]
    set_props(scene.lfsim_exp, d.get("exposure", {}), order)
    order = ["location"] + [k for k in SKY_KEYS if k != "location"]
    set_props(scene.lfsim_sky, d.get("sky", {}), order)
    for e in d.get("objects", []):
        ob = find(scene, e["name"])
        if ob is None:
            continue
        ob.matrix_world = Matrix(e["matrix"])
        ob.hide_render = e.get("hide_render", False)
        if "light" in e and ob.type == 'LIGHT':
            vals = e["light"]
            if vals.get("modifier") != ob.data.lfsim.modifier:
                ob.data.lfsim.modifier = vals["modifier"]
            set_props(ob.data.lfsim, {k: v for k, v in vals.items() if k != "modifier"})
        if "face" in e and e["face"] != ob.get("lfsim_face"):
            ob.data.materials.clear()
            ob.data.materials.append(gear.reflector_material(e["face"]))
            ob["lfsim_face"] = e["face"]
    scene.lfsim_film.enabled = d.get("film", False)
    from . import meter
    bpy.context.view_layer.update()
    meter.sync_person_meters(scene)
    scene.lfsim_shot.name = d.get("shot_name", scene.lfsim_shot.name)
    scene.lfsim_shot.sheets = d.get("sheets", scene.lfsim_shot.sheets)
    scene.lfsim_shot.bracket = d.get("bracket", scene.lfsim_shot.bracket)
    scene.lfsim_shot.notes = d.get("notes", "")
    sky.apply(scene)
    refresh.exposure(scene)


class LFSimShot(bpy.types.PropertyGroup):
    name: StringProperty(name="名称", default="镜头")
    data: StringProperty()


class LFSIM_OT_shot_add(bpy.types.Operator):
    bl_idname = "lfsim.shot_add"
    bl_label = "保存为新镜头"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        it = scene.lfsim_shots.add()
        it.name = scene.lfsim_shot.name or "镜头 %d" % len(scene.lfsim_shots)
        it.data = json.dumps(capture(scene), ensure_ascii=False)
        scene.lfsim_shot_index = len(scene.lfsim_shots) - 1
        return {'FINISHED'}


class LFSIM_OT_shot_update(bpy.types.Operator):
    bl_idname = "lfsim.shot_update"
    bl_label = "更新所选镜头"
    bl_description = "Overwrite the selected shot with the current set-up"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        i = scene.lfsim_shot_index
        if not (0 <= i < len(scene.lfsim_shots)):
            return {'CANCELLED'}
        it = scene.lfsim_shots[i]
        scene.lfsim_shot.name = it.name
        it.data = json.dumps(capture(scene), ensure_ascii=False)
        return {'FINISHED'}


class LFSIM_OT_shot_restore(bpy.types.Operator):
    bl_idname = "lfsim.shot_restore"
    bl_label = "切换到所选镜头"
    bl_options = {'REGISTER', 'UNDO'}

    index: IntProperty(default=-1, options={'SKIP_SAVE'})

    def execute(self, context):
        scene = context.scene
        i = self.index if self.index >= 0 else scene.lfsim_shot_index
        if not (0 <= i < len(scene.lfsim_shots)):
            return {'CANCELLED'}
        restore(scene, json.loads(scene.lfsim_shots[i].data))
        scene.lfsim_shot.name = scene.lfsim_shots[i].name
        return {'FINISHED'}


class LFSIM_OT_shot_remove(bpy.types.Operator):
    bl_idname = "lfsim.shot_remove"
    bl_label = "删除所选镜头"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        i = scene.lfsim_shot_index
        if 0 <= i < len(scene.lfsim_shots):
            scene.lfsim_shots.remove(i)
            scene.lfsim_shot_index = max(0, i - 1)
        return {'FINISHED'}


def schedule_entry(scene, name):
    from . import exposure
    sk = scene.lfsim_sky
    es = scene.lfsim_exp
    n, _bf = exposure.aperture(scene)
    ev = None
    if sk.enabled:
        ev = sun.sun_events(sk.latitude, sk.longitude, sun.current_datetime(sk).date(), sun.utc_offset(sk))
    return {"name": name, "scene": scene.name, "lat": sk.latitude, "lon": sk.longitude,
            "bh_start": ev["bh_start"][1] if ev else None,
            "date": "%04d-%02d-%02d" % (sk.year, sk.month, sk.day) if sk.enabled else "",
            "hour": sk.hour if sk.enabled else None,
            "cond": dict((k, v) for k, v, _d in sun.CONDITIONS).get(sk.condition, "") if sk.enabled else "",
            "exp": "%s %s" % (units.fstop_str(n), units.shutter_str(expocalc.shutter_seconds(es))),
            "sheets": scene.lfsim_shot.sheets,
            "sunset": ev["sunrise"][1] if ev else None, "bh_end": ev["bh_end"][1] if ev else None}


classes = (
    LFSimShot,
    LFSIM_OT_shot_add,
    LFSIM_OT_shot_update,
    LFSIM_OT_shot_restore,
    LFSIM_OT_shot_remove,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.lfsim_shots = CollectionProperty(type=LFSimShot)
    bpy.types.Scene.lfsim_shot_index = IntProperty(default=0)


def unregister():
    del bpy.types.Scene.lfsim_shot_index
    del bpy.types.Scene.lfsim_shots
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
