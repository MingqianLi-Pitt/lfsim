# SPDX-License-Identifier: GPL-3.0-or-later
"""Getting started and keeping your own data:
new-project wizard, environment check, my lights / modifiers / lenses,
site import from a file (when the Overpass server can't be reached), and
the user manual."""

import datetime
import json
import math
import os

import bpy
from .. import paths
from ..scene import refresh, perf, recipes

from .. import i18n

from ..scene.colls import ROLE, active as _colls_active, selected as _colls_selected

from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from mathutils import Vector

from ..core import units, optics, osm



# ---------------------------------------------------------------------------
# New project
# ---------------------------------------------------------------------------

def _loc_items(self, context):
    from ..scene import library
    items = [("LIB:" + k, "地点库 · " + k, "") for k in library.load()["sites"]]
    items.append(("SEARCH", "搜索地址 / 粘贴坐标或地图链接", "填在下面「地址或坐标」里"))
    items.append(("EMPTY", "空白地点 (平地)", ""))
    return items


def _body_items(self, context):
    return [(k, v[0], "") for k, v in optics.FORMATS.items()]


def _lens_items(self, context):
    from ..scene import library
    items = [("KEEP", "先不定 (之后在 ③ 相机里选焦段)", "")]
    items += [(k, v[0], "") for k, v in optics.LENSES.items() if k != "CUSTOM"]
    items += [("MY:" + k, "我的镜头 · " + k, "") for k in library.load().get("lenses", {})]
    return items


def _film_items(self, context):
    return [(k, v[0], "") for k, v in units.FILMS.items()]


def apply_my_lens(s, name):
    from ..scene import library
    e = library.load().get("lenses", {}).get(name)
    if not e:
        return False
    s.lens = "CUSTOM"
    s.lens_name = name
    s.focal_length = e["focal"]
    s.max_aperture = e["max_aperture"]
    s.f_number = max(s.f_number, e["max_aperture"])
    s.image_circle = e["image_circle"]
    return True


def make_lfsim_camera(context, scene, name="大画幅相机"):
    cd = bpy.data.cameras.new(name)
    co = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(co)
    scene.camera = co
    co.location = (0.0, -7.0, 1.4)
    co.rotation_euler = (math.radians(90), 0.0, 0.0)
    with context.temp_override(scene=scene, active_object=co, object=co):
        bpy.ops.lfsim.make_view_camera()
    return co


def remove_factory_defaults(scene):
    """Blender's start-up cube, lamp and camera, if still untouched: the
    1000 W lamp would light the scene and spoil every reading, the cube sits
    where the person stands."""
    gone = []
    for name, kind in (("Cube", 'MESH'), ("Light", 'LIGHT'), ("Camera", 'CAMERA')):
        o = scene.objects.get(name)
        if o is None or o.type != kind or o.get("lfsim_role") or o.children:
            continue
        if kind == 'MESH' and (len(o.data.vertices) != 8 or o.location.length > 1e-4
                               or max(o.dimensions) > 2.0001):
            continue
        if kind == 'LIGHT' and o.data.type != 'POINT':
            continue
        if kind == 'CAMERA':
            from ..scene import camera as lfcam
            if lfcam.is_lfsim(o.data):
                continue
        data = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if data is not None and data.users == 0:
            {'MESH': bpy.data.meshes, 'LIGHT': bpy.data.lights, 'CAMERA': bpy.data.cameras}[kind].remove(data)
        gone.append(name)
    return gone


class LFSIM_OT_new_project(bpy.types.Operator):
    bl_idname = "lfsim.new_project"
    bl_label = "新建项目"
    bl_description = ("Start a project in this file: brief, first location, view camera, person and meter "
                      "point, ready to fine-tune")
    bl_options = {'REGISTER', 'UNDO'}

    title: StringProperty(name="项目名", default="新项目")
    client: StringProperty(name="给谁拍")
    purpose: StringProperty(name="用途", default="")
    style: StringProperty(name="风格", default="")
    deliverables: IntProperty(name="交付张数", default=6, min=0)
    year: IntProperty(name="年", default=2026, min=2000, max=2100)
    month: IntProperty(name="月", default=1, min=1, max=12)
    day: IntProperty(name="日", default=1, min=1, max=31)
    hour: FloatProperty(name="大约几点", default=15.0, min=0.0, max=23.9)
    location: EnumProperty(name="第一个地点", items=_loc_items)
    query: StringProperty(name="地址或坐标", default="",
                          description="选「搜索地址」时用：地址、地名、「纬度, 经度」或 Google 地图链接")
    loc_name: StringProperty(name="地点名", default="")
    body: EnumProperty(name="画幅", items=_body_items)
    lens: EnumProperty(name="镜头", items=_lens_items)
    film: EnumProperty(name="胶片", items=_film_items, default=list(units.FILMS).index("PORTRA400"))
    person: StringProperty(name="被摄者", default="被摄者")
    height: FloatProperty(name="身高 (m)", default=1.68, min=0.5, max=2.3)
    sheets: IntProperty(name="胶片预算 (张)", default=12, min=0)

    def invoke(self, context, event):
        t = datetime.date.today() + datetime.timedelta(days=7)
        self.year, self.month, self.day = t.year, t.month, t.day
        from ..scene import config
        config.fill_new_project(self)
        return context.window_manager.invoke_props_dialog(self, width=420)

    def execute(self, context):
        from ..scene import project, camera as lfcam, meter
        scene = context.scene
        removed = remove_factory_defaults(scene)
        from ..scene import config
        config.apply_scene_defaults(scene)
        scene["lfsim_gpu"] = perf.setup_gpu(scene)
        project.ensure_holder()
        p = project.project()
        p.title, p.client, p.purpose, p.style = self.title, self.client, self.purpose, self.style
        p.deliverables = self.deliverables
        p.date_start = "%04d-%02d-%02d" % (self.year, self.month, self.day)
        p.budget_sheets = self.sheets
        if self.person and not any(q.name == self.person for q in p.people):
            q = p.people.add()
            q.name, q.height = self.person, self.height
        # location
        kind, _sep, key = self.location.partition(":")
        name = self.loc_name or (key if kind == "LIB" else "地点 1")
        scene.name = name
        sk = scene.lfsim_sky
        sk.year, sk.month, sk.day, sk.hour = self.year, self.month, self.day, self.hour
        sk.enabled = True
        built = False
        msg = []
        if kind == "LIB":
            built = recipes.apply_site(scene, key)
        elif kind == "SEARCH":
            st = scene.lfsim_site
            try:
                lat, lon, found = osm.geocode(self.query)
                st.latitude, st.longitude, st.found = lat, lon, found[:200]
                from ..scene import sky as _sky
                _sky.set_location(scene, lat, lon)
                if not self.loc_name:
                    scene.name = name = found.split(",")[0][:40] or "地点 1"
                r = bpy.ops.lfsim.import_site('INVOKE_DEFAULT')
                built = 'RUNNING_MODAL' in r or 'FINISHED' in r
            except Exception as ex:
                msg.append("找地点或下载失败（%s），可以在 ① 场地里重试" % ex)
        # camera
        cam = scene.camera
        if cam is None or cam.type != 'CAMERA' or not lfcam.is_lfsim(cam.data):
            cam = make_lfsim_camera(context, scene)
        s = cam.data.lfsim
        if self.body in optics.FORMATS:
            s.film_format = self.body
        if self.lens.startswith("MY:"):
            apply_my_lens(s, self.lens[3:])
        elif self.lens != "KEEP":
            s.lens = self.lens
        scene.lfsim_exp.film = self.film
        # person and meter point
        person = None
        if self.person:
            from ..scene import scenekit
            person = scenekit.add_person(scene, scenekit._coll(scene, "LFSim 人物"), self.person, self.height,
                                         "STAND", "MID", Vector((0, 0, 0)),
                                         scenekit._facing_to((0, 0, 0), cam.location))
            context.view_layer.update()
            face = person.matrix_world @ Vector(person["lfsim_face"])
            mp = meter.add_meter_point(context, location=face, name="测光点 · " + self.person)
            mp.parent = person
            mp.matrix_parent_inverse = person.matrix_world.inverted()
            for o in _colls_selected(context):
                o.select_set(False)
            person.select_set(True)
            context.view_layer.objects.active = person
            try:
                bpy.ops.lfsim.aim_level()
                bpy.ops.lfsim.focus_selected()
            except Exception:
                pass
        refresh.exposure(scene)
        scene.lfsim_shot.name = name + " · 镜头 1"
        msg.insert(0, "项目「%s」已建好：地点「%s」%s" % (self.title, name, "（场地正在后台下载，看底部状态栏）" if built else ""))
        msg.append("下一步：调相机和灯光 → 测光 → 保存镜头 → 导出拍摄方案")
        i18n.report(self, {'INFO'}, "；".join(msg))
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Environment check
# ---------------------------------------------------------------------------

def environment_report(scene):
    from ..scene import camera as lfcam, library
    out = []
    v = bpy.app.version
    out.append((v >= (4, 5, 0), "Blender %d.%d.%d%s" % (v[0], v[1], v[2], "" if v >= (4, 5, 0) else "：需要 4.5 以上")))
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        dev = prefs.compute_device_type
    except Exception:
        dev = "?"
    on_gpu = scene.cycles.device == 'GPU'
    ok = (not on_gpu) or dev == 'OPTIX'
    out.append((ok, "渲染设备：%s%s" % ("GPU · " + dev if on_gpu else "CPU",
                                    "" if ok else "：自定义相机只支持 OptiX 或 CPU，请在偏好设置里选 OptiX")))
    if not on_gpu and scene.render.engine == 'CYCLES':
        out.append((True, "CPU 渲染可以用，但慢；有 NVIDIA 显卡请用 OptiX"))
    cam = scene.camera
    if cam is not None and cam.type == 'CAMERA' and lfcam.is_lfsim(cam.data):
        has = "focal_length" in cam.data.cycles_custom.keys() if getattr(cam.data, "cycles_custom", None) else False
        out.append((has, "大画幅相机着色器%s" % ("已编译" if has else "未编译：点 ③ 相机里的刷新按钮")))
    else:
        out.append((False, "场景相机还不是大画幅相机"))
    online = getattr(bpy.app, "online_access", True)
    out.append((online, "联网%s" % ("已允许" if online else "被禁止：偏好设置 → 系统 → 网络（场地下载、天气预报要用）")))
    try:
        d = library.lib_dir()
        test = os.path.join(d, ".write_test")
        with open(test, "w") as fh:
            fh.write("x")
        os.remove(test)
        out.append((True, "资料库文件夹可写：%s" % d))
    except Exception as ex:
        out.append((False, "资料库文件夹不可写：%s" % ex))
    out.append((bool(bpy.data.filepath), "文件已保存" if bpy.data.filepath else "文件还没保存：拍摄方案会存到临时文件夹"))
    return out


class LFSIM_OT_env_check(bpy.types.Operator):
    bl_idname = "lfsim.env_check"
    bl_label = "环境检查"
    bl_description = "Check Blender version, render device, shader, network and library folder"

    def execute(self, context):
        rep = environment_report(context.scene)
        context.scene["lfsim_env"] = json.dumps(rep, ensure_ascii=False)
        bad = [t for ok, t in rep if not ok]
        i18n.report(self, {'WARNING'} if bad else {'INFO'}, "；".join(bad) if bad else "环境正常")
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# My gear
# ---------------------------------------------------------------------------

def _user_gear():
    from ..scene import gear
    p = gear.user_db_path()
    data = {"heads": {}, "modifiers": {}, "reflectors": {}, "stands": {}, "measured": {}}
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            data.update(json.load(fh))
    return p, data


def _save_user_gear(p, data):
    from ..scene import gear
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, p)
    gear.db(reload=True)


def _slug(name):
    return "my_" + "".join(c if c.isalnum() else "_" for c in name).lower()[:40]


class LFSIM_OT_light_save_preset(bpy.types.Operator):
    bl_idname = "lfsim.light_save_preset"
    bl_label = "存为我的灯"
    bl_description = "Save the selected light's values as a preset of yours (it then appears in every preset list)"

    name: StringProperty(name="名字", default="")

    def invoke(self, context, event):
        ob = context.active_object
        if ob is not None and ob.type == 'LIGHT':
            self.name = ob.data.lfsim.label
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        from ..scene import gear
        ob = context.active_object
        if ob is None or ob.type != 'LIGHT' or not ob.data.lfsim.head:
            i18n.report(self, {'ERROR'}, "先选中一盏 LFSim 灯")
            return {'CANCELLED'}
        ls = ob.data.lfsim
        name = self.name.strip() or ls.label or "我的灯"
        h = {"name": name, "kind": "flash" if ls.kind == 'FLASH' else "continuous", "cct": ls.cct,
             "beam_deg": ls.beam, "source_size_m": ls.source_size, "power_min_stops": ls.power_min, "estimate": False}
        if ls.kind == 'FLASH':
            h.update(ws=ls.ws, gn_m=ls.gn)
        else:
            h.update(watts=ls.watts, lux_1m=ls.lux_1m, lux_per_w=ls.lux_per_w, cct_min=ls.cct_min, cct_max=ls.cct_max,
                     emitter=ls.emitter.lower(), warm_output=ls.warm_output)
        if ls.emit_w > 0.0:
            h.update(emit_w=ls.emit_w, emit_h=ls.emit_h)
        p, data = _user_gear()
        key = _slug(name)
        data["heads"][key] = h
        _save_user_gear(p, data)
        gear.db(reload=True)
        gear._ENUM_CACHE.clear()
        ls["_loading"] = 1
        ls.head = key
        ls.label = name
        ls.preset = key
        del ls["_loading"]
        i18n.report(self, {'INFO'}, "已存为我的灯：" + name)
        return {'FINISHED'}


class LFSIM_OT_gear_add_head(bpy.types.Operator):
    bl_idname = "lfsim.gear_add_head"
    bl_label = "添加我的灯"
    bl_description = "Add a flash or continuous light of yours to the gear database"

    name: StringProperty(name="型号", default="我的灯")
    kind: EnumProperty(name="类型", items=(("flash", "闪光灯", ""), ("continuous", "常亮灯", "")))
    gn: FloatProperty(name="闪光指数 GN (m, ISO100)", default=60.0, min=1.0,
                      description="Use a measured or wide-zoom value; the zoomed-in GN on the box is optimistic")
    lux_1m: FloatProperty(name="1 米照度 (lux, 标准罩)", default=15000.0, min=1.0)
    cct: FloatProperty(name="色温 K", default=5600.0, min=1500, max=12000)
    cct_min: FloatProperty(name="最低色温", default=2700.0)
    cct_max: FloatProperty(name="最高色温", default=6500.0)
    power_min: FloatProperty(name="最低功率 (档)", default=-7.0, max=0.0)
    beam: FloatProperty(name="裸灯光束角 (°)", default=55.0, min=5, max=180)
    count: IntProperty(name="我有几台", default=1, min=1)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=380)

    def execute(self, context):
        p, data = _user_gear()
        h = {"name": self.name, "kind": self.kind, "cct": self.cct, "beam_deg": self.beam,
             "power_min_stops": self.power_min, "source_size_m": 0.1, "count": self.count, "estimate": False}
        if self.kind == "flash":
            h.update({"gn_m": self.gn, "gn_eff_m": self.gn})
        else:
            h.update({"lux_1m": self.lux_1m, "cct_min": self.cct_min, "cct_max": self.cct_max})
        data["heads"][_slug(self.name)] = h
        _save_user_gear(p, data)
        i18n.report(self, {'INFO'}, "已添加：%s" % self.name)
        return {'FINISHED'}


class LFSIM_OT_gear_add_modifier(bpy.types.Operator):
    bl_idname = "lfsim.gear_add_modifier"
    bl_label = "添加我的附件"
    bl_description = ("Save a softbox, deep parabolic, umbrella, reflector or grid of yours as its own preset "
                      "(starts from the selected light's modifier; built-in presets are never changed)")

    name: StringProperty(name="名字", default="我的柔光箱")
    kind: EnumProperty(name="类型", items=(("area", "面光源 (柔光箱/深抛/伞/八角)", ""),
                                         ("spot", "聚光 (反光罩/蜂巢/束光筒)", "")))
    shape: EnumProperty(name="形状", items=(("RECTANGLE", "长方形", ""), ("SQUARE", "正方形", ""),
                                          ("DISK", "圆 / 八角 / 深抛", "")))
    size_x: FloatProperty(name="宽或口径 (m)", default=0.6, min=0.05)
    size_y: FloatProperty(name="高 (m)", default=0.9, min=0.05)
    depth: FloatProperty(name="深度 (m)", default=0.4, min=0.0, max=2.0)
    inner: BoolProperty(name="内柔光布", default=True)
    outer: BoolProperty(name="外柔光布", default=True)
    grid_deg: FloatProperty(name="蜂巢角度 (°，0 = 没有)", default=0.0, min=0.0, max=90.0)
    beam: FloatProperty(name="光束角 (°)", default=40.0, min=5, max=180,
                        description="Spread of the light leaving the modifier (measure it if you can)")
    loss: FloatProperty(name="光损失 (档)", default=2.0, min=0.0, max=6.0,
                        description="How much dimmer than the bare reflector at the same distance")
    measured: BoolProperty(name="这些值是实测的", default=False,
                           description="Untick if they are guesses: LFSim then marks them as estimates")
    distance: FloatProperty(name="测光距离 (m)", default=1.0, min=0.1, max=20.0)
    source: StringProperty(name="数据来源", default="",
                           description="Where the numbers come from: your meter readings, the maker's sheet …")

    def invoke(self, context, event):
        from ..scene import gear
        ob = _colls_active(context)
        if ob is not None and ob.type == 'LIGHT' and getattr(ob.data, "lfsim", None):
            m = gear.db()["modifiers"].get(ob.data.lfsim.modifier)
            if m:
                self.name = "我的 " + m.get("name", "附件")
                self.kind = "spot" if m.get("kind") == "spot" else "area"
                if m.get("shape") in ("RECTANGLE", "SQUARE", "DISK"):
                    self.shape = m["shape"]
                self.size_x = m.get("size_x", m.get("size_m", self.size_x))
                self.size_y = m.get("size_y", self.size_x)
                self.depth = m.get("depth_m", self.depth)
                self.inner = bool(m.get("inner_diffuser", self.inner))
                self.outer = bool(m.get("outer_diffuser", self.outer))
                self.grid_deg = float(m.get("grid_deg") or 0.0)
                self.beam = m.get("beam_deg", m.get("spread_deg", self.beam))
                self.loss = m.get("loss_stops", self.loss)
        return context.window_manager.invoke_props_dialog(self, width=420)

    def execute(self, context):
        from ..scene import gear
        p, data = _user_gear()
        builtin = set(json.load(open(gear.DB_FILE, encoding="utf-8"))["modifiers"])
        key = _slug(self.name)
        n = 2
        while key in builtin:                     # never overwrite a built-in preset
            key = _slug(self.name) + "_%d" % n
            n += 1
        common = {"name": self.name, "loss_stops": self.loss, "estimate": not self.measured,
                  "source": self.source or ("实测" if self.measured else "估计"), "measured_distance_m": self.distance,
                  "inner_diffuser": self.inner, "outer_diffuser": self.outer,
                  "grid_deg": self.grid_deg or None, "depth_m": self.depth}
        if self.kind == "area":
            m = dict(common, kind="area", shape=self.shape, size_x=self.size_x,
                     size_y=self.size_x if self.shape != "RECTANGLE" else self.size_y,
                     spread_deg=self.grid_deg if self.grid_deg else self.beam,
                     proxy="dish" if self.shape == "DISK" and self.depth >= 0.3 else "box")
        else:
            m = dict(common, kind="spot", beam_deg=self.grid_deg or self.beam, proxy="cone", size_m=self.size_x)
        data["modifiers"][key] = m
        _save_user_gear(p, data)
        ob = _colls_active(context)
        if ob is not None and ob.type == 'LIGHT' and getattr(ob.data, "lfsim", None):
            ob.data.lfsim.modifier = key
        i18n.report(self, {'INFO'}, "已添加：%s" % self.name)
        return {'FINISHED'}


class LFSIM_OT_gear_save_measured(bpy.types.Operator):
    bl_idname = "lfsim.gear_save_measured"
    bl_label = "把实测值存进器材库"
    bl_description = ("Store the selected light's measured 1 m reading for this light + modifier, so every "
                      "future scene uses it")

    def execute(self, context):
        ob = _colls_active(context)
        if ob is None or ob.type != 'LIGHT' or not ob.data.lfsim.head:
            i18n.report(self, {'ERROR'}, "先选中一盏 LFSim 灯")
            return {'CANCELLED'}
        ls = ob.data.lfsim
        if ls.measured_ref <= 0:
            i18n.report(self, {'ERROR'}, "这盏灯还没填“实测 1 米读数”")
            return {'CANCELLED'}
        p, data = _user_gear()
        data.setdefault("measured", {})["%s|%s" % (ls.head, ls.modifier)] = ls.measured_ref
        _save_user_gear(p, data)
        i18n.report(self, {'INFO'}, "已存：%s + %s 1 米 = %g" % (ls.head, ls.modifier, ls.measured_ref))
        return {'FINISHED'}


class LFSIM_OT_lens_save(bpy.types.Operator):
    bl_idname = "lfsim.lens_save"
    bl_label = "存为我的镜头"
    bl_description = "Save the current focal length, maximum aperture and image circle as one of your lenses"

    name: StringProperty(name="镜头名", default="我的镜头")

    def invoke(self, context, event):
        from ..scene import camera as lfcam
        cam = context.scene.camera
        if cam is not None and lfcam.is_lfsim(cam.data):
            s = cam.data.lfsim
            self.name = s.lens_name or "%.0f mm f/%.1f" % (s.focal_length, s.max_aperture)
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        from ..scene import camera as lfcam, library
        cam = context.scene.camera
        if cam is None or not lfcam.is_lfsim(cam.data):
            return {'CANCELLED'}
        s = cam.data.lfsim
        library.load().setdefault("lenses", {})[self.name] = {
            "focal": s.focal_length, "max_aperture": s.max_aperture, "image_circle": s.image_circle}
        library.save()
        s.lens_name = self.name
        i18n.report(self, {'INFO'}, "已存为我的镜头：%s" % self.name)
        return {'FINISHED'}


def _my_lens_items(self, context):
    from ..scene import library
    return [(k, "%s (%.0f mm f/%.1f)" % (k, v["focal"], v["max_aperture"]), "")
            for k, v in library.load().get("lenses", {}).items()] or [("NONE", "（还没有）", "")]


class LFSIM_OT_lens_use(bpy.types.Operator):
    bl_idname = "lfsim.lens_use"
    bl_label = "用我的镜头"
    bl_options = {'REGISTER', 'UNDO'}

    lens: EnumProperty(name="镜头", items=_my_lens_items)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        from ..scene import camera as lfcam
        cam = context.scene.camera
        if cam is None or not lfcam.is_lfsim(cam.data) or self.lens == "NONE":
            return {'CANCELLED'}
        apply_my_lens(cam.data.lfsim, self.lens)
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Site from a file
# ---------------------------------------------------------------------------

class LFSIM_OT_copy_overpass_query(bpy.types.Operator):
    bl_idname = "lfsim.copy_overpass_query"
    bl_label = "复制 Overpass 查询"
    bl_description = ("Copy the query for overpass-turbo.eu: paste it there, Run, Export → raw OSM data (JSON), "
                      "then import the file here")

    def execute(self, context):
        st = context.scene.lfsim_site
        lat, lon = st.latitude, st.longitude
        context.window_manager.clipboard = osm.overpass_query(lat, lon, st.radius)
        i18n.report(self, {'INFO'}, "已复制。打开 overpass-turbo.eu → 粘贴 → 运行 → 导出 → 原始 OSM 数据 (JSON)")
        return {'FINISHED'}


class LFSIM_OT_import_site_file(bpy.types.Operator):
    bl_idname = "lfsim.import_site_file"
    bl_label = "从文件导入场地"
    bl_description = "Build the site from an Overpass JSON file (when the server can't be reached from Blender)"
    bl_options = {'REGISTER', 'UNDO'}

    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.json;*.geojson", options={'HIDDEN'})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        from ..scene import site
        scene = context.scene
        st = scene.lfsim_site
        try:
            with open(self.filepath, "r", encoding="utf-8") as fh:
                js = json.load(fh)
        except Exception as ex:
            i18n.report(self, {'ERROR'}, "读不了文件：%s" % ex)
            return {'CANCELLED'}
        if "elements" not in js:
            i18n.report(self, {'ERROR'}, "不是 Overpass 的 JSON（要导出“原始 OSM 数据”）")
            return {'CANCELLED'}
        lat, lon = st.latitude, st.longitude
        elev = None
        if st.terrain and getattr(bpy.app, "online_access", True):
            try:
                t = osm.Terrain(st.radius, 20.0)
                fr = osm.Frame(lat, lon)
                elev = osm.fetch_elevations([fr.latlon(x, y) for x, y in t.grid_points()] + [(lat, lon)])
            except Exception:
                elev = None
        site.save_cache({"lat": lat, "lon": lon, "radius": st.radius, "osm": js, "elev": elev}, scene)
        st.cache = site.CACHE_TEXT
        stats, terrain = site.build_site(scene, js, lat, lon, st.radius, elev, 20.0, st.winter)
        site.hide_placeholders(scene)
        i18n.report(self, {'INFO'}, "建筑 %d 栋 (估计高度 %d)，树 %d 棵" % (stats["buildings"], stats["estimated"], stats["trees"]))
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Manual
# ---------------------------------------------------------------------------

class LFSIM_OT_open_manual(bpy.types.Operator):
    bl_idname = "lfsim.open_manual"
    bl_label = "说明书"

    def execute(self, context):
        p = os.path.join(paths.ROOT, "docs", "manual_en.html" if i18n.ENGLISH else "manual.html")
        if not bpy.app.background:
            bpy.ops.wm.url_open(url="file:///" + p.replace("\\", "/").lstrip("/"))
        i18n.report(self, {'INFO'}, p)
        return {'FINISHED'}


class LFSIM_OT_remove_defaults(bpy.types.Operator):
    bl_idname = "lfsim.remove_defaults"
    bl_label = "删掉默认物体"
    bl_description = "删掉 Blender 新文件自带、没动过的方块、灯和相机 (那盏 1000W 的灯会干扰测光)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        gone = remove_factory_defaults(context.scene)
        i18n.report(self, {'INFO'}, "删掉了：%s" % ("、".join(gone) if gone else "没有可删的 (改动过的不会删)"))
        return {'FINISHED'}


class LFSIM_OT_new_camera(bpy.types.Operator):
    bl_idname = "lfsim.new_camera"
    bl_label = "新建大画幅相机"
    bl_description = "在人物前 7 米 (没有人物就在游标前) 放一台大画幅相机，水平对准、对焦"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        co = make_lfsim_camera(context, scene)
        person = next((o for o in scene.objects if o.get(ROLE) == "PERSON"), None)
        target = person.matrix_world.translation if person else scene.cursor.location
        fwd = person.matrix_world.to_3x3() @ Vector((0, 1, 0)) if person else Vector((0, -1, 0))
        fwd.z = 0
        fwd = fwd.normalized() if fwd.length > 1e-6 else Vector((0, -1, 0))
        co.location = target + fwd * 7.0 + Vector((0, 0, 1.4))
        context.view_layer.update()
        if person is not None:
            for o in context.view_layer.objects:
                o.select_set(False)
            person.select_set(True)
            context.view_layer.objects.active = person
            try:
                bpy.ops.lfsim.aim_level()
                bpy.ops.lfsim.focus_selected()
            except Exception:
                pass
        return {'FINISHED'}


classes = (
    LFSIM_OT_light_save_preset,
    LFSIM_OT_new_project,
    LFSIM_OT_env_check,
    LFSIM_OT_gear_add_head,
    LFSIM_OT_gear_add_modifier,
    LFSIM_OT_gear_save_measured,
    LFSIM_OT_lens_save,
    LFSIM_OT_lens_use,
    LFSIM_OT_copy_overpass_query,
    LFSIM_OT_import_site_file,
    LFSIM_OT_open_manual,
    LFSIM_OT_new_camera,
    LFSIM_OT_remove_defaults,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
