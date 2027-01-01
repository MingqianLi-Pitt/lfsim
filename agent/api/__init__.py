# SPDX-License-Identifier: GPL-3.0-or-later
"""What an AI (or a script) can ask LFSim to do. Every command takes plain values and returns a dict
that can be sent as JSON; `call(name, args)` runs one by name.

Positions are metres in the scene: +X east, +Y north, Z up (after a real site is imported the origin
is the place you searched for). Anything can be placed by coordinates, or relative to something else:
"3 m in front of Model A, 30 deg to her left, lens 1.4 m above the ground".

Angles for relative placement:
  angle_from="front"  : 0 = straight in front of the reference (where a person faces, where the
                        camera looks), + = to its left
  angle_from="camera" : 0 = from the camera side, + = camera right (as in panel 4)
  angle_from="north"  : compass bearing from the reference, 0 = north, 90 = east

Parts: cmd_base (lookups, positions, descriptions), cmd_state (status, presets, checks, saving),
cmd_site (project, place, time), cmd_people, cmd_camera (camera, exposure, metering), cmd_lights,
cmd_outputs (pictures, shots, plans), commands (the table the bridge uses).
"""
# the public interface of this package: what the rest of LFSim and the tests use
from .cmd_base import (  # noqa: F401
    Error,
    _scene,
    _obj,
)
from .cmd_state import (  # noqa: F401
    status,
    list_presets,
    check,
)
from .cmd_site import (  # noqa: F401
    new_project,
    import_site,
    set_time,
    set_building_height,
)
from .cmd_people import (  # noqa: F401
    set_person,
    add_person,
    move,
    delete,
)
from .cmd_camera import (  # noqa: F401
    set_camera,
    set_exposure,
    meter,
)
from .cmd_lights import (  # noqa: F401
    add_light,
    set_light,
    light_info,
    add_reflector,
    add_hazer,
    set_hazer,
)
from .cmd_outputs import (  # noqa: F401
    render,
    render_setup,
    save_shot,
    export_plan,
)
from .commands import (  # noqa: F401
    call,
)
from .cmd_models import (  # noqa: F401
    use_own_model,
    auto_rig,
    rig_status,
    import_splat,
    set_splat,
)
