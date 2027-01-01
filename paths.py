# SPDX-License-Identifier: GPL-3.0-or-later
"""Where the add-on lives, whatever subpackage asks."""
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
PACKAGE = __package__          # the add-on's module name (its preferences are filed under it)


def data(*parts):
    return os.path.join(ROOT, "data", *parts)


def _version():
    try:
        with open(os.path.join(ROOT, "blender_manifest.toml"), encoding="utf-8") as fh:
            m = re.search(r'^version\s*=\s*"(\d+)\.(\d+)\.(\d+)"', fh.read(), re.M)
        return tuple(int(x) for x in m.groups())
    except (OSError, AttributeError):
        return (0, 0, 0)


VERSION = _version()
