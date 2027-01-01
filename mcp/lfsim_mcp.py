#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""LFSim MCP server: lets an AI app (Claude Desktop, Cursor, any MCP client)
drive LFSim in a running Blender.

Standard library only; runs on any Python 3.8+ (Blender's own Python works).
The AI app starts it; it talks MCP over stdin/stdout and forwards each tool
call to the LFSim bridge inside Blender (127.0.0.1, token from
~/.lfsim/bridge.json). In Blender: LFSim sidebar → overview → 「AI 控制」 →
switch on 「允许 AI 控制」.

Add to your AI app's MCP settings (the 「复制 MCP 配置」 button gives this):
  {"mcpServers": {"lfsim": {"command": "python3", "args": ["/path/to/lfsim/mcp/lfsim_mcp.py"]}}}
"""
import base64
import json
import os
import socket
import sys
import time

PROTOCOL = "2025-06-18"
VERSION = "1.6.0"

# ---------------------------------------------------------------------------
# talking to Blender
# ---------------------------------------------------------------------------


class BridgeError(Exception):
    pass


def _bridge_conf():
    p = os.path.join(os.path.expanduser("~"), ".lfsim", "bridge.json")
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        raise BridgeError("Blender 里还没打开 LFSim 的「允许 AI 控制」。请让用户：打开 Blender → 侧边栏 LFSim → "
                          "总览下面的「AI 控制」→ 勾上「允许 AI 控制」。")


def send(command, args=None, timeout=600):
    conf = _bridge_conf()
    req = {"token": conf["token"], "command": command, "args": args or {}, "timeout": timeout}
    try:
        with socket.create_connection((conf.get("host", "127.0.0.1"), int(conf["port"])), timeout=10) as s:
            s.settimeout(timeout + 15)
            s.sendall((json.dumps(req, ensure_ascii=False) + "\n").encode("utf-8"))
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
    except (ConnectionRefusedError, socket.timeout, OSError) as ex:
        raise BridgeError("连不上 Blender (%s)。Blender 开着吗？「允许 AI 控制」还勾着吗？" % ex)
    rep = json.loads(buf.decode("utf-8"))
    if not rep.get("ok"):
        raise BridgeError(rep.get("error", "未知错误"))
    return rep.get("result")


# ---------------------------------------------------------------------------
# tools
# ---------------------------------------------------------------------------

POSITION = {
    "type": "object",
    "description": ("Where to put it. Either absolute metres {x, y} (+x east, +y north; origin = the searched place) "
                    "or relative {relative_to: name, distance: m, angle: deg, angle_from: 'front'|'camera'|'north'}. "
                    "angle_from 'front': 0 = straight in front of the reference (where a person faces / camera looks), "
                    "+ = to its left. 'camera': 0 = from the camera side, + = camera right. 'north': compass bearing. "
                    "Height: 'height' = metres above the ground there (default 0; camera 1.4), or 'z' = absolute."),
    "properties": {
        "x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"},
        "relative_to": {"type": "string"}, "distance": {"type": "number"}, "angle": {"type": "number"},
        "angle_from": {"type": "string", "enum": ["front", "camera", "north"]}, "height": {"type": "number"},
    },
}


def obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required)}


S, N, B, I = {"type": "string"}, {"type": "number"}, {"type": "boolean"}, {"type": "integer"}

TOOLS = [
    ("status", "What is in the scene now: place, date/time and sun, camera (lens, movements, focus), people, lights, "
               "reflectors, exposure, meter readings, saved shots, warnings and the suggested next step. "
               "Call this first and after changes.", obj({})),
    ("list_presets", "Preset names to use in other tools: formats, lenses, lights, modifiers, reflectors, "
                     "reflector_faces, stands, panels, films, weather, filters, gels, looks.",
     obj({"kind": dict(S, description="one group, or 'all'")})),
    ("new_project", "Start a new project in the open Blender file (replaces the current LFSim setup). "
                    "place = address, 'lat, lon' or a map link; the real site then downloads in the background "
                    "(poll site_status).",
     obj({"title": S, "place": S, "location_name": S, "format": dict(S, description="4X5, 5X7, 8X10, 6X9 …"),
          "lens": dict(S, description="lens preset, e.g. GEN_150"), "film": S, "person": S,
          "height": dict(N, description="person height m"), "date": dict(S, description="YYYY-MM-DD"),
          "hour": N, "download_site": B})),
    ("find_place", "Set the place (sun, sky, time zone, site centre) from an address, 'lat, lon' or a map link.",
     obj({"query": S}, ["query"])),
    ("import_site", "Download real buildings, trees, roads and terrain around the place. Runs in the background; "
                    "this tool waits up to wait_s seconds for it, then poll site_status.",
     obj({"radius": dict(N, description="m, default 250"), "terrain": B, "winter": dict(B, description="bare trees"),
          "wait_s": dict(N, description="seconds to wait, default 90")})),
    ("site_status", "Progress of import_site: idle / running / done / error.", obj({})),
    ("set_time", "Date, time and weather. jump: NOON | GOLDEN | SUNSET | BLUE goes straight to that light. "
                 "use_forecast fetches the forecast and sets weather FORECAST: sun and sky light then follow the "
                 "forecast's direct and diffuse irradiance for whatever date and hour is set. air (sunny skies): "
                 "CLEAN | NORMAL | HAZY | VERY_HAZY.",
     obj({"date": S, "hour": dict(N, description="0–24, 15.5 = 15:30"), "weather": dict(S, description="see list_presets weather"),
          "use_forecast": B, "jump": S, "air": dict(S, enum=["CLEAN", "NORMAL", "HAZY", "VERY_HAZY"])})),
    ("set_building_height", "Correct one site building's height (metres, or floors).",
     obj({"name": S, "height": N, "floors": I}, ["name"])),
    ("add_person", "Add a person standing on the ground.",
     obj({"name": S, "height": dict(N, description="m"), "position": POSITION,
          "face_toward": dict(S, description="'camera' or an object name"),
          "pose": dict(S, enum=["STAND", "WALK", "LOOKUP", "ARMS_UP"]),
          "clothes": dict(S, enum=["LIGHT", "MID", "DARK", "GOWN", "STATUE"])})),
    ("move", "Move anything: person, camera, light, reflector, meter point, prop. People stay on the ground, "
             "unless you give z or height (sitting, on a step): then they keep that height (hold_height).",
     obj({"name": S, "position": POSITION}, ["name", "position"])),
    ("set_person", "hold_height=true for a sitting, kneeling or raised person: keeps its height above the ground "
                   "when moved instead of falling to the surface below. face_target: an Empty at the face, or the "
                   "armature plus face_bone (head or eye bone); meters, light aim and focus then follow it.",
     obj({"name": S, "hold_height": B, "face_target": S, "face_bone": S})),
    ("turn", "Turn a person or prop to face 'camera', an object, or a compass bearing (0 = north, 90 = east).",
     obj({"name": S, "face_toward": S, "bearing": N}, ["name"])),
    ("delete", "Delete an object (a light goes with its stand and modifier).", obj({"name": S}, ["name"])),
    ("set_person_look", "How people look: MANNEQUIN (fastest), SCULPT (true skin brightness) or REAL (needs MPFB).",
     obj({"name": S, "look": dict(S, enum=["MANNEQUIN", "SCULPT", "REAL"])})),
    ("set_camera", "Place and set up the view camera. aim_at levels the camera at a target (a person = her face); "
                   "focus_on focuses there. movements in mm / degrees: front_rise front_shift front_tilt front_swing "
                   "rear_rise rear_shift rear_tilt rear_swing. plane_of_focus_on_ground: Scheimpflug tilt so the "
                   "ground is sharp. three_point_focus: three names to lie in the plane of focus.",
     obj({"position": POSITION, "aim_at": S, "focus_on": S, "format": S,
          "orientation": dict(S, enum=["LANDSCAPE", "PORTRAIT"]), "lens": S, "focal_length": N, "max_aperture": N,
          "image_circle": N, "max_bellows": N, "rear_cell_only": B,
          "movements": {"type": "object", "additionalProperties": {"type": "number"}},
          "focus_distance": N, "plane_of_focus_on_ground": B,
          "three_point_focus": {"type": "array", "items": S}})),
    ("add_light", "Add a light on a stand, aimed at a subject's face. azimuth: 0 = from the camera side, "
                  "+ = camera right; elevation deg; distance m. Or give position. Presets from list_presets.",
     obj({"preset": dict(S, description="e.g. cob_300, studio_500, speedlight"), "modifier": S, "subject": S,
          "azimuth": N, "elevation": N, "distance": N, "stand": S, "power_stops": dict(N, description="0 = full power, -1 = half"),
          "cct": dict(N, description="K"), "position": POSITION})),
    ("set_light", "Change a light: preset, modifier, stand, position, or any of label kind (FLASH/CONTINUOUS) ws gn "
                  "watts lux_1m cct cct_min cct_max beam emit_w emit_h source_size power_min power_stops gel1 gel2, "
                  "emitter (LED/TUNGSTEN/HMI/RGB; tungsten gets warmer when dimmed), warm_output (bi-colour output "
                  "at the warm end), rgb_mode (CCT/COLOR), rgb_color [r,g,b] 0–1, tint_gm (CC, + = green).",
     {"type": "object", "properties": {"name": S, "preset": S, "modifier": S, "stand": S, "position": POSITION},
      "required": ["name"], "additionalProperties": True}),
    ("add_reflector", "Add a reflector near a subject, turned to bounce the sun (bounce='sun') or a light (its name).",
     obj({"subject": S, "reflector": S, "face": dict(S, description="WHITE SILVER GOLD …"), "azimuth": N,
          "elevation": N, "distance": N, "bounce": S})),
    ("add_flag_or_silk", "Silk, flag or V-flat; with light given it goes between that light and the subject.",
     obj({"panel": dict(S, description="see list_presets panels"), "light": S, "subject": S})),
    ("add_hazer", "Fog machine: fill the set (a box, default 8×8×3.5 m around the person) with haze so light beams "
                  "show. visibility_m: light haze 30–50, visible beams 10–20, thick smoke 2–5. Renders and metering get "
                  "slower; metering includes the light the haze takes.",
     obj({"position": POSITION, "subject": S, "size": {"type": "array", "items": N}, "visibility_m": N})),
    ("set_hazer", "Change a fog machine's visibility_m, size [w, d, h] or position.",
     obj({"name": S, "visibility_m": N, "size": {"type": "array", "items": N}, "position": POSITION}, ["name"])),
    ("use_own_model", "Put the user's own body model (a scan or AI figure: .glb .gltf .fbx .obj .ply .vrm, a path on "
                      "this computer) on a person, at her height and place, with a face point on the skin. facing = "
                      "where the model looks in its file (NEG_Y for most glTF/FBX).",
     obj({"path": S, "name": S, "facing": dict(S, enum=["NEG_Y", "POS_Y", "POS_X", "NEG_X"])}, ["path"])),
    ("auto_rig", "Give a person's own model a skeleton with SkinTokens or UniRig installed on the user's computer "
                 "(chosen in LFSim's preferences; needs an NVIDIA GPU). Runs in the background, minutes: poll "
                 "rig_status. Afterwards the face point follows the head bone when posing.",
     obj({"name": S})),
    ("rig_status", "Progress of auto_rig for a person (running / done / failed with the tool's last log lines).",
     obj({"name": S})),
    ("import_splat", "Bring in a Gaussian-splat capture of the real location (.ply or .spz; a numbered sequence is a "
                     "4D capture) as the backdrop, levelled on its floor at x, y, z (default the 3D cursor). It is a "
                     "backdrop only: LFSim's lights don't light it, it casts and bounces nothing, meters ignore it. "
                     "floor=True adds a matte floor that bounces light (floor_reflectance 0.1 asphalt … 0.4 light stone).",
     obj({"path": S, "x": N, "y": N, "z": N, "brightness_stops": N, "floor": B, "floor_reflectance": N}, ["path"])),
    ("set_splat", "Adjust a splat location: floor_plane (0 = biggest flat part; try 1, 2 if the floor is wrong), flip, "
                  "scale (captures have no true size: set from a known length), turn_deg (to match north), floor "
                  "position x y z, brightness_stops (looks only), frame of a 4D capture, floor=True.",
     obj({"name": S, "floor_plane": I, "flip": B, "scale": N, "turn_deg": N, "x": N, "y": N, "z": N,
          "brightness_stops": N, "frame": I, "floor": B, "floor_reflectance": N}, ["name"])),
    ("set_exposure", "Film, ISO, aperture, shutter (seconds), lens filters (list), compensation (stops).",
     obj({"film": S, "iso": I, "f_number": N, "shutter_s": N, "filters": {"type": "array", "items": S}, "compensation": N})),
    ("meter", "Incident-meter every meter point (lux, suggested aperture, and the colour of the light: kelvin, "
              "green/magenta, how far from the film's balance, a suggested lens filter and gels to match lights to "
              "daylight); adds one at the first person's face if none. "
              "set_exposure_to_suggestion corrects the shutter (keep='aperture') or aperture (keep='shutter').",
     obj({"set_exposure_to_suggestion": B, "keep": dict(S, enum=["aperture", "shutter"])})),
    ("render", "Render the camera view and show it. look: FILM (with the film's colour), PHOTO (plain), "
               "FALSE (false colour in stops from mid grey), GG (ground glass, upside down). "
               "Takes seconds to minutes; use long_side 600–1000 while iterating.",
     obj({"look": dict(S, enum=["FILM", "PHOTO", "FALSE", "GG"]), "long_side": I, "file_name": S})),
    ("render_setup", "Lighting-setup picture (布光图): the set from a separate observer camera with lights, modifiers, "
                     "stands and the view camera on a tripod, framed automatically, occluding buildings hidden from "
                     "the observer only. Returns the picture(s) and a layout (positions, heights, distances) with "
                     "warnings such as a stand or tripod foot hanging over an edge. Nothing in the scene changes. "
                     "scenes/shots: names to do several at once.",
     obj({"view": dict(S, enum=["AUTO_3Q", "FRONT", "SIDE_L", "SIDE_R", "BACK", "TOP"]), "show_camera": B,
          "show_stands": B, "show_modifiers": B, "cutaway": dict(S, enum=["AUTO", "NONE"]), "long_side": I,
          "file_name": S, "scenes": {"type": "array", "items": S}, "shots": {"type": "array", "items": S}})),
    ("save_shot", "Save the current setup as a named shot (camera, lights, exposure, time).",
     obj({"name": S, "notes": S, "sheets": I, "overwrite": B}, ["name"])),
    ("switch_shot", "Restore a saved shot.", obj({"name": S}, ["name"])),
    ("export_plan", "Export the shooting plan (HTML) for this location, or all_locations.",
     obj({"all_locations": B, "previews": B})),
    ("check", "Run the pre-shoot checks and list warnings, including what does not take part in the physical "
              "simulation (ordinary cameras or lights, glowing materials, a non-LFSim sky): renders of such scenes "
              "are not exposure references.", obj({})),
    ("save_file", "Save the .blend (path needed if never saved).", obj({"path": S})),
]

INSTRUCTIONS = (
    "LFSim plans large format and film shoots in Blender: real place, real sun, real lights, a view camera with "
    "movements, metering and film looks. Typical flow: status → new_project(place=...) or find_place + import_site → "
    "set_time → add_person → set_camera(position relative to the person, aim_at, focus_on) → add_light / "
    "add_reflector → meter(set_exposure_to_suggestion=true) → render(look='FILM') and look at it → adjust → "
    "save_shot → export_plan. Positions are metres; relative placement is usually easiest "
    "(e.g. camera 4 m in front of 模特 A, lens 1.4 m up). Renders are slow: keep long_side small while iterating. "
    "Ask the user before new_project if the file already has work in it, and suggest save_file before big changes."
)


def _text(obj_):
    return {"type": "text", "text": json.dumps(obj_, ensure_ascii=False, indent=1, default=str)}


def call_tool(name, args):
    if name == "render":
        r = send("render", args, timeout=1800)
        with open(r["path"], "rb") as fh:
            png = base64.b64encode(fh.read()).decode("ascii")
        return [{"type": "image", "data": png, "mimeType": "image/png"}, _text(r)]
    if name == "render_setup":
        r = send("render_setup", args, timeout=3600)
        items = r.get("results") if isinstance(r, dict) and "results" in r else [r]
        content = []
        for it in items:
            if it.get("png") and os.path.exists(it["png"]):
                with open(it["png"], "rb") as fh:
                    content.append({"type": "image", "data": base64.b64encode(fh.read()).decode("ascii"),
                                    "mimeType": "image/png"})
        content.append(_text(r))
        return content
    if name == "import_site":
        wait = float(args.pop("wait_s", 90))
        st = send("import_site", args)
        t0 = time.time()
        while st.get("state") == "running" and time.time() - t0 < wait:
            time.sleep(2)
            st = send("site_status")
        return [_text(st)]
    if name == "new_project":
        r = send("new_project", args, timeout=900)
        return [_text(r)]
    return [_text(send(name, args))]


# ---------------------------------------------------------------------------
# MCP over stdio (JSON-RPC 2.0, one message per line)
# ---------------------------------------------------------------------------

def _reply(id_, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": id_}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    _OUT.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
    _OUT.flush()


def handle(msg):
    method = msg.get("method")
    id_ = msg.get("id")
    params = msg.get("params") or {}
    if id_ is None:          # notification
        return
    if method == "initialize":
        _reply(id_, {"protocolVersion": params.get("protocolVersion", PROTOCOL),
                     "capabilities": {"tools": {}},
                     "serverInfo": {"name": "lfsim", "version": VERSION},
                     "instructions": INSTRUCTIONS})
    elif method == "ping":
        _reply(id_, {})
    elif method == "tools/list":
        _reply(id_, {"tools": [{"name": n, "description": d, "inputSchema": s} for n, d, s in TOOLS]})
    elif method == "tools/call":
        name = params.get("name")
        if name not in {t[0] for t in TOOLS}:
            _reply(id_, error={"code": -32602, "message": "unknown tool %s" % name})
            return
        try:
            _reply(id_, {"content": call_tool(name, dict(params.get("arguments") or {}))})
        except BridgeError as ex:
            _reply(id_, {"content": [{"type": "text", "text": str(ex)}], "isError": True})
        except Exception as ex:
            _reply(id_, {"content": [{"type": "text", "text": "%s: %s" % (type(ex).__name__, ex)}], "isError": True})
    else:
        _reply(id_, error={"code": -32601, "message": "method not found: %s" % method})


# raw bytes, always UTF-8: on Windows the text streams use the local code page and break on Chinese names
_OUT = sys.stdout.buffer


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        try:
            r = send("ping")
            msg = "OK: 连上了 Blender %s 里的 LFSim" % r.get("blender", "")
        except BridgeError as ex:
            msg = "连不上：%s" % ex
        _OUT.write((msg + "\n").encode("utf-8"))
        _OUT.flush()
        return
    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8", "replace").strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            _reply(None, error={"code": -32700, "message": "parse error"})
            continue
        handle(msg)


if __name__ == "__main__":
    main()
