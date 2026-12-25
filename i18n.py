# SPDX-License-Identifier: GPL-3.0-or-later
"""Chinese and English interface.

The code is written in Chinese. When Blender's interface language is not
Chinese, everything the user reads goes through one table
(data/i18n_en.json): property names and tooltips, panel and button labels,
messages, and exported plans. Strings with numbers in them are matched by
their template ("已导出到 %s" → "Exported to %s"). Object and material names
stay as they are, because the code finds them by name.

The language is chosen when the add-on loads: after changing Blender's
language, restart Blender (or disable and re-enable LFSim).
"""

import json
import os
import re

import bpy

_CJK = re.compile(r"[\u3400-\u9fff\uff00-\uffef\u3000-\u303f]")
_SPEC = re.compile(r"%(?:\([^)]*\))?[-+ #0]*\d*(?:\.\d+)?[sdifgexXrc%]")
_EN = None
_TEMPLATES = []      # (regex, English template with %s)
_FRAGMENTS = []      # (Chinese fragment, English fragment), longest first, for HTML
_CACHE = {}
ENGLISH = False


def _load():
    global _EN
    if _EN is not None:
        return
    p = os.path.join(os.path.dirname(__file__), "data", "i18n_en.json")
    try:
        with open(p, "r", encoding="utf-8") as fh:
            _EN = json.load(fh)
    except Exception as ex:
        print("LFSim i18n:", ex)
        _EN = {}
    frags = {}
    for zh, en in _EN.items():
        parts_zh = _SPEC.split(zh.replace("%%", "\0"))
        parts_en = _SPEC.split(en.replace("%%", "\0"))
        if len(parts_zh) > 1:
            rx = "".join(re.escape(p.replace("\0", "%")) + ("(.+?)" if i < len(parts_zh) - 1 else "")
                         for i, p in enumerate(parts_zh))
            _TEMPLATES.append((re.compile(rx, re.S), _SPEC.sub("%s", en.replace("%%", "\0")).replace("\0", "%%")))
        if len(parts_zh) == len(parts_en):
            for a, b in zip(parts_zh, parts_en):
                a, b = a.replace("\0", "%"), b.replace("\0", "%")
                if _CJK.search(a):
                    frags[a] = b
    _TEMPLATES.sort(key=lambda t: -len(t[0].pattern))
    _FRAGMENTS.extend(sorted(frags.items(), key=lambda kv: -len(kv[0])))


def decide():
    """English unless Blender's interface language is Chinese."""
    global ENGLISH
    try:
        loc = bpy.app.translations.locale or ""
    except Exception:
        loc = ""
    loc = os.environ.get("LFSIM_LANG", loc)     # "zh" or "en" to force one
    ENGLISH = not loc.lower().startswith("zh")
    if ENGLISH:
        _load()
    return ENGLISH


def tr(s):
    """Translate one interface string (no-op in Chinese)."""
    if not ENGLISH or not isinstance(s, str) or not s or not _CJK.search(s):
        return s
    r = _CACHE.get(s)
    if r is not None:
        return r
    r = _EN.get(s)
    if r is None:
        r = s
        for rx, en in _TEMPLATES:
            m = rx.fullmatch(s)
            if m:
                try:
                    r = en % tuple(tr(g) for g in m.groups())
                except (TypeError, ValueError):
                    continue
                break
    if _CJK.search(r):
        r = _fragments(r)
    if len(_CACHE) > 20000:
        _CACHE.clear()
    _CACHE[s] = r
    return r


def _fragments(text):
    for zh, en in _FRAGMENTS:
        if zh in text:
            text = text.replace(zh, en)
    return text


def report(op, kind, message):
    """op.report() with the message translated (Blender does not let a subclass override report)."""
    return op.report(kind, tr(message))


def html(doc):
    """Translate a finished HTML page fragment by fragment."""
    if not ENGLISH or not _CJK.search(doc):
        return doc
    return _fragments(doc).replace('lang="zh"', 'lang="en"')


# ---------------------------------------------------------------------------
# Properties: names, descriptions and enum items are fixed when created
# ---------------------------------------------------------------------------

_ITEM_REFS = []      # Blender needs dynamic enum strings kept alive


def _items(items):
    out = []
    for it in items:
        if isinstance(it, tuple) and len(it) >= 2:
            it = (it[0], tr(it[1]), tr(it[2]) if len(it) > 2 else "") + tuple(it[3:])
        out.append(it)
    return out


def _wrap_items(fn):
    def items(self, context):
        r = _items(fn(self, context) or [])
        _ITEM_REFS.append(r)
        if len(_ITEM_REFS) > 200:
            del _ITEM_REFS[:100]
        return r
    return items


def _wrap_prop(fn):
    def prop(*a, **kw):
        if ENGLISH:
            for k in ("name", "description"):
                if k in kw:
                    kw[k] = tr(kw[k])
            it = kw.get("items")
            if callable(it):
                kw["items"] = _wrap_items(it)
            elif isinstance(it, (list, tuple)):
                kw["items"] = _items(it)
        return fn(*a, **kw)
    prop.__name__ = fn.__name__
    return prop


_PROPS = ("BoolProperty", "IntProperty", "FloatProperty", "StringProperty", "EnumProperty",
          "FloatVectorProperty", "IntVectorProperty", "BoolVectorProperty")
_ORIGINAL = {}


def patch_props():
    """Called before the add-on's modules are imported."""
    import bpy.props as P
    for n in _PROPS:
        if n not in _ORIGINAL:
            _ORIGINAL[n] = getattr(P, n)
            setattr(P, n, _wrap_prop(_ORIGINAL[n]))


def unpatch_props():
    import bpy.props as P
    for n, fn in _ORIGINAL.items():
        setattr(P, n, fn)
    _ORIGINAL.clear()


# ---------------------------------------------------------------------------
# Layouts: every text= passes through tr()
# ---------------------------------------------------------------------------

_SUB = {"row", "column", "box", "split", "grid_flow", "column_flow", "menu_pie"}
_TEXT = {"label", "operator", "prop", "prop_enum", "menu", "operator_menu_enum", "prop_search", "popover",
         "prop_menu_enum", "operator_enum", "prop_tabs_enum", "template_list"}


class Layout:
    __slots__ = ("_l",)

    def __init__(self, layout):
        object.__setattr__(self, "_l", layout)

    def __getattr__(self, k):
        a = getattr(self._l, k)
        if k in _SUB:
            return lambda *x, **kw: Layout(a(*x, **kw))
        if k == "panel":
            def panel(*x, **kw):
                head, body = a(*x, **kw)
                return Layout(head), (Layout(body) if body is not None else None)
            return panel
        if k in _TEXT:
            def call(*x, **kw):
                if "text" in kw:
                    kw["text"] = tr(kw["text"])
                return a(*x, **kw)
            return call
        return a

    def __setattr__(self, k, v):
        setattr(self._l, k, v)


class _Self:
    """Stands in for a panel/menu/operator in draw(): same attributes, translated layout."""
    __slots__ = ("_o",)

    def __init__(self, o):
        object.__setattr__(self, "_o", o)

    def __getattr__(self, k):
        if k == "layout":
            return Layout(self._o.layout)
        return getattr(self._o, k)

    def __setattr__(self, k, v):
        setattr(self._o, k, v)


def _wrap_draw(fn):
    def draw(self, context):
        return fn(_Self(self), context)
    return draw


def _wrap_draw_item(fn):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index=0, flt_flag=0):
        return fn(self, context, Layout(layout), data, item, icon, active_data, active_propname, index)
    return draw_item


def wrap_header(fn):
    """For functions appended to Blender's own headers and menus."""
    if not ENGLISH:
        return fn
    return _wrap_draw(fn)


def prepare_class(cls):
    """Translate a class's labels and wrap its draw functions before registration."""
    if not ENGLISH or cls.__dict__.get("_lfsim_i18n"):
        return
    for k in ("bl_label", "bl_description"):
        v = cls.__dict__.get(k)
        if isinstance(v, str):
            setattr(cls, k, tr(v))
    if "bl_description" not in cls.__dict__ and isinstance(cls.__doc__, str) and _CJK.search(cls.__doc__):
        cls.bl_description = tr(cls.__doc__.strip())
    for name in ("draw", "draw_header"):
        if name in cls.__dict__ and issubclass(cls, (bpy.types.Panel, bpy.types.Menu, bpy.types.Operator)):
            setattr(cls, name, _wrap_draw(cls.__dict__[name]))
    if "draw_item" in cls.__dict__:
        cls.draw_item = _wrap_draw_item(cls.__dict__["draw_item"])
    cls._lfsim_i18n = True
