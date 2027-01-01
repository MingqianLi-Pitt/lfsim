# SPDX-License-Identifier: GPL-3.0-or-later
"""Lighting-setup picture (布光图): the set seen from a separate observer camera with
every light, modifier, stand and the view camera on its tripod visible, so the crew
can see where things go. Nothing of the scene is changed afterwards.

- The observer frames the people, lights, camera and stands with a margin, tries
  several directions and takes the one where the fewest things are hidden.
- What still blocks the view (a column, a ceiling, a building across the street)
  is made invisible to the observer only: shadows and reflections stay.
- The view camera gets a simple 4×5 body and a tripod whose legs stand on the
  ground under each foot. Stand and tripod feet are checked for hanging over an
  edge or going into a wall or the ground.
- Writes a PNG without labels and a JSON with positions, heights, distances and
  warnings. Camera, visibility, output path, render settings and the meter cache
  are restored even if the render fails."""

import json
import math
import os
import time

import bpy
from ..scene.colls import face_point as _face_point
from mathutils import Matrix, Vector

from ..scene.colls import ROLE
from ..scene.renderstate import save_image_format, set_image_format, restore_image_format

GEAR_ROLES = {"LIGHT", "PROXY", "STAND", "STAND_BASE", "REFLECTOR", "PANEL", "METER", "HAZE", "SUN"}
TEMP = "lfsim_setup_temp"
LENS_MM = 24.0          # observer: wide, 36 mm sensor
ASPECT = 1.5


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _person_parts(scene):
    out = set()
    for o in scene.objects:
        if o.get(ROLE) == "PERSON":
            out.add(o)
            out.update(o.children_recursive)
    return out


def _face(p):
    return _face_point(p)


def _vl(scene):
    """This scene's view layer (in a timer there may be no window, and the context's scene is
    then another location)."""
    ctx = bpy.context
    if ctx.scene == scene and ctx.view_layer is not None:
        return ctx.view_layer
    return scene.view_layers[0]


def _dg(scene):
    return _vl(scene).depsgraph


def _ground(scene, x, y, top, skip):
    from ..scene import gravity
    return gravity.ground_z(scene, _dg(scene), x, y, top, skip)


def _temp_mesh(name, verts, faces, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob[TEMP] = 1
    return ob


def _box(cx, cy, cz, sx, sy, sz, base=0):
    v = [(cx + dx * sx / 2, cy + dy * sy / 2, cz + dz * sz / 2)
         for dx in (-1, 1) for dy in (-1, 1) for dz in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return v, [tuple(i + base for i in q) for q in f]


def _material():
    m = bpy.data.materials.get("LFSim 布光图机位")
    if m is None:
        m = bpy.data.materials.new("LFSim 布光图机位")
        m.use_nodes = True
        b = next(n for n in m.node_tree.nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled')
        b.inputs["Base Color"].default_value = (0.25, 0.25, 0.27, 1.0)
        b.inputs["Roughness"].default_value = 0.5
    return m


def _camera_rig(scene, cam, skip):
    """A 4×5 body (rear and front standards, bellows, lens) and a tripod, as two temp objects.
    Returns (objects, tripod feet in world space)."""
    mat = _material()
    M = cam.matrix_world
    verts, faces = [], []
    for spec in ((0, 0, 0.10, 0.20, 0.22, 0.03),      # rear standard / ground glass
                 (0, 0, -0.07, 0.16, 0.16, 0.025),    # front standard
                 (0, -0.13, 0.01, 0.20, 0.03, 0.25)):  # bed
        v, f = _box(*spec, base=len(verts))
        verts += v
        faces += f
    # bellows: a tapered box between the standards
    b = len(verts)
    for z, h in ((0.085, 0.09), (-0.055, 0.07)):
        verts += [(-h, -h, z), (h, -h, z), (h, h, z), (-h, h, z)]
    faces += [(b, b + 1, b + 5, b + 4), (b + 1, b + 2, b + 6, b + 5), (b + 2, b + 3, b + 7, b + 6), (b + 3, b, b + 4, b + 7)]
    # lens: an octagonal tube in front
    b = len(verts)
    for z in (-0.08, -0.16):
        verts += [(0.045 * math.cos(2 * math.pi * i / 8), 0.045 * math.sin(2 * math.pi * i / 8), z) for i in range(8)]
    faces += [(b + i, b + (i + 1) % 8, b + 8 + (i + 1) % 8, b + 8 + i) for i in range(8)]
    body = _temp_mesh("布光图 · 机身", [tuple(M @ Vector(p)) for p in verts], faces, mat)
    # tripod: head under the camera, three legs to the ground under each foot
    head = M.translation - Vector((0, 0, 0.17))
    fwd = M.to_quaternion() @ Vector((0, 0, -1))
    fwd.z = 0
    base_a = math.atan2(fwd.y, fwd.x) if fwd.length > 1e-6 else 0.0
    g0 = _ground(scene, head.x, head.y, head.z, skip)
    h = head.z - (g0 if g0 is not None else head.z - 1.2)
    spread = max(0.25, 0.38 * h)
    lv, lf, feet = [], [], []
    for k in range(3):
        a = base_a + math.pi + 2 * math.pi * k / 3           # one leg toward the back
        fx, fy = head.x + spread * math.cos(a), head.y + spread * math.sin(a)
        g = _ground(scene, fx, fy, head.z, skip)
        foot = Vector((fx, fy, g if g is not None else head.z - h))
        feet.append(foot)
        d = (foot - head).normalized()
        side = d.cross(Vector((0, 0, 1)))
        side = (side.normalized() if side.length > 1e-6 else Vector((1, 0, 0))) * 0.012
        bb = len(lv)
        lv += [tuple(head - side), tuple(head + side), tuple(foot + side), tuple(foot - side)]
        lf.append((bb, bb + 1, bb + 2, bb + 3))
    v, f = _box(head.x, head.y, head.z + 0.04, 0.09, 0.09, 0.08, base=len(lv))
    lv += v
    lf += f
    tripod = _temp_mesh("布光图 · 三脚架", lv, lf, mat)
    for o in (body, tripod):
        scene.collection.objects.link(o)
    return [body, tripod], feet


def _stand_feet(scene):
    feet = []
    for o in scene.objects:
        if o.get(ROLE) == "STAND_BASE":
            mw = o.matrix_world
            for v in o.data.vertices:
                if abs(v.co.z) < 1e-4:
                    feet.append((o.get("lfsim_owner", o.name), mw @ v.co))
    # one point per leg tip (each tip has two vertices)
    out, seen = [], []
    for owner, p in feet:
        if all((p - q).length > 0.08 for q in seen):
            seen.append(p)
            out.append((owner, p))
    return out


def check_feet(scene, named_feet, skip):
    """Warnings for feet hanging over an edge or going into something."""
    warns, done = [], set()
    dg = _dg(scene)
    for owner, p in named_feet:
        if owner in done:
            continue
        n_before = len(warns)
        g = _ground(scene, p.x, p.y, p.z + 0.6, skip)
        if g is None or p.z - g > 0.12:
            warns.append("%s：一只脚下面是空的 (%s)，可能在桥边、台阶边或墙外" % (
                owner, "下面没有地面" if g is None else "悬空 %.2f m" % (p.z - g)))
        elif g - p.z > 0.12:
            warns.append("%s：一只脚插进了地面或物体 %.2f m" % (owner, g - p.z))
        else:
            hit, loc, _n, _i, ob, _m = scene.ray_cast(dg, p + Vector((0, 0, 0.05)), Vector((0, 0, 1)), distance=0.6)
            if hit and ob not in skip and ob.get(ROLE) not in GEAR_ROLES and not ob.get(TEMP):
                warns.append("%s：一只脚紧贴或伸进「%s」(上方 %.2f m 有东西)" % (owner, ob.name, (loc - p).length))
        if len(warns) > n_before:
            done.add(owner)
    return warns


def _ground_objects(scene, pts, skip):
    """Objects the set stands on (hit straight below the points of interest): never hidden."""
    dg = _dg(scene)
    out = set()
    for p in pts:
        o = p + Vector((0, 0, 0.3))
        for _ in range(6):
            hit, loc, _n, _i, ob, _m = scene.ray_cast(dg, o, Vector((0, 0, -1)), distance=50.0)
            if not hit:
                break
            if ob in skip or ob.get(ROLE) in GEAR_ROLES or ob.get(TEMP):
                o = loc - Vector((0, 0, 0.01))
                continue
            out.add(ob)
            break
    return out


# what the cutaway may hide: plain scenery, imported buildings and trees, set pieces
# (never the ground, people, lights, meters or modifiers)
CUTTABLE = {None, "SITE_BUILDING", "SITE_TREE", "SET"}


def _foreground(scene, pos, rot, pts, keep):
    """Things between the observer and the set that fill the frame (a column next to the observer)."""
    near = min((p - pos).length for p in pts) - 0.5
    fwd = rot @ Vector((0, 0, -1))
    right = rot @ Vector((1, 0, 0))
    up = rot @ Vector((0, 1, 0))
    th = 18.0 / LENS_MM
    tv = th / ASPECT
    out = set()
    for ob in scene.objects:
        if (ob.type != 'MESH' or ob in keep or ob.get(ROLE) not in CUTTABLE or ob.get(TEMP)
                or not ob.visible_camera or ob.hide_render):
            continue
        corners = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        cen = sum(corners, Vector()) / 8.0
        q = cen - pos
        depth = q.dot(fwd)
        if depth <= 0.1 or depth > near:
            continue
        in_frame = any((c - pos).dot(fwd) > 0.1 and abs((c - pos).dot(right)) / (c - pos).dot(fwd) < th and
                       abs((c - pos).dot(up)) / (c - pos).dot(fwd) < tv for c in corners + [cen])
        if in_frame:
            out.add(ob)
    return out


def _frame(points, c, az, el):
    """Observer position and rotation looking at c from azimuth/elevation, far enough to fit all points."""
    w = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))   # from c to observer
    fwd = -w
    right = fwd.cross(Vector((0, 0, 1)))
    right = right.normalized() if right.length > 1e-6 else Vector((1, 0, 0))
    up = right.cross(fwd).normalized()
    th = 18.0 / LENS_MM * 0.88                 # tan(half fov), horizontal, with a margin
    tv = th / ASPECT
    d = 3.0
    for p in points:
        q = p - c
        depth = q.dot(fwd)
        d = max(d, abs(q.dot(right)) / th - depth, abs(q.dot(up)) / tv - depth)
    pos = c - fwd * d
    rot = Matrix((right, up, -fwd)).transposed().to_quaternion()
    return pos, rot


def _blockers(scene, pos, targets, allow):
    dg = _dg(scene)
    blocked, objs = [], set()
    for name, p, weight in targets:
        v = p - pos
        dist = v.length
        o, n_hidden = pos.copy(), 0
        while dist > 0.35 and n_hidden < 12:
            hit, loc, _n, _i, ob, _m = scene.ray_cast(dg, o, v.normalized(), distance=dist - 0.3)
            if not hit:
                break
            if ob in allow or ob.get(ROLE) in GEAR_ROLES or ob.get(TEMP):
                o = loc + v.normalized() * 0.01        # see through our own gear and people
                dist = (p - o).length
                n_hidden += 1
                continue
            blocked.append((name, weight))
            objs.add(ob)
            break
    return blocked, objs


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def render_setup(scene, view="AUTO_3Q", show_camera=True, show_stands=True, show_modifiers=True,
                 cutaway="AUTO", long_side=1600, path=None):
    """Render the lighting-setup picture of one scene. Returns a dict with the PNG and JSON paths,
    the view used, what was hidden from the observer and warnings. Restores everything."""
    from ..export import doc
    from ..scene import gear
    _vl(scene).update()          # its depsgraph may never have been evaluated (another location, no window)
    if scene.camera is None:
        raise RuntimeError("场景里没有相机")
    cam = scene.camera
    people = [o for o in scene.objects if o.get(ROLE) == "PERSON"]
    lights = gear.lfsim_lights(scene)
    parts = _person_parts(scene)
    skip = set(parts) | {o for o in scene.objects if o.get(ROLE) in GEAR_ROLES}
    r = scene.render
    saved = {
        "camera": cam, "res": (r.resolution_x, r.resolution_y, r.resolution_percentage),
        "filepath": r.filepath, "use_comp": r.use_compositing, "comp": scene.compositing_node_group,
        "samples": getattr(scene.cycles, "samples", None),
        "fmt": save_image_format(r.image_settings),
    }
    proxy_coll = gear.proxy_collection(scene)
    saved["proxy_hide"] = proxy_coll.hide_render
    vis_changed, temps, observer = [], [], None
    out = {"scene": scene.name, "warnings": [], "hidden_for_view": []}
    try:
        out["layout"] = _layout(scene, cam, people, lights)     # before the temporary tripod exists
        from ..scene.checks import physical_warnings
        out["physical_checks"] = physical_warnings(scene)
        # what has to be seen
        feet_named = _stand_feet(scene)
        if show_camera:
            temps, tripod_feet = _camera_rig(scene, cam, skip)
            feet_named += [("相机三脚架", f) for f in tripod_feet]
        proxy_coll.hide_render = False
        for o in proxy_coll.all_objects:
            role = o.get(ROLE)
            want = (role == "PROXY" and show_modifiers) or (role in {"STAND", "STAND_BASE"} and show_stands)
            if o.hide_render == want:
                vis_changed.append((o, "hide_render", o.hide_render))
                o.hide_render = not want
        _vl(scene).update()
        out["warnings"] += check_feet(scene, feet_named, skip | set(temps))
        pts = [cam.matrix_world.translation] + [o.matrix_world.translation for o in lights]
        for p in people:
            pts += [p.matrix_world.translation, _face(p)]
        pts += [p for _n, p in feet_named]
        for o in scene.objects:
            if o.get(ROLE) in {"REFLECTOR", "PANEL"}:
                pts.append(o.matrix_world.translation)
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        c = (lo + hi) / 2
        targets = [("相机", cam.matrix_world.translation, 2)] + [(p.name, _face(p), 5) for p in people] + \
                  [(o.name.split(" · ")[0], o.matrix_world.translation, 1) for o in lights]
        subj = _face(people[0]) if people else c
        to_cam = cam.matrix_world.translation - subj
        base = math.atan2(to_cam.y, to_cam.x)
        views = {"FRONT": [0.0], "SIDE_L": [90.0], "SIDE_R": [-90.0], "BACK": [180.0], "TOP": [0.0]}
        offs = views.get(view, [60.0, -60.0, 100.0, -100.0, 140.0, -140.0, 25.0, -25.0, 180.0])
        elev = math.radians(80.0 if view == "TOP" else 35.0)
        best = None
        for off in offs:
            for el in ((elev,) if view != "AUTO_3Q" else (elev, math.radians(55.0))):
                pos, rot = _frame(pts, c, base + math.radians(off), el)
                blocked, objs = _blockers(scene, pos, targets, parts)
                score = sum(w for _n, w in blocked) + (0.2 if el > elev else 0.0) + abs(off) / 1000.0
                if best is None or score < best[0]:
                    best = (score, pos, rot, blocked, objs, off, el)
        _score, pos, rot, blocked, objs, off, el = best
        if cutaway == "AUTO":
            objs = set(objs) | _foreground(scene, pos, rot, pts, _ground_objects(scene, pts, skip) | skip)
        if cutaway == "AUTO" and objs:
            for ob in sorted(objs, key=lambda o: o.name):
                vis_changed.append((ob, "visible_camera", ob.visible_camera))
                ob.visible_camera = False
                out["hidden_for_view"].append(ob.name)
        elif blocked:
            out["warnings"].append("观察视角被挡住：" + "、".join(n for n, _w in blocked))
        cd = bpy.data.cameras.new("布光图 · 观察相机")
        cd.lens = LENS_MM
        cd.sensor_width = 36.0
        cd.clip_end = 5000.0
        observer = bpy.data.objects.new("布光图 · 观察相机", cd)
        observer[TEMP] = 1
        scene.collection.objects.link(observer)
        observer.location = pos
        observer.rotation_mode = 'QUATERNION'
        observer.rotation_quaternion = rot
        # render
        scene.camera = observer
        r.resolution_x = int(long_side)
        r.resolution_y = int(round(long_side / ASPECT))
        r.resolution_percentage = 100
        r.use_compositing = False
        if saved["samples"] is not None:
            scene.cycles.samples = min(saved["samples"], 128)
        folder = os.path.join(doc.output_dir(), "setup")
        os.makedirs(folder, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        png = path or os.path.join(folder, "%s_布光图_%s.png" % (_safe(scene.name), stamp))
        r.filepath = png
        set_image_format(r.image_settings, 'PNG', '8')    # the user's output may be a video or EXR
        bpy.ops.render.render(write_still=True, scene=scene.name)
        out.update(png=png, view={"direction_deg": round(off, 1), "elevation_deg": round(math.degrees(el), 1),
                                  "observer": [round(x, 2) for x in pos]})
        js = os.path.splitext(png)[0] + ".json"
        with open(js, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)
        out["json"] = js
        return out
    finally:
        for ob, attr, v in reversed(vis_changed):
            try:
                setattr(ob, attr, v)
            except ReferenceError:
                pass
        proxy_coll.hide_render = saved["proxy_hide"]
        scene.camera = saved["camera"]
        r.resolution_x, r.resolution_y, r.resolution_percentage = saved["res"]
        r.filepath = saved["filepath"]
        restore_image_format(r.image_settings, saved["fmt"])
        r.use_compositing = saved["use_comp"]
        if scene.compositing_node_group != saved["comp"]:
            scene.compositing_node_group = saved["comp"]
        if saved["samples"] is not None:
            scene.cycles.samples = saved["samples"]
        for o in temps + ([observer] if observer else []):
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if data is not None and data.users == 0:
                (bpy.data.cameras if isinstance(data, bpy.types.Camera) else bpy.data.meshes).remove(data)


def _safe(s):
    return "".join(ch if ch.isalnum() or ch in "._- " else "_" for ch in s)


def _layout(scene, cam, people, lights):
    """Positions and distances for the crew (metres; heights above the ground below)."""
    from ..scene import gravity, gear
    subj = people[0] if people else None
    sp = _face(subj) if subj else None

    def hag(o):
        try:
            return round(gravity.height_above_ground(scene, o, _dg(scene)), 2)
        except Exception:
            return None

    def rel(o):
        if sp is None:
            return {}
        v = o.matrix_world.translation - sp
        to_cam = cam.matrix_world.translation - sp
        a = math.degrees(math.atan2(v.y, v.x) - math.atan2(to_cam.y, to_cam.x))
        a = (a + 180.0) % 360.0 - 180.0
        flat = math.hypot(v.x, v.y)
        return {"distance_to_face_m": round(v.length, 2), "azimuth_from_camera_deg": round(-a, 0),
                "elevation_deg": round(math.degrees(math.atan2(v.z, flat)), 0)}

    s = getattr(cam.data, "lfsim", None)
    out = {"camera": dict({"lens_mm": round(s.focal_length) if s else None, "height_m": hag(cam)}, **rel(cam)),
           "people": [{"name": p.name, "xy": [round(p.location.x, 2), round(p.location.y, 2)]} for p in people],
           "lights": []}
    for o in lights:
        ls = o.data.lfsim
        out["lights"].append(dict({"name": o.name.split(" · ")[0], "preset": ls.head, "modifier": ls.modifier,
                                   "stand": ls.stand, "height_m": hag(o), "output": gear.light_summary(o.data, scene)},
                                  **rel(o)))
    return out


def render_setups(scenes=None, shots=None, **kw):
    """Several scenes (locations) and, in each, several saved shots. Restores the active scene and
    each scene's current setup afterwards."""
    from ..scene import shots as S
    win = bpy.context.window
    active = bpy.context.scene
    results = []
    todo = [bpy.data.scenes[n] for n in scenes] if scenes else [active]
    try:
        for sc in todo:
            if win is not None:
                win.scene = sc
            if not shots:
                results.append(render_setup(sc, **kw))
                continue
            current = S.capture(sc)
            try:
                for name in shots:
                    shot = next((x for x in sc.lfsim_shots if x.name == name), None)
                    if shot is None:
                        results.append({"scene": sc.name, "shot": name, "error": "没有这个镜头"})
                        continue
                    S.restore(sc, json.loads(shot.data))
                    _vl(sc).update()
                    res = render_setup(sc, **kw)
                    res["shot"] = name
                    results.append(res)
            finally:
                S.restore(sc, current)
    finally:
        if win is not None:
            win.scene = active
    return results


class LFSIM_OT_render_setup(bpy.types.Operator):
    """Render a lighting-setup picture: the set seen from outside with lights, stands and the camera on its tripod"""
    bl_idname = "lfsim.render_setup"
    bl_label = "出一张布光图"

    view: bpy.props.EnumProperty(name="视角", items=(
        ('AUTO_3Q', "自动 (斜上方、少遮挡)", ""), ('FRONT', "从相机方向", ""), ('SIDE_L', "左侧", ""),
        ('SIDE_R', "右侧", ""), ('BACK', "从人背后", ""), ('TOP', "俯视", "")), default='AUTO_3Q')
    cutaway: bpy.props.BoolProperty(name="挡住的建筑对观察相机隐身", default=True)

    def execute(self, context):
        from .. import i18n
        try:
            res = render_setup(context.scene, view=self.view, cutaway="AUTO" if self.cutaway else "NONE")
        except Exception as ex:
            i18n.report(self, {'ERROR'}, "布光图失败：%s" % ex)
            return {'CANCELLED'}
        old = bpy.data.images.get("LFSim 布光图")
        if old is not None and old.users == 0:
            bpy.data.images.remove(old)          # one picture, not .001 .002 … after every run
        img = bpy.data.images.load(res["png"], check_existing=False)
        img.name = "LFSim 布光图"
        msg = "布光图已保存：%s" % res["png"]
        if res["warnings"]:
            msg += "；注意：" + "；".join(res["warnings"][:3])
            i18n.report(self, {'WARNING'}, msg)
        else:
            i18n.report(self, {'INFO'}, msg)
        return {'FINISHED'}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


classes = (LFSIM_OT_render_setup,)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
