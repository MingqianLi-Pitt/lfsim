# SPDX-License-Identifier: GPL-3.0-or-later
"""Timing, backups and render profiles shared by the heavy operations."""

import contextlib
import os
import time

import bpy

_LAST_BACKUP = [0.0]


@contextlib.contextmanager
def timed(scene, name):
    """Log how long an operation took (console and the 画质 panel)."""
    t0 = time.perf_counter()
    try:
        yield
    finally:
        dt = time.perf_counter() - t0
        print("LFSim: %s %.2f s" % (name, dt))
        try:
            log = dict(scene.get("lfsim_timing", {}))
            log[name] = round(dt, 2)
            scene["lfsim_timing"] = log
        except Exception:
            pass


def backup(min_interval=300.0):
    """Save a copy of the file next to it before a long operation (at most every 5 min).
    The open file itself is not touched."""
    path = bpy.data.filepath
    if not path or time.time() - _LAST_BACKUP[0] < min_interval:
        return None
    root, _ext = os.path.splitext(path)
    dst = root + "_lfsim备份.blend"
    try:
        bpy.ops.wm.save_as_mainfile(filepath=dst, copy=True, compress=False)
        _LAST_BACKUP[0] = time.time()
        return dst
    except Exception as ex:
        print("LFSim backup:", ex)
        return None


@contextlib.contextmanager
def final_render(scene):
    """Full-quality renders (plan images, comparisons): keep the synced scene
    between consecutive renders."""
    r = scene.render
    was = r.use_persistent_data
    r.use_persistent_data = True
    try:
        yield
    finally:
        r.use_persistent_data = was


def register():
    pass


def unregister():
    pass


def setup_gpu(scene):
    """Use the NVIDIA card through OptiX when there is one (the LFSim camera
    runs on OptiX or the CPU only). Returns a line for the panel."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except Exception:
        return "找不到 Cycles 设置，用 CPU"
    try:
        prefs.compute_device_type = 'OPTIX'
        prefs.refresh_devices()
        devs = [d for d in prefs.devices if d.type == 'OPTIX']
    except Exception:
        devs = []
    if devs:
        for d in devs:
            d.use = True
        scene.cycles.device = 'GPU'
        return "显卡：" + "、".join(d.name for d in devs)
    scene.cycles.device = 'CPU'
    return "没找到支持 OptiX 的 NVIDIA 显卡，用 CPU (会慢一些)"
