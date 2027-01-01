"""LFSim: large format and film pre-production simulator for Blender/Cycles.

Layers (each imports only from the layers above it in this list):

  core/    calculation, no Blender: units, optics, sun and sky model,
           exposure arithmetic, planning rules, OSM/terrain and weather data
  scene/   Blender data: camera, exposure state, lights, meter, sky, site,
           people, film and ground-glass previews, shots, project, library
  export/  shooting plan, shot sheets, contact sheets, time sweep
  ui/      sidebar panels (one module per numbered panel), overview,
           new-project wizard, newcomer help
  agent/   commands for an AI or a script (api) and the local bridge the
           LFSim MCP server talks to (off until the user switches it on)

Root modules used by every layer: i18n (Chinese UI, English translation)
and paths (where the add-on's files are).
"""

import bpy

from . import i18n
i18n.decide()
i18n.patch_props()      # property names/descriptions are translated as the modules define them
from .scene import (
    perf,
    demo,
    config,
    gravity,
    farenv,
    realism,
    humans,
    camera,
    exposure,
    sky,
    gear,
    shaping,
    meter,
    film,
    groundglass,
    site,
    scenekit,
    project,
    library,
    recipes,
    shots,
    forecast,
    haze,
    enumsnap,
    ownmodel,
    autorig,
    splatsite,
)
from .export import sweep, plan, shotsheet, compare, setup
from .ui import (
    overview,
    onboard,
    wizard,
    site_panel,
    sky_panel,
    camera_panel,
    lights_panel,
    exposure_panel,
    shots_panel,
    project_panel,
)
from .agent import bridge
i18n.unpatch_props()

SCENE = (perf, demo, config, gravity, farenv, realism, humans, camera, exposure, sky, gear, shaping, meter, film, groundglass,
         site, scenekit, project, library, recipes, shots, forecast, haze, enumsnap, ownmodel, autorig, splatsite)
EXPORT = (sweep, plan, shotsheet, compare, setup)
UI = (overview, onboard, wizard, site_panel, sky_panel, camera_panel, lights_panel, exposure_panel, shots_panel, project_panel)
AGENT = (bridge,)
MODULES = SCENE + EXPORT + UI + AGENT


@bpy.app.handlers.persistent
def _on_load(_dummy):
    try:
        gear.db(reload=True)
    except Exception as ex:
        print("LFSim: gear database:", ex)
    # files saved by v0.4 and earlier carry a Blender camera shift that
    # doubled rise/shift in renders: re-push every LFSim camera
    try:
        for cam in bpy.data.cameras:
            if camera.is_lfsim(cam):
                camera.push_params(cam)
    except Exception as ex:
        print("LFSim: camera refresh:", ex)


def _sweep_stale_classes():
    """A failed reload can leave classes behind; clear them so register() starts clean."""
    for base in (bpy.types.Operator, bpy.types.Panel, bpy.types.Menu, bpy.types.UIList, bpy.types.PropertyGroup):
        for c in list(base.__subclasses__()):
            if c.__name__.startswith(("LFSIM_", "LFSim", "VIEW3D_MT_lfsim")) and getattr(c, "is_registered", False):
                try:
                    bpy.utils.unregister_class(c)
                except Exception:
                    pass


def register():
    _sweep_stale_classes()
    for m in MODULES:
        for c in getattr(m, "classes", ()):
            onboard.add_help_header(c)
            i18n.prepare_class(c)
        m.register()
    bpy.app.handlers.load_post.append(_on_load)


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    for m in reversed(MODULES):
        try:
            m.unregister()
        except Exception as ex:
            print("LFSim: unregister %s: %s" % (m.__name__, ex))
