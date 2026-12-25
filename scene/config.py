# SPDX-License-Identifier: GPL-3.0-or-later
"""Your own configuration, kept out of the add-on.

The add-on ships with neutral defaults only. Everything personal lives in
your user folder and can be written to one file and read back on another
computer:

- defaults for new projects (body, lens, film, person height, usual hour,
  home location, site radius, display and quality choices),
- the libraries (locations, lighting recipes, people, my lenses, your
  calibration from shoot reviews),
- my gear (your own lights, modifiers, reflectors, stands, measured output).
"""

import datetime
import json
import os

import bpy
from .. import paths
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

from .. import i18n
from ..core import optics

FORMAT = 1
SECTIONS = (("defaults", "新项目默认值"), ("library", "资料库 (地点、布光配方、人物、我的镜头、校准)"),
            ("gear", "我的器材"))


def _path():
    from . import library
    return os.path.join(library.lib_dir(), "defaults.json")


def load_defaults():
    p = _path()
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as fh:
                d = json.load(fh)
            return d if isinstance(d, dict) else {}
        except Exception as ex:
            print("LFSim: defaults:", ex)
    return {}


def save_defaults(d):
    p = _path()
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _read_json(p, empty):
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception as ex:
            print("LFSim:", p, ex)
    return empty


def _write_json(p, data):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


# ---------------------------------------------------------------------------
# Defaults: capture from the scene, apply to a new project
# ---------------------------------------------------------------------------

def capture(scene):
    """The settings of the open scene worth reusing in the next project."""
    from . import camera as lfcam
    d = {}
    cam = scene.camera
    if cam is not None and cam.type == 'CAMERA' and lfcam.is_lfsim(cam.data):
        s = cam.data.lfsim
        d["format"] = s.film_format
        d["lens"] = ("MY:" + s.lens_name) if s.lens == "CUSTOM" and s.lens_name else s.lens
        d["orientation"] = s.orientation
    d["film"] = scene.lfsim_exp.film
    people = [o for o in scene.objects if o.get("lfsim_role") == "PERSON"]
    if people:
        d["height"] = round(float(people[0].get("lfsim_height", 1.68)), 2)
    d["hour"] = round(scene.lfsim_sky.hour, 2)
    st = scene.lfsim_site
    d["radius"] = st.radius
    d["terrain"] = st.terrain
    d["winter"] = st.winter
    rs = scene.lfsim_real
    d["quality"] = rs.quality
    d["far_env"] = rs.far_env
    d["far_radius"] = rs.far_radius
    d["gravity"] = getattr(scene, "lfsim_gravity", True)
    return d


def describe(d):
    """One short line per default, for the panel."""
    from ..core import units
    out = []
    if d.get("format") in optics.FORMATS:
        out.append("画幅：" + optics.FORMATS[d["format"]][0])
    lens = d.get("lens", "")
    if lens.startswith("MY:"):
        out.append("镜头：我的镜头 · " + lens[3:])
    elif lens in optics.LENSES:
        out.append("镜头：" + optics.LENSES[lens][0])
    if d.get("film") in units.FILMS:
        out.append("胶片：" + units.FILMS[d["film"]][0])
    if "height" in d:
        out.append("人物身高：%.2f m" % d["height"])
    if "hour" in d:
        out.append("常用时间：%d:%02d" % (int(d["hour"]), round(d["hour"] % 1 * 60)))
    loc = d.get("location")
    if loc:
        out.append("常用地点：" + (loc.get("name") or "%.4f, %.4f" % (loc["lat"], loc["lon"])))
    return out


def fill_new_project(op):
    """Pre-fill the New project form from the saved defaults."""
    d = load_defaults()
    if not d:
        return

    def put(attr, value):
        try:
            setattr(op, attr, value)
        except (TypeError, ValueError):
            pass   # a value this version does not offer any more
    if d.get("format"):
        put("body", d["format"])      # the form's "body" field is the film format now
    for k in ("lens", "film"):
        if d.get(k):
            put(k, d[k])
    for k, attr in (("height", "height"), ("hour", "hour"), ("sheets", "sheets"),
                    ("deliverables", "deliverables")):
        if k in d:
            put(attr, d[k])
    loc = d.get("location")
    if loc and "lat" in loc and "lon" in loc:
        put("location", "SEARCH")
        put("query", "%.6f, %.6f" % (loc["lat"], loc["lon"]))
        if loc.get("name"):
            put("loc_name", loc["name"])


def apply_scene_defaults(scene):
    """Settings that live in the scene rather than in the New project form."""
    d = load_defaults()
    if not d:
        return
    st = scene.lfsim_site
    for k in ("radius", "terrain", "winter"):
        if k in d:
            try:
                setattr(st, k, d[k])
            except (TypeError, ValueError):
                pass
    rs = scene.lfsim_real
    for k in ("quality", "far_env", "far_radius"):
        if k in d:
            try:
                setattr(rs, k, d[k])
            except (TypeError, ValueError):
                pass
    if "gravity" in d and hasattr(scene, "lfsim_gravity"):
        scene.lfsim_gravity = bool(d["gravity"])


# ---------------------------------------------------------------------------
# Export / import of the whole configuration
# ---------------------------------------------------------------------------

def build_bundle(sections, with_sites):
    from . import library, gear
    b = {"lfsim_config": FORMAT, "exported": datetime.date.today().isoformat(),
         "addon_version": ".".join(str(v) for v in _addon_version())}
    if "defaults" in sections:
        b["defaults"] = load_defaults()
    if "library" in sections:
        lib = json.loads(json.dumps(library.load(), ensure_ascii=False))
        files = {}
        for name, e in lib.get("sites", {}).items():
            fn = e.pop("osm_file", None)
            if with_sites and fn and os.path.exists(fn):
                files[name] = _read_json(fn, None)
        b["library"] = lib
        if files:
            b["site_data"] = files
    if "gear" in sections:
        b["gear"] = _read_json(gear.user_db_path(), {})
    return b


def _addon_version():
    return paths.VERSION


def apply_bundle(b, sections, replace):
    """Returns a list of what was read, for the report."""
    from . import library, gear
    if not isinstance(b, dict) or "lfsim_config" not in b:
        raise ValueError("这不是 LFSim 配置文件")
    done = []
    if "defaults" in sections and isinstance(b.get("defaults"), dict):
        d = {} if replace else load_defaults()
        d.update(b["defaults"])
        save_defaults(d)
        done.append("默认值 %d 项" % len(b["defaults"]))
    if "library" in sections and isinstance(b.get("library"), dict):
        lib = library.load(reload=True)
        incoming = b["library"]
        site_data = b.get("site_data", {})
        n = 0
        for key, val in incoming.items():
            if isinstance(val, dict):
                if replace or key not in lib:
                    lib[key] = {}
                lib[key].update(val)
                n += len(val)
            elif isinstance(val, list):
                lib[key] = list(val) if replace else lib.get(key, []) + [v for v in val if v not in lib.get(key, [])]
        for name, data in site_data.items():
            if data is None or name not in lib.get("sites", {}):
                continue
            fn = os.path.join(library.lib_dir(),
                              "site_%s.json" % "".join(ch for ch in name if ch.isalnum() or ch in "_-"))
            _write_json(fn, data)
            lib["sites"][name]["osm_file"] = fn
        library.save()
        library.load(reload=True)
        done.append("资料库 %d 条" % n)
    if "gear" in sections and isinstance(b.get("gear"), dict):
        p = gear.user_db_path()
        cur = {} if replace else _read_json(p, {})
        n = 0
        for sect, items in b["gear"].items():
            if isinstance(items, dict) and not sect.startswith("_"):
                cur.setdefault(sect, {}).update(items)
                n += len(items)
            elif sect not in cur:
                cur[sect] = items
        _write_json(p, cur)
        gear.db(reload=True)
        done.append("器材 %d 件" % n)
    return done


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def _sections(op):
    return {k for k, _n in SECTIONS if getattr(op, "use_" + k)}


class LFSIM_OT_config_export(bpy.types.Operator, ExportHelper):
    """Write your defaults, libraries and gear to one file (to back up or move to another computer)"""
    bl_idname = "lfsim.config_export"
    bl_label = "导出我的配置"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={'HIDDEN'})
    use_defaults: BoolProperty(name="新项目默认值", default=True)
    use_library: BoolProperty(name="资料库", default=True,
                              description="地点、布光配方、人物、我的镜头、复盘得到的校准")
    use_gear: BoolProperty(name="我的器材", default=True)
    with_sites: BoolProperty(name="包含地点的场地数据", default=False,
                             description="建筑和地形数据，文件会大很多；不勾的话，导入后到那个地点要重新下载")

    def invoke(self, context, event):
        self.filepath = "LFSim配置_%s.json" % datetime.date.today().isoformat()
        return ExportHelper.invoke(self, context, event)

    def draw(self, context):
        col = self.layout.column()
        col.label(text="导出哪些：")
        col.prop(self, "use_defaults")
        col.prop(self, "use_library")
        sub = col.row()
        sub.enabled = self.use_library
        sub.prop(self, "with_sites")
        col.prop(self, "use_gear")
        col.label(text="地点里有经纬度，发给别人前想清楚", icon='INFO')

    def execute(self, context):
        secs = _sections(self)
        if not secs:
            i18n.report(self, {'WARNING'}, "什么都没选")
            return {'CANCELLED'}
        b = build_bundle(secs, self.with_sites)
        _write_json(self.filepath, b)
        i18n.report(self, {'INFO'}, "已导出到 %s" % os.path.basename(self.filepath))
        return {'FINISHED'}


class LFSIM_OT_config_import(bpy.types.Operator, ImportHelper):
    """Read a configuration file written by 导出我的配置"""
    bl_idname = "lfsim.config_import"
    bl_label = "导入配置"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={'HIDDEN'})
    use_defaults: BoolProperty(name="新项目默认值", default=True)
    use_library: BoolProperty(name="资料库", default=True)
    use_gear: BoolProperty(name="我的器材", default=True)
    mode: EnumProperty(name="方式", items=(
        ("MERGE", "合并", "同名的用文件里的，其他保留"),
        ("REPLACE", "替换", "选中的部分整个换成文件里的")), default="MERGE")

    def draw(self, context):
        col = self.layout.column()
        col.label(text="导入哪些：")
        col.prop(self, "use_defaults")
        col.prop(self, "use_library")
        col.prop(self, "use_gear")
        col.prop(self, "mode", expand=True)

    def execute(self, context):
        try:
            with open(self.filepath, "r", encoding="utf-8") as fh:
                b = json.load(fh)
            done = apply_bundle(b, _sections(self), self.mode == "REPLACE")
        except Exception as ex:
            i18n.report(self, {'ERROR'}, "读不了这个文件：%s" % ex)
            return {'CANCELLED'}
        i18n.report(self, {'INFO'}, "已导入：" + ("、".join(done) if done else "文件里没有选中的部分"))
        return {'FINISHED'}


class LFSIM_OT_defaults_save(bpy.types.Operator):
    """Use this scene's camera, lens, film, person height, hour and display settings for every new project"""
    bl_idname = "lfsim.defaults_save"
    bl_label = "把当前设置存为默认"
    bl_options = {'REGISTER'}
    with_location: BoolProperty(name="也存这个地点 (经纬度)", default=False,
                                description="新建项目时自动填这个地点")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        col = self.layout.column()
        for line in describe(capture(context.scene)):
            col.label(text=line)
        col.prop(self, "with_location")

    def execute(self, context):
        scene = context.scene
        d = load_defaults()
        d.update(capture(scene))
        d.pop("location", None)
        sk = scene.lfsim_sky
        if self.with_location and (abs(sk.latitude) > 1e-6 or abs(sk.longitude) > 1e-6):
            d["location"] = {"lat": round(sk.latitude, 6), "lon": round(sk.longitude, 6),
                             "name": getattr(scene.lfsim_loc, "name", "") or scene.name}
        save_defaults(d)
        i18n.report(self, {'INFO'}, "已存为默认：新建项目时会自动填上")
        return {'FINISHED'}


class LFSIM_OT_defaults_clear(bpy.types.Operator):
    """Forget your defaults: new projects start from the add-on's neutral settings"""
    bl_idname = "lfsim.defaults_clear"
    bl_label = "清除默认"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event, message=i18n.tr("清除你存的默认值？资料库和器材不受影响"))

    def execute(self, context):
        p = _path()
        if os.path.exists(p):
            os.remove(p)
        i18n.report(self, {'INFO'}, "已清除，新项目用插件自带的默认值")
        return {'FINISHED'}


classes = (
    LFSIM_OT_config_export,
    LFSIM_OT_config_import,
    LFSIM_OT_defaults_save,
    LFSIM_OT_defaults_clear,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
