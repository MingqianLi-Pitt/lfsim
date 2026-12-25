# SPDX-License-Identifier: GPL-3.0-or-later
"""Temporary render settings for meter and environment renders (restored afterwards)."""


class _RenderState:
    """Save and restore the render settings that meter renders change."""

    KEYS_RENDER = ("resolution_x", "resolution_y", "resolution_percentage", "filepath",
                   "use_compositing", "use_sequencer", "use_border", "film_transparent",
                   "use_motion_blur")
    KEYS_IMG = ("file_format", "color_depth", "color_mode")
    KEYS_CYC = ("samples", "use_denoising", "use_adaptive_sampling", "max_bounces", "diffuse_bounces",
                "glossy_bounces", "transmission_bounces", "volume_bounces", "transparent_max_bounces",
                "caustics_reflective", "caustics_refractive", "texture_limit_render")
    # measuring needs light levels, not detail: fewer bounces of the expensive kinds
    METER_PROFILE = {"max_bounces": 8, "diffuse_bounces": 3, "glossy_bounces": 2, "transmission_bounces": 4,
                     "volume_bounces": 0, "transparent_max_bounces": 8, "caustics_reflective": False,
                     "caustics_refractive": False, "texture_limit_render": '1024'}

    def __init__(self, scene):
        self.scene = scene

    def __enter__(self):
        sc = self.scene
        r = sc.render
        self.r = {k: getattr(r, k) for k in self.KEYS_RENDER if hasattr(r, k)}
        self.i = {k: getattr(r.image_settings, k) for k in self.KEYS_IMG}
        self.c = {k: getattr(sc.cycles, k) for k in self.KEYS_CYC if hasattr(sc.cycles, k)}
        self.persist = r.use_persistent_data
        self.engine = r.engine
        self.camera = sc.camera
        r.engine = 'CYCLES'
        r.use_compositing = False
        r.use_sequencer = False
        r.use_border = False
        r.film_transparent = False
        r.use_motion_blur = False
        r.resolution_percentage = 100
        r.image_settings.file_format = 'OPEN_EXR'
        r.image_settings.color_mode = 'RGBA'
        r.image_settings.color_depth = '32'
        sc.cycles.use_denoising = False
        sc.cycles.use_adaptive_sampling = False
        for k, v in self.METER_PROFILE.items():
            if hasattr(sc.cycles, k):
                try:
                    setattr(sc.cycles, k, v)
                except Exception:
                    pass
        # keep the synced scene between the many small renders
        r.use_persistent_data = True
        from . import camera as lfcam
        lfcam.SUSPEND += 1
        if sc.camera is not None and lfcam.is_lfsim(sc.camera.data):
            lfcam.push_params(sc.camera.data)
        return self

    def __exit__(self, *a):
        sc = self.scene
        r = sc.render
        sc.camera = self.camera
        from . import camera as lfcam
        lfcam.SUSPEND = max(0, lfcam.SUSPEND - 1)
        if sc.camera is not None and lfcam.is_lfsim(sc.camera.data):
            lfcam.push_params(sc.camera.data)
        r.engine = self.engine
        for k, v in self.r.items():
            setattr(r, k, v)
        for k, v in self.i.items():
            try:
                setattr(r.image_settings, k, v)
            except Exception:
                pass
        for k, v in self.c.items():
            try:
                setattr(sc.cycles, k, v)
            except Exception:
                pass
        r.use_persistent_data = self.persist
