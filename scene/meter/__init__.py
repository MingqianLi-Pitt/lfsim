# SPDX-License-Identifier: GPL-3.0-or-later
"""Virtual light meter, frame exposure analysis and calibration.

Readings are made by rendering a tiny white Lambertian sensor with Cycles, so every light, the sky,
shadows and bounce light count, the way a real incident meter sees them.

Parts (each imports only what it needs):
  bake      rendering the sensor, per-watt calibration of a light
  points    meter points, which lights are flash / continuous, person meters
  fresh     cache keys: is a reading still valid
  readings  light contributions, readings at a point, measure_all
  colour    colour temperature advice from a reading
  frame     whole-frame analysis, spot readings, zones
  ops       operators and registration
"""
# the public interface of this package: what the rest of LFSim and the tests use
from .bake import (  # noqa: F401
    SENSOR_SIZE,
    _tmp,
    _render,
    _white_material,
    irradiance_many,
    light_irradiance_per_watt,
)
from .points import (  # noqa: F401
    meter_points,
    flash_light_objects,
    artificial_light_objects,
    meter_normal,
    add_meter_point,
    sync_person_meters,
)
from .fresh import (  # noqa: F401
    PHYS_CACHE,
    state_key,
    is_fresh,
    _contrib_key,
)
from .readings import (  # noqa: F401
    measure_all,
    measure_point,
    face_ratio,
)
from .colour import (  # noqa: F401
    colour_report,
)
from .frame import (  # noqa: F401
    analyze_frame,
)
from .ops import (  # noqa: F401
    classes,
    register,
    unregister,
)
