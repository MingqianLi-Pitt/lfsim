# SPDX-License-Identifier: GPL-3.0-or-later
"""The command table the bridge and the MCP server use."""

from .cmd_base import Error
from .cmd_camera import meter, set_camera, set_exposure
from .cmd_models import auto_rig, import_splat, rig_status, set_splat, use_own_model
from .cmd_lights import add_flag_or_silk, add_hazer, add_light, add_reflector, light_info, set_hazer, set_light
from .cmd_outputs import export_plan, render, render_setup, save_shot, switch_shot
from .cmd_people import add_person, delete, move, set_person, set_person_look, turn
from .cmd_site import find_place, import_site, new_project, set_building_height, set_time, site_status
from .cmd_state import check, list_presets, save_file, status


# the commands the bridge accepts, with a one-line description each (also used by the MCP server)
COMMANDS = {
    "status": status, "list_presets": list_presets, "new_project": new_project, "find_place": find_place,
    "import_site": import_site, "site_status": site_status, "set_time": set_time,
    "set_building_height": set_building_height, "add_person": add_person, "move": move, "turn": turn,
    "delete": delete, "set_person_look": set_person_look, "set_person": set_person, "set_camera": set_camera, "add_light": add_light,
    "set_light": set_light, "light_info": light_info, "add_reflector": add_reflector,
    "add_flag_or_silk": add_flag_or_silk, "add_hazer": add_hazer, "set_hazer": set_hazer, "set_exposure": set_exposure, "meter": meter, "render": render,
    "render_setup": render_setup, "save_shot": save_shot, "switch_shot": switch_shot, "export_plan": export_plan, "check": check,
    "save_file": save_file, "use_own_model": use_own_model, "auto_rig": auto_rig, "rig_status": rig_status,
    "import_splat": import_splat, "set_splat": set_splat,
}


def call(command, args=None):
    fn = COMMANDS.get(command)
    if fn is None:
        raise Error("没有这个命令：%s" % command)
    return fn(**(args or {}))
