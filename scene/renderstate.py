# SPDX-License-Identifier: GPL-3.0-or-later
"""Temporary render settings for meter and environment renders (restored afterwards)."""

from contextlib import contextmanager

# Blender 5: the output's media type (image / multilayer / video) limits which file formats can be
# set, so it is saved, set and restored first.
IMG_KEYS = ("media_type", "file_format", "color_mode", "color_depth")


def save_image_format(im):
    return {k: getattr(im, k) for k in IMG_KEYS if hasattr(im, k)}


def set_image_format(im, file_format, color_depth=None, color_mode=None):
    """Set an output format whatever the user had (a video or multilayer EXR output included).
    Returns what to give restore_image_format."""
    saved = save_image_format(im)
    if hasattr(im, "media_type"):
        im.media_type = 'IMAGE'
    im.file_format = file_format
    if color_mode is not None:
        im.color_mode = color_mode
    if color_depth is not None:
        im.color_depth = color_depth
    return saved


@contextmanager
def png_output(scene, percentage=None):
    """Write 8-bit PNGs for the time of the block (at percentage of the resolution when given),
    then put the user's output settings back."""
    r = scene.render
    saved = (r.filepath, r.resolution_percentage, save_image_format(r.image_settings))
    try:
        if percentage is not None:
            r.resolution_percentage = percentage
        set_image_format(r.image_settings, 'PNG', '8')
        yield r
    finally:
        r.filepath, r.resolution_percentage = saved[0], saved[1]
        restore_image_format(r.image_settings, saved[2])


def restore_image_format(im, saved):
    for k in IMG_KEYS:
        if k in saved:
            try:
                setattr(im, k, saved[k])
            except Exception:
                pass


class _RenderState:
    """Save and restore the render settings that meter renders change."""

    KEYS_RENDER = ("resolution_x", "resolution_y", "resolution_percentage", "filepath",
                   "use_compositing", "use_sequencer", "use_border", "film_transparent",
                   "use_motion_blur")
    KEYS_CYC = ("samples", "use_denoising", "use_adaptive_sampling", "max_bounces", "diffuse_bounces",
                "glossy_bounces", "transmission_bounces", "volume_bounces", "transparent_max_bounces",
                "caustics_reflective", "caustics_refractive", "texture_limit_render")
    # measuring needs light levels, not detail: fewer bounces of the expensive kinds
    METER_PROFILE = {"max_bounces": 8, "diffuse_bounces": 3, "glossy_bounces": 2, "transmission_bounces": 4,
                     "volume_bounces": 0, "transparent_max_bounces": 8, "caustics_reflective": False,
                     "caustics_refractive": False, "texture_limit_render": '1024'}

    def __init__(self, scene, hide_splats=True):
        self.scene = scene
        self.hide_splats = hide_splats
        self.hidden = []

    def __enter__(self):
        sc = self.scene
        r = sc.render
        self.r = {k: getattr(r, k) for k in self.KEYS_RENDER if hasattr(r, k)}
        self.i = save_image_format(r.image_settings)
        self.c = {k: getattr(sc.cycles, k) for k in self.KEYS_CYC if hasattr(sc.cycles, k)}
        self.persist = r.use_persistent_data
        self.engine = r.engine
        self.camera = sc.camera
        try:
            self._apply()
        except Exception:
            self.__exit__(None, None, None)     # a failure half way must not leave the user's settings changed
            raise
        return self

    def _apply(self):
        sc = self.scene
        r = sc.render
        r.engine = 'CYCLES'
        r.use_compositing = False
        r.use_sequencer = False
        r.use_border = False
        r.film_transparent = False
        r.use_motion_blur = False
        r.resolution_percentage = 100
        set_image_format(r.image_settings, 'OPEN_EXR', '32', 'RGBA')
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
        if self.hide_splats:
            # a captured splat is only a backdrop: its brightness is not measured light, it must not
            # reach a meter (see splatsite)
            self.hidden = [o for o in sc.objects if o.get("lfsim_role") == "SITE_SPLAT" and not o.hide_render]
            for o in self.hidden:
                o.hide_render = True
        from . import camera as lfcam
        lfcam.SUSPEND += 1
        self.suspended = True
        if sc.camera is not None and lfcam.is_lfsim(sc.camera.data):
            lfcam.push_params(sc.camera.data)

    def __exit__(self, *a):
        sc = self.scene
        r = sc.render
        for o in self.hidden:
            try:
                o.hide_render = False
            except ReferenceError:
                pass
        self.hidden = []
        sc.camera = self.camera
        from . import camera as lfcam
        if getattr(self, "suspended", False):
            self.suspended = False
            lfcam.SUSPEND = max(0, lfcam.SUSPEND - 1)
        if sc.camera is not None and lfcam.is_lfsim(sc.camera.data):
            lfcam.push_params(sc.camera.data)
        r.engine = self.engine
        for k, v in self.r.items():
            try:
                setattr(r, k, v)
            except Exception:
                pass
        restore_image_format(r.image_settings, self.i)
        for k, v in self.c.items():
            try:
                setattr(sc.cycles, k, v)
            except Exception:
                pass
        r.use_persistent_data = self.persist
