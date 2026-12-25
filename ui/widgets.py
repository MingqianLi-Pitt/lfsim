# SPDX-License-Identifier: GPL-3.0-or-later
"""Small layout helpers shared by the panels."""


def fold(layout, idname, title, closed=True, icon='NONE'):
    """Collapsible section inside a panel (Blender 4.1+).

    Returns the body layout, or None while the section is folded: check before drawing into it."""
    try:
        head, body = layout.panel(idname, default_closed=closed)
        head.label(text=title, icon=icon)
        return body
    except AttributeError:  # pragma: no cover
        layout.label(text=title, icon=icon)
        return layout
