# SPDX-License-Identifier: GPL-3.0-or-later
"""Small 3D vector, used by the core when Blender's mathutils is not there
(plain-Python tests and tools). Inside Blender the core uses mathutils."""
import math

try:
    from mathutils import Vector  # noqa: F401
except ImportError:
    class Vector(tuple):
        def __new__(cls, v):
            return tuple.__new__(cls, (float(v[0]), float(v[1]), float(v[2])))

        x = property(lambda s: s[0])
        y = property(lambda s: s[1])
        z = property(lambda s: s[2])

        def __add__(s, o): return Vector((s[0] + o[0], s[1] + o[1], s[2] + o[2]))
        def __sub__(s, o): return Vector((s[0] - o[0], s[1] - o[1], s[2] - o[2]))
        def __mul__(s, k): return Vector((s[0] * k, s[1] * k, s[2] * k))
        __rmul__ = __mul__
        def __neg__(s): return Vector((-s[0], -s[1], -s[2]))
        def dot(s, o): return s[0] * o[0] + s[1] * o[1] + s[2] * o[2]

        def cross(s, o):
            return Vector((s[1] * o[2] - s[2] * o[1], s[2] * o[0] - s[0] * o[2], s[0] * o[1] - s[1] * o[0]))

        @property
        def length(s): return math.sqrt(s.dot(s))

        def normalized(s):
            n = s.length
            return Vector((0, 0, 0)) if n == 0 else s * (1.0 / n)
