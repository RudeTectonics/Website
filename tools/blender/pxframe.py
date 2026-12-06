"""Modelling in the city's frame (three.js: x east, y up, z south / +Z = principal façade) on top of pxkit.

Blender is Z-up with the principal façade on −Y; the glTF exporter converts Blender (x, y, z) to
three.js (x, z, −y). These helpers take three.js coordinates so asset scripts read like the app code.
"""
from __future__ import annotations

import math
from typing import Sequence

import bpy  # noqa: F401  (must precede bmesh / mathutils)
import bmesh
from mathutils import Matrix, Vector

import pxkit as K


def b(x: float, y: float, z: float) -> tuple[float, float, float]:
    """three.js point → Blender point"""
    return (x, -z, y)


def tb(name: str, x0: float, y0: float, z0: float, x1: float, y1: float, z1: float, role: str, bevel: float = 0.0) -> bpy.types.Object:
    """Axis-aligned box between two corners, in three.js coordinates."""
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    za, zb = sorted((z0, z1))
    return K.box(name, (xb - xa, zb - za, yb - ya), ((xa + xb) / 2, -(za + zb) / 2, ya), role, bevel=bevel)


def tprism(name: str, outline_xz: Sequence[Sequence[float]], y0: float, y1: float, role: str, bevel: float = 0.0) -> bpy.types.Object:
    """Vertical extrusion of an outline given as three.js (x, z) points."""
    pts = [(x, -z) for x, z in outline_xz]
    # pxkit.prism wants counter-clockwise in Blender XY
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    if area < 0:
        pts = pts[::-1]
    return K.prism(name, pts, y0, y1, role, bevel=bevel)


def quad(name: str, corners: Sequence[Sequence[float]], role: str) -> bpy.types.Object:
    """A single quad (or n-gon) from three.js points (thin elements: water sheets, light lines, glass)."""
    bm = bmesh.new()
    vs = [bm.verts.new(b(*p)) for p in corners]
    bm.faces.new(vs)
    return K.mesh_object(name, bm, role)


def cyl(name: str, x: float, y0: float, z: float, r: float, h: float, role: str, seg: int = 12, axis: str = "y") -> bpy.types.Object:
    """Cylinder; axis 'y' vertical, 'z' along the façade normal (three.js)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r, radius2=r, depth=h)
    if axis == "z":
        bmesh.ops.rotate(bm, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
        bmesh.ops.translate(bm, vec=Vector(b(x, y0, z)), verts=bm.verts)
    else:
        bmesh.ops.translate(bm, vec=Vector(b(x, y0 + h / 2, z)), verts=bm.verts)
    return K.mesh_object(name, bm, role)


def panel_wall(
    name: str,
    axis: str,
    plane: float,
    u0: float,
    u1: float,
    y0: float,
    y1: float,
    outward: float,
    pw: float = 2.44,
    ph: float = 1.22,
    joint: float = 0.022,
    depth: float = 0.3,
    tie_holes: bool = True,
) -> list[bpy.types.Object]:
    """
    A cast-in-place concrete wall built as formwork panels: each pour panel is its own slab with a 22 mm
    V-joint between, so the joints are geometry and catch light; lead-plugged tie holes (6 per panel) are
    small bronze-grey discs just proud of the face. `axis` 'x' = wall runs along x at z = plane;
    'z' = along z at x = plane. `outward` = +1/−1 the side the face looks to.
    """
    objs: list[bpy.types.Object] = []
    bm = bmesh.new()
    holes = bmesh.new()
    nu = max(1, round((u1 - u0) / pw))
    nv = max(1, round((y1 - y0) / ph))
    du = (u1 - u0) / nu
    dv = (y1 - y0) / nv
    for i in range(nu):
        for j in range(nv):
            a0 = u0 + i * du + joint / 2
            a1 = u0 + (i + 1) * du - joint / 2
            c0 = y0 + j * dv + (joint / 2 if j > 0 else 0)
            c1 = y0 + (j + 1) * dv - (joint / 2 if j < nv - 1 else 0)
            if axis == "x":
                lo = (a0, c0, plane - (depth if outward > 0 else 0))
                hi = (a1, c1, plane + (0 if outward > 0 else depth))
            else:
                lo = (plane - (depth if outward > 0 else 0), c0, a0)
                hi = (plane + (0 if outward > 0 else depth), c1, a1)
            _box_into(bm, lo, hi)
            if tie_holes:
                for hu in (0.25, 0.75):
                    for hv in (0.2, 0.5, 0.8):
                        u = a0 + (a1 - a0) * hu
                        v = c0 + (c1 - c0) * hv
                        _disc_into(holes, axis, plane + outward * 0.004, u, v, 0.016, outward)
    # a backing slab fills the joints (so they read as shadowed grooves, not gaps)
    if axis == "x":
        _box_into(bm, (u0, y0, plane - outward * 0.012 - (depth if outward > 0 else 0) * 0.5), (u1, y1, plane - outward * 0.012 + (0 if outward > 0 else depth) * 0.5))
    else:
        _box_into(bm, (plane - outward * 0.012 - (depth if outward > 0 else 0) * 0.5, y0, u0), (plane - outward * 0.012 + (0 if outward > 0 else depth) * 0.5, y1, u1))
    objs.append(K.mesh_object(name, bm, "concrete_cast"))
    if tie_holes:
        objs.append(K.mesh_object(name + "_ties", holes, "metal_dark"))
    return objs


def _box_into(bm: bmesh.types.BMesh, lo: Sequence[float], hi: Sequence[float]) -> None:
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    xs, ys, zs = sorted((x0, x1)), sorted((y0, y1)), sorted((z0, z1))
    r = bmesh.ops.create_cube(bm, size=1.0)
    vs = r["verts"]
    bmesh.ops.scale(bm, vec=Vector((xs[1] - xs[0], zs[1] - zs[0], ys[1] - ys[0])), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(((xs[0] + xs[1]) / 2, -(zs[0] + zs[1]) / 2, (ys[0] + ys[1]) / 2)), verts=vs)


def box_into(bm: bmesh.types.BMesh, lo: Sequence[float], hi: Sequence[float]) -> None:
    _box_into(bm, lo, hi)


def _disc_into(bm: bmesh.types.BMesh, axis: str, plane: float, u: float, v: float, r: float, outward: float) -> None:
    res = bmesh.ops.create_circle(bm, cap_ends=True, cap_tris=False, segments=8, radius=r)
    vs = res["verts"]
    if axis == "x":
        # face normal along three z (Blender −y)
        bmesh.ops.rotate(bm, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=vs)
        bmesh.ops.translate(bm, vec=Vector(b(u, v, plane)), verts=vs)
    else:
        bmesh.ops.rotate(bm, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=vs)
        bmesh.ops.translate(bm, vec=Vector(b(plane, v, u)), verts=vs)
    for f in {f for vv in vs for f in vv.link_faces}:
        n = f.normal
        want = Vector((0, -outward, 0)) if axis == "x" else Vector((outward, 0, 0))
        if n.dot(want) < 0:
            f.normal_flip()


def stairs(name: str, x0: float, x1: float, z_top: float, y_top: float, y_bottom: float, riser: float = 0.15, tread: float = 0.42, landing_every: int = 18, landing: float = 2.4, role: str = "travertine") -> tuple[bpy.types.Object, float]:
    """A straight flight descending toward −z (north) from (z_top, y_top) to y_bottom. Returns (object, z_bottom)."""
    bm = bmesh.new()
    n = round((y_top - y_bottom) / riser)
    rh = (y_top - y_bottom) / n
    z = z_top
    y = y_top
    for k in range(n):
        y -= rh
        run = tread + (landing if (k + 1) % landing_every == 0 and k < n - 1 else 0)
        # each tread is a solid block down to the bottom level (no gaps beneath)
        _box_into(bm, (x0, y_bottom - 0.3, z), (x1, y, z - run))
        z -= run
    return K.mesh_object(name, bm, role), z
