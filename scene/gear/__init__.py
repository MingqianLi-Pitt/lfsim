# SPDX-License-Identifier: GPL-3.0-or-later
"""Gear: the gear library, light rigs (head + modifier + gels + stand), reflectors and the in-frame check.

Parts (each imports only what it needs):
  catalog     the gear library (built-in + your own), menus, presets
  output      what a light puts out: power, colour, calibration, render energy
  lightprops  the light's settings and what happens when one changes
  rig         modifier and stand geometry in the scene
  placement   placing and aiming lights and reflectors, finding them
  info        plain-words summaries and the in-frame check
  gearops     operators and registration
"""
# the public interface of this package: what the rest of LFSim and the tests use
from .catalog import (  # noqa: F401
    DB_FILE,
    _ENUM_CACHE,
    user_db_path,
    db,
    gear_enum,
    head,
    modifier,
    is_flash,
    light_name,
)
from .output import (  # noqa: F401
    gel_loss_and_mired,
    reference_output,
    effective_cct,
    bicolour_factor,
    light_colour,
    lamp_kelvin,
    current_output,
    geometry_key,
    update_light,
)
from .rig import (  # noqa: F401
    gear_collection,
    proxy_collection,
    proxy_mesh_for,
    build_stand,
    reflector_material,
)
from .placement import (  # noqa: F401
    subject_point,
    place,
    lfsim_lights,
    reflectors,
)
from .info import (  # noqa: F401
    frame_check,
    ROLE_NAMES,
    light_summary,
    modifier_summary,
)
from .gearops import (  # noqa: F401
    classes,
    register,
    unregister,
)
