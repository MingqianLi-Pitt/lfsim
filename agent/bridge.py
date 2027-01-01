# SPDX-License-Identifier: GPL-3.0-or-later
"""Lets an AI drive LFSim, only while the user has switched it on.

A tiny JSON-over-TCP server on 127.0.0.1 (never the network). Each request is
one line: {"token": "...", "command": "...", "args": {...}}; the answer is one
line: {"ok": true, "result": ...} or {"ok": false, "error": "..."}.
The token and port are written to ~/.lfsim/bridge.json for the MCP server to
read; a new token is made every time the bridge starts.

Requests arrive on a worker thread and are run on Blender's main thread by a
timer, one at a time, so nothing touches Blender data from another thread.
"""
import json
import os
import queue
import secrets
import socket
import threading
import time
import traceback

import bpy

DEFAULT_PORT = 47821
_state = {"server": None, "thread": None, "port": None, "token": None, "log": []}
_jobs = queue.Queue()


def config_path():
    return os.path.join(os.path.expanduser("~"), ".lfsim", "bridge.json")


def running():
    return _state["server"] is not None


def recent():
    return list(_state["log"][-6:])


def _note(text):
    _state["log"].append(text)
    del _state["log"][:-30]


def _write_config(port, token):
    p = config_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump({"host": "127.0.0.1", "port": port, "token": token, "pid": os.getpid()}, fh)
    try:
        os.chmod(p, 0o600)
    except Exception:
        pass


def _run_on_main(command, args, timeout, token=None):
    box = {"token": token}
    done = threading.Event()
    _jobs.put((command, args, box, done))
    end = time.monotonic() + timeout
    while not done.wait(0.5):
        if token is not None and _state["token"] != token:
            return {"ok": False, "error": "AI 控制已在 Blender 里关闭"}
        if time.monotonic() > end:
            break
    if not done.is_set():
        return {"ok": False, "error": "Blender 太忙，%d 秒内没跑完 (可能在渲染)。稍后用 status 看结果。" % timeout}
    return box["reply"]


def _pump():
    """Timer on the main thread: run queued commands."""
    from . import api
    for _ in range(4):
        try:
            command, args, box, done = _jobs.get_nowait()
        except queue.Empty:
            break
        if box.get("token") != _state["token"]:
            # queued by a connection from before AI control was switched off (and maybe on again)
            box["reply"] = {"ok": False, "error": "AI 控制已在 Blender 里关闭"}
            done.set()
            continue
        try:
            box["reply"] = {"ok": True, "result": api.call(command, args)}
            _note("✓ " + command)
        except api.Error as ex:
            box["reply"] = {"ok": False, "error": str(ex)}
            _note("✗ %s: %s" % (command, ex))
        except Exception as ex:
            traceback.print_exc()
            box["reply"] = {"ok": False, "error": "%s: %s" % (type(ex).__name__, ex)}
            _note("✗ %s: %s" % (command, ex))
        done.set()
    return 0.05 if running() else None


def _serve(srv, token):
    while True:
        try:
            conn, _addr = srv.accept()
        except OSError:
            return
        threading.Thread(target=_client, args=(conn, token), daemon=True).start()


def _client(conn, token):
    with conn:
        f = conn.makefile("rwb")
        for line in f:
            try:
                req = json.loads(line.decode("utf-8"))
                if not isinstance(req, dict):
                    raise ValueError
                wait = float(req.get("timeout", 600))
            except Exception:
                reply = {"ok": False, "error": "bad JSON"}
            else:
                live = _state["token"]      # a connection opened before "AI control" was switched off dies with it
                if live != token or not secrets.compare_digest(str(req.get("token", "")), token):
                    reply = {"ok": False, "error": "token 不对：在 Blender 里重新打开「允许 AI 控制」后再试"}
                elif req.get("command") == "ping":
                    reply = {"ok": True, "result": {"blender": bpy.app.version_string, "lfsim": True}}
                else:
                    reply = _run_on_main(req.get("command"), req.get("args") or {}, wait, token)
            try:
                f.write((json.dumps(reply, ensure_ascii=False, default=str) + "\n").encode("utf-8"))
                f.flush()
            except OSError:
                return


def start(port=DEFAULT_PORT):
    if running():
        return _state["port"]
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    for p in [port] + list(range(port + 1, port + 10)):
        try:
            srv.bind(("127.0.0.1", p))
            break
        except OSError:
            continue
    else:
        srv.close()
        raise RuntimeError("端口 %d–%d 都被占用了" % (port, port + 9))
    srv.listen(4)
    token = secrets.token_urlsafe(24)
    _state.update(server=srv, port=srv.getsockname()[1], token=token)
    _write_config(_state["port"], token)
    _state["thread"] = threading.Thread(target=_serve, args=(srv, token), daemon=True)
    _state["thread"].start()
    if not bpy.app.timers.is_registered(_pump):
        bpy.app.timers.register(_pump, first_interval=0.05, persistent=True)
    _note("开始监听 127.0.0.1:%d" % _state["port"])
    return _state["port"]


def stop():
    srv = _state["server"]
    _state["server"] = None
    if srv is not None:
        try:
            srv.close()
        except Exception:
            pass
    try:
        os.remove(config_path())
    except Exception:
        pass
    _state["token"] = None
    if bpy.app.timers.is_registered(_pump):
        bpy.app.timers.unregister(_pump)
    while True:                              # queued commands must not run when AI control is turned on again
        try:
            _c, _a, box, done = _jobs.get_nowait()
        except queue.Empty:
            break
        box["reply"] = {"ok": False, "error": "AI 控制已在 Blender 里关闭"}
        done.set()
    _note("已关闭")


def mcp_config():
    """The JSON to paste into an AI app's MCP settings."""
    import sys
    from .. import paths
    script = os.path.join(paths.ROOT, "mcp", "lfsim_mcp.py")
    py = sys.executable if os.path.basename(sys.executable).lower().startswith("python") else "python3"
    return json.dumps({"mcpServers": {"lfsim": {"command": py, "args": [script]}}}, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

def _on_toggle(wm, context):
    try:
        if wm.lfsim_ai_control:
            start()
        else:
            stop()
    except Exception as ex:
        wm["lfsim_ai_control"] = False
        print("LFSim bridge:", ex)


class LFSIM_OT_copy_mcp_config(bpy.types.Operator):
    bl_idname = "lfsim.copy_mcp_config"
    bl_label = "复制 MCP 配置"
    bl_description = "Copy the settings to paste into your AI app (Claude Desktop, Cursor, …)"

    def execute(self, context):
        context.window_manager.clipboard = mcp_config()
        from .. import i18n
        i18n.report(self, {'INFO'}, "已复制：贴到 AI 应用的 MCP 设置里，然后重启那个应用")
        return {'FINISHED'}


def draw(layout, context):
    """The 「AI 控制」 sub-panel."""
    wm = context.window_manager
    col = layout.column(align=True)
    col.prop(wm, "lfsim_ai_control", text="允许 AI 控制", icon='LINKED' if running() else 'UNLINKED')
    if running():
        col.label(text="只在本机 127.0.0.1:%d；关掉就断开" % _state["port"], icon='LOCKED')
        col.operator("lfsim.copy_mcp_config", icon='COPYDOWN')
        for line in recent()[-3:]:
            col.label(text=line)
    else:
        col.label(text="让 AI 帮你搭场景、出图。先存文件。", icon='INFO')


class LFSIM_PT_ai(bpy.types.Panel):
    bl_order = 4
    bl_parent_id = "LFSIM_PT_overview"
    bl_label = "AI 控制"
    bl_options = {'DEFAULT_CLOSED'}
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "LFSim"

    def draw(self, context):
        draw(self.layout, context)


@bpy.app.handlers.persistent
def _on_load(_dummy=None):
    """A file can carry the ticked box, but opening a file never starts the bridge by itself
    (a file from someone else must not open a door): untick it if nothing is listening."""
    wm = bpy.context.window_manager
    if wm is not None and bool(wm.get("lfsim_ai_control")) != running():
        wm["lfsim_ai_control"] = running()     # the box shows what is really listening


classes = (LFSIM_OT_copy_mcp_config, LFSIM_PT_ai)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.WindowManager.lfsim_ai_control = bpy.props.BoolProperty(
        name="允许 AI 控制", default=False, update=_on_toggle,
        description="Let an AI app on this computer drive LFSim through the LFSim MCP server (local only)")
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    stop()
    if bpy.app.timers.is_registered(_pump):
        bpy.app.timers.unregister(_pump)
    del bpy.types.WindowManager.lfsim_ai_control
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
