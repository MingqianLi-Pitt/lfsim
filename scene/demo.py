# SPDX-License-Identifier: GPL-3.0-or-later
"""Demo scene: the Palace of Fine Arts, San Francisco.

Opens a new file with a site, a simplified rotunda, a person, a fill light,
a reflector and two saved shots (golden hour, blue hour). The site comes from
data bundled in data/demo/ when present (works offline); otherwise it is
downloaded once with the normal site import, and the rest of the scene is
built when the download finishes.
"""

import gzip
import json
import math
import os

import bmesh
import bpy
from .. import paths
from mathutils import Vector

from .. import i18n
from ..core import sun
from .colls import ROLE

DATA = paths.data("demo", "palace_site.json.gz")

DEMO = {
    "title": "示例 · 旧金山艺术宫",
    "place": "旧金山艺术宫 (示例)",
    "lat": 37.80286, "lon": -122.44836,
    "tz": "America/Los_Angeles",
    "radius": 250.0,
    "date": (2027, 10, 15),
    "rotunda_names": ("rotunda", "palace of fine arts"),
    "rotunda_height": 49.0,          # estimated from public sources
    "person_az": 160.0,              # direction from the rotunda to the person, degrees from north
    "person_dist": 20.0,
    "camera_dist": 8.0,              # beyond the person, looking back at her with the rotunda behind
}


# ---------------------------------------------------------------------------
# Rotunda (approximate: OSM only has its outline)
# ---------------------------------------------------------------------------

def find_rotunda(scene):
    best = None
    for ob in scene.objects:
        if ob.get(ROLE) != "SITE_BUILDING":
            continue
        n = ob.name.lower()
        if any(k in n for k in DEMO["rotunda_names"]):
            if best is None or ob.get("lfsim_height", 0) > best.get("lfsim_height", 0):
                best = ob
    return best


def build_rotunda(scene, center, radius, ground):
    """Eight piers, a ring beam, a drum and a dome. Marked as approximate."""
    from .colls import scene_coll
    coll = scene_coll(scene, "示例 · 圆顶 (近似)")
    h = DEMO["rotunda_height"]
    pier_h, drum_h = 0.45 * h, 0.12 * h
    bm = bmesh.new()
    for k in range(8):
        a = 2 * math.pi * k / 8
        m = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        bmesh.ops.scale(bm, vec=(2.4, 2.4, pier_h), verts=m)
        bmesh.ops.translate(bm, vec=(radius * math.cos(a), radius * math.sin(a), pier_h / 2), verts=m)
    ring = bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=radius + 1.5, radius2=radius + 1.5,
                                 depth=drum_h)["verts"]
    bmesh.ops.translate(bm, vec=(0, 0, pier_h + drum_h / 2), verts=ring)
    dome = list(bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=radius + 1.0)["verts"])
    bmesh.ops.delete(bm, geom=[v for v in dome if v.co.z < -1e-4], context='VERTS')
    k = (h - pier_h - drum_h) / (radius + 1.0)
    for v in dome:
        if v.is_valid:
            v.co.z = v.co.z * k + pier_h + drum_h
    me = bpy.data.meshes.new("lfsim_rotunda")
    bm.to_mesh(me)
    bm.free()
    mat = bpy.data.materials.get("LFSim 灰泥") or bpy.data.materials.new("LFSim 灰泥")
    mat.diffuse_color = (0.62, 0.52, 0.42, 1.0)
    me.materials.append(mat)
    ob = bpy.data.objects.new("圆顶 (近似模型)", me)
    ob[ROLE] = "SET"
    ob.location = (center.x, center.y, ground)
    coll.objects.link(ob)
    return ob


# ---------------------------------------------------------------------------
# Building the scene
# ---------------------------------------------------------------------------

def _ground(scene, x, y):
    from . import gravity
    g = gravity.ground_z(scene, bpy.context.evaluated_depsgraph_get(), x, y, 1.0e4, set())
    return 0.0 if g is None else g


def _dir(az):
    a = math.radians(az)
    return Vector((math.sin(a), math.cos(a), 0.0))


def finish(scene):
    """Everything after the site exists: rotunda, positions, light, shots."""
    bpy.context.view_layer.update()
    rot = find_rotunda(scene)
    if rot is not None:
        bb = [rot.matrix_world @ Vector(c) for c in rot.bound_box]
        center = sum(bb, Vector()) / 8.0
        radius = max(6.0, 0.4 * min(max(v.x for v in bb) - min(v.x for v in bb),
                                    max(v.y for v in bb) - min(v.y for v in bb)))
        rot.hide_render = rot.hide_viewport = True
    else:
        center, radius = Vector((0.0, 0.0, 0.0)), 10.0
    build_rotunda(scene, center, radius, _ground(scene, center.x, center.y))
    person = next((o for o in scene.objects if o.get(ROLE) == "PERSON"), None)
    d = _dir(DEMO["person_az"])
    p = center + d * DEMO["person_dist"]
    p.z = _ground(scene, p.x, p.y)
    c = p + d * DEMO["camera_dist"]
    if person is not None:
        person.location = p
        person.rotation_euler = (0.0, 0.0, math.atan2(-(c - p).x, (c - p).y))
    cam = scene.camera
    if cam is not None:
        cam.location = (c.x, c.y, _ground(scene, c.x, c.y) + 1.4)
    bpy.context.view_layer.update()
    for o in scene.objects:
        o.select_set(False)
    if person is not None:
        person.select_set(True)
        bpy.context.view_layer.objects.active = person
        for op in (bpy.ops.lfsim.aim_level, bpy.ops.lfsim.focus_selected):
            try:
                op()
            except Exception as ex:
                print("LFSim demo:", ex)
        try:
            from . import meter
            meter.sync_person_meters(scene)
        except Exception as ex:
            print("LFSim demo meter:", ex)
    s = scene.lfsim_sky
    s.condition = "CLEAR"
    ev = sun.sun_events(s.latitude, s.longitude, sun.current_datetime(s).date(), sun.utc_offset(s))
    golden, blue = ev["golden_end"][1] - 0.4, ev["bh_start"][1] + 0.1
    s.hour = golden
    try:
        bpy.ops.lfsim.add_light(head="cob_300", modifier="softbox_60x90", stand="stand_260",
                                azimuth=-40.0, elevation=20.0, distance=2.0, power_stops=-3.0, cct=5600.0)
        bpy.ops.lfsim.add_reflector(reflector="reflector_5in1_110", face="WHITE",
                                    azimuth=55.0, elevation=-10.0, distance=1.0)
    except Exception as ex:
        print("LFSim demo light:", ex)
    sh = scene.lfsim_shot
    sh.name, sh.notes, sh.sheets = "金色时段 · 半身", "太阳在她身后偏左，柔光箱从相机左边补脸，白色反光板补右脸", 2
    bpy.ops.lfsim.shot_add()
    s.hour = blue
    for ob in scene.objects:
        if ob.type == 'LIGHT' and getattr(ob.data, "lfsim", None) and ob.data.lfsim.head:
            ob.data.lfsim.power_stops = -1.0
            ob.data.lfsim.gel1 = "CTO_HALF"
    sh.name, sh.notes, sh.sheets = "蓝调 · 补光", "天空比人亮约一档；灯加半档 CTO，和路灯颜色接近", 2
    bpy.ops.lfsim.shot_add()
    scene.lfsim_shot_index = 0
    try:
        bpy.ops.lfsim.shot_restore()
    except Exception as ex:
        print("LFSim demo restore:", ex)
    scene["lfsim_demo"] = True
    return True


def build(scene):
    """Start the demo in the current (new) scene."""
    from . import site
    r = bpy.ops.lfsim.new_project(
        title=DEMO["title"], location="EMPTY", loc_name=DEMO["place"], body="GENERIC_45", lens="GEN_150",
        film="PORTRA400", person="模特 A", height=1.68, year=DEMO["date"][0], month=DEMO["date"][1],
        day=DEMO["date"][2], hour=16.0)
    if 'FINISHED' not in r:
        return False
    st = scene.lfsim_site
    st.latitude, st.longitude, st.radius = DEMO["lat"], DEMO["lon"], DEMO["radius"]
    st.found = DEMO["place"]
    s = scene.lfsim_sky
    s.latitude, s.longitude, s.tz_name = DEMO["lat"], DEMO["lon"], DEMO["tz"]
    if os.path.exists(DATA):
        with gzip.open(DATA, "rt", encoding="utf-8") as fh:
            c = json.load(fh)
        site.save_cache(c, scene)
        st.cache = site.CACHE_TEXT
        site.build_downloaded(scene, c["lat"], c["lon"], c["radius"], st.winter, c["osm"], c.get("elev"),
                              c.get("dem"))
        return finish(scene)
    # no bundled data: download once, then finish
    site.AFTER_BUILD.append(lambda sc: finish(sc) if sc.get("lfsim_demo") is None else None)
    try:
        bpy.ops.lfsim.import_site('INVOKE_DEFAULT')
    except Exception as ex:
        print("LFSim demo download:", ex)
        site.AFTER_BUILD.clear()
        return finish(scene)
    return True


def _build_later():
    try:
        win = bpy.context.window_manager.windows[0]
        with bpy.context.temp_override(window=win):
            build(bpy.context.scene)
    except Exception as ex:
        print("LFSim demo:", ex)
    return None


class LFSIM_OT_open_demo(bpy.types.Operator):
    """Open the demo in a new file: the Palace of Fine Arts, San Francisco, with a person, a light and two shots"""
    bl_idname = "lfsim.open_demo"
    bl_label = "打开示例"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(
            self, event, title=i18n.tr("打开示例"), message=i18n.tr("会新建一个文件。当前文件没保存的改动会丢掉，先保存。"),
            confirm_text=i18n.tr("打开示例"))

    def execute(self, context):
        bpy.ops.wm.read_homefile(app_template="")
        if bpy.app.background:
            build(bpy.context.scene)
        else:
            bpy.app.timers.register(_build_later, first_interval=0.2)
        return {'FINISHED'}


classes = (
    LFSIM_OT_open_demo,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
