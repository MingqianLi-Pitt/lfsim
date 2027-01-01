# SPDX-License-Identifier: GPL-3.0-or-later
"""Automatic skeletons for a person's own model, with a rigging tool installed on this computer:
SkinTokens (TokenRig) or UniRig, both MIT-licensed, from VAST-AI-Research on GitHub. Or any other tool
through a command template.

LFSim does not ship them (they need an NVIDIA GPU and a Python environment of their own). It exports the
model as a .glb, runs the tool in the background (Blender keeps working), imports the rigged result in the
same place and puts the face point on the head bone. Nothing leaves this computer."""
import os
import shlex
import subprocess
import tempfile
import time

import bpy
from bpy.props import EnumProperty, StringProperty

from .. import i18n, paths

ENGINES = (("SKINTOKENS", "SkinTokens", "TokenRig: skeleton and skin weights in one go (NVIDIA GPU, 14 GB)"),
           ("UNIRIG", "UniRig", "UniRig: skeleton, then skin weights (NVIDIA GPU, 8 GB)"),
           ("CUSTOM", "自定义命令", "Any tool: a command with {python} {input} {output} in it"))
JOBS = {}        # person name -> job dict (only one job at a time per person)


class LFSimPreferences(bpy.types.AddonPreferences):
    bl_idname = paths.PACKAGE

    rig_engine: EnumProperty(name="绑骨工具", items=ENGINES, default="SKINTOKENS")
    rig_folder: StringProperty(name="工具所在文件夹", subtype='DIR_PATH',
                               description="The folder you cloned SkinTokens or UniRig into")
    rig_python: StringProperty(name="Python", subtype='FILE_PATH',
                               description="The Python of the tool's environment; empty = its .venv, else 'python'")
    rig_command: StringProperty(name="命令", default="{python} rig.py --input {input} --output {output}",
                                description="For your own tool: {python}, {input} (.glb in) and {output} (.glb out)")

    def draw(self, context):
        lay = self.layout
        col = lay.column()
        col.label(text="自动绑骨 (给自己的人物模型加骨骼)", icon='ARMATURE_DATA')
        col.prop(self, "rig_engine")
        col.prop(self, "rig_folder")
        col.prop(self, "rig_python")
        if self.rig_engine == "CUSTOM":
            col.prop(self, "rig_command")
        ok, why = check(self)
        col.label(text="可以用" if ok else why, icon='CHECKMARK' if ok else 'ERROR')


def prefs():
    a = bpy.context.preferences.addons.get(paths.PACKAGE)
    return a.preferences if a is not None else None


def _python(p):
    if p.rig_python:
        return bpy.path.abspath(p.rig_python)
    folder = bpy.path.abspath(p.rig_folder)
    for rel in ((".venv", "Scripts", "python.exe"), (".venv", "bin", "python")):
        cand = os.path.join(folder, *rel)
        if os.path.exists(cand):
            return cand
    return "python"


def check(p):
    """(usable, reason) for the preferences as set."""
    if p is None:
        return False, "找不到 LFSim 的偏好设置"
    folder = bpy.path.abspath(p.rig_folder)
    if not folder or not os.path.isdir(folder):
        return False, "先在偏好设置里选绑骨工具所在的文件夹"
    need = {"SKINTOKENS": "demo.py", "UNIRIG": "run.py"}.get(p.rig_engine)
    if need and not os.path.exists(os.path.join(folder, need)):
        return False, "这个文件夹里没有 %s：不是 %s 的文件夹？" % (need, p.rig_engine)
    if p.rig_engine == "CUSTOM" and not ("{input}" in p.rig_command and "{output}" in p.rig_command):
        return False, "自定义命令里要有 {input} 和 {output}"
    return True, ""


def steps(p, src, out, work):
    """The commands to run, in order: (argv, cwd)."""
    py = _python(p)
    folder = bpy.path.abspath(p.rig_folder)
    if p.rig_engine == "SKINTOKENS":
        return [([py, "demo.py", "--input", src, "--output", out, "--use_transfer"], folder)]
    if p.rig_engine == "UNIRIG":
        stamp = time.strftime("%Y_%m_%d_%H_%M_%S")
        skel = os.path.join(work, "skeleton.fbx")
        skin = os.path.join(work, "skin.fbx")
        npz = os.path.join(work, "npz")
        sfx = "obj,fbx,FBX,dae,glb,gltf,vrm"

        def extract(inp):
            return ([py, "-m", "src.data.extract", "--config=configs/data/quick_inference.yaml",
                     "--require_suffix=" + sfx, "--faces_target_count=50000", "--num_runs=1",
                     "--force_override=true", "--id=0", "--time=" + stamp, "--input=" + inp,
                     "--output_dir=" + npz], folder)
        return [extract(src),
                ([py, "run.py", "--task=configs/task/quick_inference_skeleton_articulationxl_ar_256.yaml",
                  "--seed=12345", "--input=" + src, "--output=" + skel, "--npz_dir=" + npz], folder),
                extract(skel),
                ([py, "run.py", "--task=configs/task/quick_inference_unirig_skin.yaml", "--seed=12345",
                  "--input=" + skel, "--output=" + skin, "--npz_dir=" + npz, "--data_name=raw_data.npz"], folder),
                ([py, "-m", "src.inference.merge", "--require_suffix=" + sfx, "--num_runs=1", "--id=0",
                  "--source=" + skin, "--target=" + src, "--output=" + out], folder)]
    if os.name == "nt":
        def q(x):
            return '"%s"' % x
    else:
        q = shlex.quote
    cmd = p.rig_command.format(python=q(py), input=q(src), output=q(out))
    argv = shlex.split(cmd, posix=(os.name != "nt"))
    return [([a.strip('"') for a in argv], folder)]


def _export(root, path):
    """The model's meshes and armature, in world space, as a .glb."""
    from .ownmodel import model_meshes, FACE
    obs = [o for o in root.children_recursive if (o.type in {'MESH', 'ARMATURE'}) and not o.get(FACE)]
    if not model_meshes(root):
        raise ValueError("模型里没有网格")
    was_sel = [o for o in bpy.context.view_layer.objects if o.select_get()]
    hidden = [o for o in obs if o.hide_get()]
    # out of the person's hierarchy for the export, so the file is in world metres (what the tools want,
    # and what comes back in the same place)
    keep = []
    for o in obs:
        if o.parent is not None and o.parent not in obs:
            keep.append((o, o.parent, o.parent_type, o.parent_bone, o.matrix_parent_inverse.copy()))
            mw = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = mw
    try:
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        for o in obs:
            o.hide_set(False)
            o.select_set(True)
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True,
                                  export_animations=False, export_apply=True)
    finally:
        for o, par, ptype, pbone, pinv in keep:
            o.parent = par
            o.parent_type = ptype
            o.parent_bone = pbone
            o.matrix_parent_inverse = pinv
        for o in bpy.context.view_layer.objects:
            o.select_set(o in was_sel)
        for o in hidden:
            o.hide_set(True)


def start(person):
    """Rig the person's own model in the background. Returns the job."""
    from .ownmodel import model_root
    p = prefs()
    ok, why = check(p)
    if not ok:
        raise RuntimeError(why)
    root = model_root(person)
    if root is None:
        raise RuntimeError("先给这个人物换上自己的模型")
    if person.name in JOBS and JOBS[person.name]["state"] == "running":
        raise RuntimeError("这个人物正在绑骨")
    work = tempfile.mkdtemp(prefix="lfsim_rig_")
    src = os.path.join(work, "lfsim_model.glb")
    out = os.path.join(work, "lfsim_model_rigged.glb")
    _export(root, src)
    job = {"person": person.name, "scene": bpy.context.scene.name, "engine": p.rig_engine, "work": work,
           "src": src, "out": out, "steps": steps(p, src, out, work), "step": 0, "proc": None,
           "log": os.path.join(work, "log.txt"), "state": "running", "error": "", "started": time.time()}
    JOBS[person.name] = job
    _launch(job)
    if not bpy.app.timers.is_registered(_poll):
        bpy.app.timers.register(_poll, first_interval=1.0)
    return job


def _launch(job):
    argv, cwd = job["steps"][job["step"]]
    log = open(job["log"], "a", encoding="utf-8")
    log.write("\n$ %s\n" % " ".join(argv))
    log.flush()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    env = dict(os.environ)
    env.pop("PYTHONHOME", None)            # Blender's own Python must not leak into the tool's
    env.pop("PYTHONPATH", None)
    try:
        job["proc"] = subprocess.Popen(argv, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, env=env,
                                       creationflags=flags)
    except OSError as ex:
        job["state"] = "failed"
        job["error"] = "启动不了：%s" % ex
    finally:
        log.close()


def _tail(path, n=6):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-n:]).strip()
    except OSError:
        return ""


def _poll():
    running = False
    for job in list(JOBS.values()):
        if job["state"] != "running":
            continue
        proc = job["proc"]
        if proc is None or proc.poll() is None:
            running = proc is not None
            continue
        if proc.returncode != 0:
            job["state"] = "failed"
            job["error"] = "第 %d 步出错 (返回 %d)：%s" % (job["step"] + 1, proc.returncode, _tail(job["log"], 3))
            continue
        job["step"] += 1
        if job["step"] < len(job["steps"]):
            _launch(job)
            running = job["state"] == "running"
            continue
        try:
            finish(job)
        except Exception as ex:          # a bad result file must not break the timer
            job["state"] = "failed"
            job["error"] = "导入结果失败：%s" % ex
    for w in bpy.context.window_manager.windows if bpy.context.window_manager else []:
        for a in w.screen.areas:
            if a.type == 'VIEW_3D':
                a.tag_redraw()
    return 1.0 if running else None


def finish(job):
    """Bring the rigged model in and put it where the old one was."""
    from .ownmodel import _import, replace_model
    if not os.path.exists(job["out"]):
        raise RuntimeError("工具没有写出结果文件")
    sc = bpy.data.scenes.get(job["scene"])
    person = sc.objects.get(job["person"]) if sc else None
    if person is None:
        raise RuntimeError("人物不在了")
    win = bpy.context.window
    if win is not None and win.scene != sc:
        win.scene = sc
    new = _import(job["out"])
    if not any(o.type == 'ARMATURE' for o in new):
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        raise RuntimeError("结果里没有骨骼")
    replace_model(person, new)
    job["state"] = "done"
    job["bone"] = person.get("lfsim_face_bone_used", "")


def cancel(person_name):
    job = JOBS.get(person_name)
    if job and job["state"] == "running" and job.get("proc") is not None:
        job["proc"].terminate()
        job["state"] = "cancelled"


def status(person_name):
    """Plain words for the panel and the AI."""
    job = JOBS.get(person_name)
    if job is None:
        return None
    el = time.time() - job["started"]
    if job["state"] == "running":
        return {"state": "running", "text": "正在绑骨 (%s) · 第 %d/%d 步 · %d 秒" % (
            job["engine"], job["step"] + 1, len(job["steps"]), el), "log": _tail(job["log"], 2)}
    if job["state"] == "done":
        return {"state": "done", "text": "绑骨完成，脸部跟着骨骼 %s" % (job.get("bone") or "(整体)")}
    if job["state"] == "cancelled":
        return {"state": "cancelled", "text": "已取消"}
    return {"state": "failed", "text": job["error"] or "失败", "log": _tail(job["log"], 6)}


class LFSIM_OT_auto_rig(bpy.types.Operator):
    bl_idname = "lfsim.auto_rig"
    bl_label = "自动绑骨"
    bl_description = ("Give the selected person's own model a skeleton with SkinTokens or UniRig installed on this "
                      "computer (set in the add-on preferences). Runs in the background")

    def execute(self, context):
        from .humans import _person_of
        from .colls import active
        person = _person_of(active(context))
        if person is None:
            i18n.report(self, {'ERROR'}, "先选一个人物")
            return {'CANCELLED'}
        try:
            start(person)
        except (RuntimeError, ValueError) as ex:
            i18n.report(self, {'ERROR'}, str(ex))
            return {'CANCELLED'}
        i18n.report(self, {'INFO'}, "开始绑骨：Blender 可以继续用，完成后自动换上")
        return {'FINISHED'}


class LFSIM_OT_auto_rig_cancel(bpy.types.Operator):
    bl_idname = "lfsim.auto_rig_cancel"
    bl_label = "取消绑骨"
    bl_description = "Stop the rigging running for the selected person"

    def execute(self, context):
        from .humans import _person_of
        from .colls import active
        person = _person_of(active(context))
        if person is not None:
            cancel(person.name)
        return {'FINISHED'}


classes = (LFSimPreferences, LFSIM_OT_auto_rig, LFSIM_OT_auto_rig_cancel)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    if bpy.app.timers.is_registered(_poll):
        bpy.app.timers.unregister(_poll)
    for job in JOBS.values():
        if job.get("state") == "running" and job.get("proc") is not None:
            job["proc"].terminate()
    JOBS.clear()
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
