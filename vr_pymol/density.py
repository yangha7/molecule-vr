"""Electron density as a mesh of line segments.

PyMOL contours a map with `isomesh`: on every plane of the map's grid, in
all three directions, it draws the contour line at the chosen level, which
gives the "chicken wire" a crystallographer expects. Its VRML2 export writes
every piece of that wire as a `Cylinder` with a `Sphere` at each end (a
"sausage", as its ray tracer draws them). As triangles that is far too much
for a headset -- 264,000 segments for hemoglobin would be several million
triangles -- but the segments themselves are cheap to draw as lines, so this
module reads the two end points of each cylinder back out of the file and
drops the rest.

Coordinates are in Angstroms, in the frame the file was exported in (the
atoms' own, see `pymol_bridge.mesh_export.export_wrl`).
"""

import re

import numpy as np

_FLOAT = r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)"
# One mesh segment, as PyMOL writes it: a Transform that moves a Cylinder
# (which VRML defines along +Y, centred on the origin) to the segment's
# midpoint and turns it by `rotation` (axis x y z, angle in radians).
_SEGMENT_RE = re.compile(
    rf"translation {_FLOAT} {_FLOAT} {_FLOAT}\s+"
    rf"rotation {_FLOAT} {_FLOAT} {_FLOAT} {_FLOAT}\s+"
    rf"children \[\s*Shape \{{\s*geometry Cylinder \{{\s*radius {_FLOAT}\s+height {_FLOAT}"
)


def segments_from_wrl(path):
    """The mesh segments in the VRML2 file at `path`.

    Returns `(points, segments)`: `points` is an (N, 3) float32 array and
    `segments` an (M, 2) uint32 array of indices into it, one row per
    segment. End points shared by several segments (the wire is made of
    closed loops, and loops on different planes meet) appear once.
    """
    with open(path) as f:
        rows = _SEGMENT_RE.findall(f.read())
    if not rows:
        return np.zeros((0, 3), np.float32), np.zeros((0, 2), np.uint32)
    values = np.array(rows, dtype=np.float64)
    centre = values[:, 0:3]
    axis = values[:, 3:6]
    angle = values[:, 6]
    height = values[:, 8]

    # Rodrigues' rotation of the cylinder's own direction, +Y, about `axis`.
    norm = np.linalg.norm(axis, axis=1, keepdims=True)
    axis = np.divide(axis, norm, out=np.zeros_like(axis), where=norm > 0)
    y = np.array([0.0, 1.0, 0.0])
    cos = np.cos(angle)[:, None]
    sin = np.sin(angle)[:, None]
    direction = y * cos + np.cross(axis, y) * sin + axis * (axis @ y)[:, None] * (1 - cos)
    half = direction * (height[:, None] / 2)
    ends = np.concatenate([centre - half, centre + half])  # all the starts, then all the ends

    # Weld: PyMOL writes six decimals, and the two segments that meet at a
    # point compute it from different midpoints, so they agree to about
    # 1e-5 A, not exactly. Rounding to 1e-3 A (the precision of a PDB file)
    # merges them.
    keys = np.round(ends * 1000).astype(np.int64)
    _, first, inverse = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    points = ends[first].astype(np.float32)
    count = len(rows)
    inverse = inverse.reshape(-1)
    segments = np.stack([inverse[:count], inverse[count:]], axis=1).astype(np.uint32)
    return points, segments[segments[:, 0] != segments[:, 1]]
