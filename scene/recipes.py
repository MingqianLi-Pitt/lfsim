# SPDX-License-Identifier: GPL-3.0-or-later
"""Saved sites, lighting recipes and people from the library, applied to the scene."""
from . import camera
from .library import all_recipes, lib_dir, load, save
import bpy
from bpy.props import EnumProperty, StringProperty
from .colls import ROLE, active as _colls_active, selected as _colls_selected
import json
import math
import os
from .. import i18n


def save_site(scene, name):
    from . import site
    li = scene.lfsim_loc
    sk = scene.lfsim_sky
    entry = {"lat": sk.latitude, "lon": sk.longitude, "utc_offset": sk.utc_offset, "tz_name": sk.tz_name,
             "north_offset": sk.north_offset, "ground": sk.ground}
    for k in ("address", "access", "power", "best_time", "notes"):
        entry[k] = getattr(li, k)
    entry["photos"] = [p.path for p in li.photos]
    c = site.load_cache(scene)
    if c is not None:
        fn = os.path.join(lib_dir(), "site_%s.json" % "".join(ch for ch in name if ch.isalnum() or ch in "_-"))
        with open(fn, "w", encoding="utf-8") as fh:
            json.dump(c, fh)
        entry["osm_file"] = fn
    load()["sites"][name] = entry
    save()


def apply_site(scene, name):
    from . import site
    e = load()["sites"][name]
    sk = scene.lfsim_sky
    sk.latitude, sk.longitude = e["lat"], e["lon"]
    sk.utc_offset = e.get("utc_offset", sk.utc_offset)
    sk.tz_name = e.get("tz_name", "")
    sk.north_offset = e.get("north_offset", 0.0)
    if e.get("ground"):
        sk.ground = e["ground"]
    li = scene.lfsim_loc
    for k in ("address", "access", "power", "best_time", "notes"):
        if e.get(k):
            setattr(li, k, e[k])
    li.photos.clear()
    for p in e.get("photos", []):
        li.photos.add().path = p
    li.library_site = name
    built = False
    fn = e.get("osm_file")
    if fn and os.path.exists(fn):
        with open(fn, "r", encoding="utf-8") as fh:
            c = json.load(fh)
        site.save_cache(c, scene)
        scene.lfsim_site.cache = site.CACHE_TEXT
        stats, terrain = site.build_site(scene, c["osm"], c["lat"], c["lon"], c["radius"], c["elev"], 20.0,
                                         scene.lfsim_site.winter, dem=c.get("dem"))
        site.hide_placeholders(scene)
        built = True
    return built


def _rel(scene, subj, p):
    side, el, dist = camera.bearing_from_camera(scene, subj, p)
    cam = scene.camera
    c = (cam.matrix_world.translation - subj) if cam else None
    from mathutils import Vector
    if c is None:
        return 0.0, el, dist
    c.z = 0
    l = p - subj
    lh = Vector((l.x, l.y, 0))
    if c.length < 1e-6 or lh.length < 1e-6:
        return 0.0, el, dist
    az = math.degrees(c.angle(lh))
    if c.x * lh.y - c.y * lh.x < 0:
        az = -az
    # counter-clockwise from above = camera right, the same sign as gear.place()
    return az, el, dist


def capture_recipe(scene, person):
    from . import gear
    subj = gear.subject_point(bpy.context, person)
    rec = {"lights": [], "reflectors": [], "panels": []}
    for ob in gear.lfsim_lights(scene):
        if ob.hide_render:
            continue
        ls = ob.data.lfsim
        az, el, dist = _rel(scene, subj, ob.matrix_world.translation)
        rec["lights"].append({"head": ls.head, "modifier": ls.modifier, "stand": ls.stand, "gel1": ls.gel1,
                              "gel2": ls.gel2, "power_stops": ls.power_stops, "cct": ls.cct,
                              "az": az, "el": el, "dist": dist})
    for ob in gear.reflectors(scene):
        az, el, dist = _rel(scene, subj, ob.matrix_world.translation)
        rec["reflectors"].append({"reflector": ob.get("lfsim_reflector"), "face": ob.get("lfsim_face", "WHITE"),
                                  "az": az, "el": el, "dist": dist})
    for ob in scene.objects:
        if ob.get(ROLE) == "PANEL":
            az, el, dist = _rel(scene, subj, ob.matrix_world.translation)
            rec["panels"].append({"panel": ob.get("lfsim_panel"), "az": az, "el": el, "gap": dist})
    return rec


def apply_recipe(context, recipe, person):
    """Add the recipe's lights, reflectors and panels around the person."""
    made = []
    view_layer = context.view_layer

    def activate(ob):
        for o in _colls_selected(context):
            o.select_set(False)
        if ob is not None:
            ob.select_set(True)
        view_layer.objects.active = ob

    lights = []
    for L in recipe.get("lights", []):
        activate(person)
        bpy.ops.lfsim.add_light(head=L["head"], modifier=L.get("modifier", "none"), stand=L.get("stand", "stand_260"),
                                gel1=L.get("gel1", "NONE"), azimuth=L["az"], elevation=L["el"], distance=L["dist"],
                                power_stops=L.get("power_stops", 0.0), cct=L.get("cct", 5600.0))
        ob = _colls_active(context)
        if L.get("gel2", "NONE") != "NONE":
            ob.data.lfsim.gel2 = L["gel2"]
        lights.append(ob)
        made.append(ob)
    for R in recipe.get("reflectors", []):
        activate(person)
        bpy.ops.lfsim.add_reflector(reflector=R.get("reflector") or "reflector_5in1_110", face=R.get("face", "WHITE"),
                                    azimuth=R["az"], elevation=R["el"], distance=R["dist"])
        made.append(_colls_active(context))
    for P in recipe.get("panels", []):
        if "between_light" in P and P["between_light"] < len(lights):
            activate(lights[P["between_light"]])
            bpy.ops.lfsim.add_panel(panel=P["panel"], gap=P.get("gap", 0.8))
        else:
            activate(person)
            bpy.ops.lfsim.add_panel(panel=P["panel"], gap=P.get("gap", 0.8), azimuth=P.get("az", 70.0),
                                    elevation=P.get("el", 0.0))
        made.append(_colls_active(context))
    activate(person)
    return made


def _recipe_items(self, context):
    return [(k, k, v.get("note", "")) for k, v in all_recipes().items()] or [("NONE", "（空）", "")]


def _site_items(self, context):
    return [(k, k, v.get("notes", "")[:80]) for k, v in load()["sites"].items()] or [("NONE", "（还没有保存地点）", "")]


def _people_items(self, context):
    return [(k, "%s · %.2f m" % (k, v.get("height", 1.7)), "") for k, v in load()["people"].items()] \
        or [("NONE", "（还没有保存人物）", "")]


def _person(context):
    ob = _colls_active(context)
    while ob is not None and ob.get(ROLE) != "PERSON":
        ob = ob.parent
    return ob


class LFSIM_OT_lib_save_site(bpy.types.Operator):
    bl_idname = "lfsim.lib_save_site"
    bl_label = "存入地点库"
    bl_description = "Save this location (coordinates, scouting notes, downloaded site model) for future projects"

    name: StringProperty(name="地点名")

    def invoke(self, context, event):
        self.name = context.scene.lfsim_loc.library_site or context.scene.name
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        save_site(context.scene, self.name)
        context.scene.lfsim_loc.library_site = self.name
        i18n.report(self, {'INFO'}, "地点「%s」已存入地点库" % self.name)
        return {'FINISHED'}


class LFSIM_OT_lib_load_site(bpy.types.Operator):
    bl_idname = "lfsim.lib_load_site"
    bl_label = "从地点库调用"
    bl_description = "Use a saved location in this scene: coordinates, notes and the site model (no download)"
    bl_options = {'REGISTER', 'UNDO'}

    site: EnumProperty(name="地点", items=_site_items)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        if self.site == "NONE":
            return {'CANCELLED'}
        built = apply_site(context.scene, self.site)
        i18n.report(self, {'INFO'}, "已调用「%s」%s" % (self.site, "，场地模型已重建" if built else ""))
        return {'FINISHED'}


class LFSIM_OT_lib_save_recipe(bpy.types.Operator):
    bl_idname = "lfsim.lib_save_recipe"
    bl_label = "存为布光配方"
    bl_description = ("Save the lights, reflectors and silks of this scene relative to the selected person "
                      "and the camera, to reuse anywhere")

    name: StringProperty(name="配方名", default="我的布光")
    note: StringProperty(name="说明")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        person = _person(context)
        if person is None:
            i18n.report(self, {'ERROR'}, "先选中被摄人物")
            return {'CANCELLED'}
        rec = capture_recipe(context.scene, person)
        rec["note"] = self.note
        load()["recipes"][self.name] = rec
        save()
        i18n.report(self, {'INFO'}, "配方「%s」：%d 盏灯、%d 块反光板、%d 块控光" % (
            self.name, len(rec["lights"]), len(rec["reflectors"]), len(rec["panels"])))
        return {'FINISHED'}


class LFSIM_OT_lib_apply_recipe(bpy.types.Operator):
    bl_idname = "lfsim.lib_apply_recipe"
    bl_label = "套用布光配方"
    bl_description = "Add a saved lighting set-up around the selected person (relative to the camera)"
    bl_options = {'REGISTER', 'UNDO'}

    recipe: EnumProperty(name="配方", items=_recipe_items)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=360)

    def execute(self, context):
        person = _person(context)
        if person is None:
            i18n.report(self, {'ERROR'}, "先选中被摄人物")
            return {'CANCELLED'}
        rec = all_recipes().get(self.recipe)
        if rec is None:
            return {'CANCELLED'}
        made = apply_recipe(context, rec, person)
        i18n.report(self, {'INFO'}, "已套用「%s」(%d 件)。%s" % (self.recipe, len(made), rec.get("note", "")))
        return {'FINISHED'}


class LFSIM_OT_lib_save_person(bpy.types.Operator):
    bl_idname = "lfsim.lib_save_person"
    bl_label = "存入人物库"
    bl_description = "Remember this person's name and height for future projects"

    def execute(self, context):
        p = _person(context)
        if p is None:
            i18n.report(self, {'ERROR'}, "先选中人物")
            return {'CANCELLED'}
        load()["people"][p.name] = {"height": float(p.get("lfsim_height", 1.7))}
        save()
        i18n.report(self, {'INFO'}, "%s · %.2f m 已存入人物库" % (p.name, p.get("lfsim_height", 1.7)))
        return {'FINISHED'}


class LFSIM_OT_lib_add_person(bpy.types.Operator):
    bl_idname = "lfsim.lib_add_person"
    bl_label = "从人物库添加"
    bl_description = "Add a saved person (real height) at the 3D cursor, facing the camera"
    bl_options = {'REGISTER', 'UNDO'}

    person: EnumProperty(name="人物", items=_people_items)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        if self.person == "NONE":
            return {'CANCELLED'}
        h = load()["people"][self.person].get("height", 1.7)
        return bpy.ops.lfsim.add_person(name=self.person, height=h)


classes = (
    LFSIM_OT_lib_save_site,
    LFSIM_OT_lib_load_site,
    LFSIM_OT_lib_save_recipe,
    LFSIM_OT_lib_apply_recipe,
    LFSIM_OT_lib_save_person,
    LFSIM_OT_lib_add_person,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
