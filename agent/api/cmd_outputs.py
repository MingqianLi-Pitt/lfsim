# SPDX-License-Identifier: GPL-3.0-or-later
"""Pictures, lighting-setup pictures, saved shots and plans."""

import os
import time
import bpy
from .cmd_base import Error, _scene
from .cmd_state import status


def render(look="FILM", long_side=1200, file_name=None):
    """Render the camera view and save a PNG. look: PHOTO | FILM | FALSE (false colour) | GG (ground glass).
    Returns the file path; the MCP server sends the picture itself to the AI."""
    from ...export import previews, doc
    scene = _scene()
    if scene.camera is None:
        raise Error("没有相机")
    look = str(look).upper()
    mode = {"PHOTO": "RENDER"}.get(look, look)
    if mode not in ("RENDER", "FILM", "FALSE", "GG"):
        raise Error("look 可以是 PHOTO、FILM、FALSE、GG")
    src = previews.render_previews(scene, int(long_side), (mode,)).get(mode)
    if not src or not os.path.exists(src):
        raise Error("出图失败")
    with open(src, "rb") as fh:
        data = fh.read()
    folder = os.path.join(doc.output_dir(), "ai_renders")
    os.makedirs(folder, exist_ok=True)
    name = file_name or "%s_%s_%s.png" % (scene.name, look.lower(), time.strftime("%H%M%S"))
    name = "".join(c if c.isalnum() or c in "._- " else "_" for c in name)
    path = os.path.join(folder, name if name.endswith(".png") else name + ".png")
    with open(path, "wb") as fh:
        fh.write(data)
    out = {"path": path, "look": look, "long_side": int(long_side)}
    from ...ui.overview import exposure_warning
    w = exposure_warning(scene)
    if w:
        out["exposure_warning"] = w + " (用 meter(set_exposure_to_suggestion=true))"
    return out


def render_setup(view="AUTO_3Q", show_camera=True, show_stands=True, show_modifiers=True, cutaway="AUTO",
                 long_side=1600, file_name=None, scenes=None, shots=None):
    """Lighting-setup picture(s): the set from an observer camera with lights, modifiers, stands and the
    view camera on a tripod. view: AUTO_3Q | FRONT | SIDE_L | SIDE_R | BACK | TOP. cutaway: AUTO | NONE.
    scenes / shots: names, to do several at once (everything is restored afterwards)."""
    from ...export import setup, doc
    kw = dict(view=view, show_camera=show_camera, show_stands=show_stands, show_modifiers=show_modifiers,
              cutaway=cutaway, long_side=int(long_side))
    if file_name and not scenes and not shots:
        folder = os.path.join(doc.output_dir(), "setup")
        os.makedirs(folder, exist_ok=True)
        name = "".join(c if c.isalnum() or c in "._- " else "_" for c in str(file_name))
        kw["path"] = os.path.join(folder, name if name.endswith(".png") else name + ".png")
    scenes = [scenes] if isinstance(scenes, str) else scenes
    shots = [shots] if isinstance(shots, str) else shots
    missing = [n for n in (scenes or []) if n not in bpy.data.scenes]
    if missing:
        raise Error("没有这些场景：%s" % "、".join(missing))
    try:
        if scenes or shots:
            return {"results": setup.render_setups(scenes=scenes, shots=shots, **kw)}
        return setup.render_setup(_scene(), **kw)
    except (RuntimeError, KeyError) as ex:
        raise Error(str(ex))


# ---------------------------------------------------------------------------
# shots and exports
# ---------------------------------------------------------------------------

def save_shot(name, notes="", sheets=None, overwrite=False):
    scene = _scene()
    sh = scene.lfsim_shot
    sh.name = name
    sh.notes = notes or ""
    if sheets:
        sh.sheets = int(sheets)
    if overwrite:
        for i, s in enumerate(scene.lfsim_shots):
            if s.name == name:
                scene.lfsim_shots_index = i
                bpy.ops.lfsim.shot_update('EXEC_DEFAULT')
                return {"saved": name, "overwritten": True}
    bpy.ops.lfsim.shot_add('EXEC_DEFAULT')
    return {"saved": name, "shots": [s.name for s in scene.lfsim_shots]}


def switch_shot(name):
    scene = _scene()
    for i, s in enumerate(scene.lfsim_shots):
        if s.name == name:
            bpy.ops.lfsim.shot_restore('EXEC_DEFAULT', index=i)
            return status()
    raise Error("没有这个镜头：%s" % name)


def export_plan(all_locations=False, previews=True):
    from ...export import doc
    before = set(os.listdir(doc.output_dir()))
    op = bpy.ops.lfsim.export_project_plan if all_locations else bpy.ops.lfsim.export_plan
    r = op('EXEC_DEFAULT', previews=bool(previews), open_browser=False)
    if r != {'FINISHED'}:
        raise Error("导出失败")
    new = [f for f in os.listdir(doc.output_dir()) if f not in before and f.endswith(".html")]
    files = new or sorted((f for f in os.listdir(doc.output_dir()) if f.endswith(".html")),
                          key=lambda f: os.path.getmtime(os.path.join(doc.output_dir(), f)))[-1:]
    return {"path": os.path.join(doc.output_dir(), files[-1]) if files else None}
