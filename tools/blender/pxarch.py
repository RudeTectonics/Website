"""
PARALLAX architectural helpers on top of pxkit (Blender 5.x, `bpy` module).

Everything is built into one bmesh per asset through `Builder`, one material slot per pxkit role, and
turned into a single object by `Builder.finalize`. Conventions follow pxkit exactly:

- metres, Blender Z-up, origin at the centre of the footprint at ground level, entrance façade facing -Y;
- materials are roles named PX_<role>;
- UV0 is in world metres. Faces built by `loft` (curtain walls, curved or twisted surfaces) carry a
  *developed* façade UV: u = arc length along the plan outline (counter-clockwise, so it increases in the
  same direction as pxkit.uv_world_box on planar walls), v = world height. Every other face is box-projected
  exactly like pxkit.uv_world_box. The app's interior-mapping glazing therefore sees continuous metres
  around curved and faceted plans, floors every 4 m in v;
- AO goes into the colour attribute "AO" (pxkit.bake_ao) after `fit_subdivide` has refined the mesh as far
  as the triangle budget allows.

Outlines ("rings") are lists of (x, y) in counter-clockwise order (outward normal = (dy, -dx)).
"""
from __future__ import annotations

import math
from typing import Callable, Sequence

import bpy  # noqa: F401  (must precede bmesh / mathutils)
import bmesh
from mathutils import Vector

import pxkit as px

Ring = list  # list[tuple[float, float]]
FLOOR = 4.0  # floor-to-floor height assumed by the app's interior mapping


# ----------------------------------------------------------------------------- 2D outlines


def rect(w: float, d: float, cx: float = 0.0, cy: float = 0.0) -> Ring:
    return [(cx - w / 2, cy - d / 2), (cx + w / 2, cy - d / 2), (cx + w / 2, cy + d / 2), (cx - w / 2, cy + d / 2)]


def rounded_rect(w: float, d: float, r: float, seg: int = 3, cx: float = 0.0, cy: float = 0.0) -> Ring:
    r = min(r, w / 2 - 1e-3, d / 2 - 1e-3)
    if r <= 1e-3 or seg < 1:
        return rect(w, d, cx, cy)
    pts = []
    for ccx, ccy, a0 in ((w / 2 - r, -d / 2 + r, -90), (w / 2 - r, d / 2 - r, 0), (-w / 2 + r, d / 2 - r, 90), (-w / 2 + r, -d / 2 + r, 180)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append((cx + ccx + r * math.cos(a), cy + ccy + r * math.sin(a)))
    return pts


def chamfer_rect(w: float, d: float, c: float, cx: float = 0.0, cy: float = 0.0) -> Ring:
    return [(cx + x, cy + y) for x, y in (
        (-w / 2 + c, -d / 2), (w / 2 - c, -d / 2), (w / 2, -d / 2 + c), (w / 2, d / 2 - c),
        (w / 2 - c, d / 2), (-w / 2 + c, d / 2), (-w / 2, d / 2 - c), (-w / 2, -d / 2 + c))]


def notched_rect(w: float, d: float, n: float, cx: float = 0.0, cy: float = 0.0) -> Ring:
    """Rectangle with square re-entrant (notched) corners of depth n — 12 points, front edge first."""
    hw, hd = w / 2, d / 2
    return [(cx + x, cy + y) for x, y in (
        (-hw + n, -hd), (hw - n, -hd), (hw - n, -hd + n), (hw, -hd + n), (hw, hd - n), (hw - n, hd - n),
        (hw - n, hd), (-hw + n, hd), (-hw + n, hd - n), (-hw, hd - n), (-hw, -hd + n), (-hw + n, -hd + n))]


def circle(r: float, n: int, phase: float = -math.pi / 2, cx: float = 0.0, cy: float = 0.0) -> Ring:
    return [(cx + r * math.cos(phase + 2 * math.pi * i / n), cy + r * math.sin(phase + 2 * math.pi * i / n)) for i in range(n)]


def superellipse(a: float, b: float, p: float, n: int, phase: float = -math.pi / 2) -> Ring:
    pts = []
    for i in range(n):
        t = phase + 2 * math.pi * i / n
        c, s = math.cos(t), math.sin(t)
        pts.append((a * math.copysign(abs(c) ** (2 / p), c), b * math.copysign(abs(s) ** (2 / p), s)))
    return pts


def xform(ring: Ring, s: float = 1.0, sx: float = 1.0, sy: float = 1.0, rot: float = 0.0, dx: float = 0.0, dy: float = 0.0) -> Ring:
    c, sn = math.cos(rot), math.sin(rot)
    out = []
    for x, y in ring:
        x, y = x * s * sx, y * s * sy
        out.append((x * c - y * sn + dx, x * sn + y * c + dy))
    return out


def lerp_ring(a: Ring, b: Ring, t: float) -> Ring:
    return [(ax + (bx - ax) * t, ay + (by - ay) * t) for (ax, ay), (bx, by) in zip(a, b)]


def edge_normal(p, q):
    dx, dy = q[0] - p[0], q[1] - p[1]
    L = math.hypot(dx, dy) or 1.0
    return dy / L, -dx / L


def offset(ring: Ring, d: float, limit: float = 3.0) -> Ring:
    """Mitred offset of a closed CCW outline; d > 0 grows it."""
    n = len(ring)
    out = []
    for i in range(n):
        p0, p1, p2 = ring[i - 1], ring[i], ring[(i + 1) % n]
        n1, n2 = edge_normal(p0, p1), edge_normal(p1, p2)
        mx, my = n1[0] + n2[0], n1[1] + n2[1]
        L = math.hypot(mx, my)
        if L < 1e-6:
            mx, my, L = n1[0], n1[1], 1.0
        mx, my = mx / L, my / L
        cosh = max(mx * n1[0] + my * n1[1], 1.0 / limit)
        out.append((p1[0] + mx * d / cosh, p1[1] + my * d / cosh))
    return out


def signed_area(ring: Ring) -> float:
    return 0.5 * sum(ring[i][0] * ring[(i + 1) % len(ring)][1] - ring[(i + 1) % len(ring)][0] * ring[i][1] for i in range(len(ring)))


def ccw(ring: Ring) -> Ring:
    return list(ring) if signed_area(ring) >= 0 else list(reversed(ring))


def vertex_normals(ring: Ring) -> list:
    n = len(ring)
    res = []
    for i in range(n):
        n1, n2 = edge_normal(ring[i - 1], ring[i]), edge_normal(ring[i], ring[(i + 1) % n])
        x, y = n1[0] + n2[0], n1[1] + n2[1]
        L = math.hypot(x, y) or 1.0
        res.append((x / L, y / L))
    return res


def perimeter(ring: Ring) -> float:
    return sum(math.dist(ring[i], ring[(i + 1) % len(ring)]) for i in range(len(ring)))


def bbox(ring: Ring):
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    return min(xs), min(ys), max(xs), max(ys)


def at_param(ring: Ring, t: float):
    """Point, unit tangent and outward normal at arc-length fraction t (wraps) of a closed outline."""
    n = len(ring)
    lens = [math.dist(ring[i], ring[(i + 1) % n]) for i in range(n)]
    P = sum(lens)
    s = (t % 1.0) * P
    for i, L in enumerate(lens):
        if s <= L or i == n - 1:
            p, q = ring[i], ring[(i + 1) % n]
            f = min(max(s / L if L else 0.0, 0.0), 1.0)
            tx, ty = (q[0] - p[0]) / (L or 1), (q[1] - p[1]) / (L or 1)
            return (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f), (tx, ty), (ty, -tx)
        s -= L
    raise AssertionError


def edge_samples(ring: Ring, spacing: float, margin: float = 0.0, min_len: float = 0.0, ends: bool = False):
    """Evenly spaced stations along each edge of an outline: [(x, y, tx, ty, nx, ny, edge_index)].
    Edges shorter than min_len are skipped. `ends` includes stations at the margins."""
    out = []
    n = len(ring)
    for i in range(n):
        p, q = ring[i], ring[(i + 1) % n]
        L = math.dist(p, q)
        if L < max(min_len, 1e-6):
            continue
        tx, ty = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        span = L - 2 * margin
        if span < 0:
            continue
        k = max(1, int(round(span / spacing)))
        if ends:
            ts = [margin + span * j / k for j in range(k + 1)]
        else:
            ts = [margin + span * (j + 0.5) / k for j in range(k)]
        for s in ts:
            out.append((p[0] + tx * s, p[1] + ty * s, tx, ty, ty, -tx, i))
    return out


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ----------------------------------------------------------------------------- builder


class Builder:
    """Accumulates role-tagged faces in one bmesh."""

    def __init__(self):
        self.bm = bmesh.new()
        self.uvl = self.bm.loops.layers.uv.new("UVMap")
        self.flag = self.bm.faces.layers.int.new("px_dev_uv")
        self.roles: list[str] = []

    # -- primitives
    def mi(self, role: str) -> int:
        if role not in px.ROLES:
            raise KeyError(role)
        if role not in self.roles:
            self.roles.append(role)
        return self.roles.index(role)

    def verts(self, pts3):
        return [self.bm.verts.new(p) for p in pts3]

    def face(self, verts, role: str, uvs=None, smooth: bool = False):
        f = self.bm.faces.new(verts)
        f.material_index = self.mi(role)
        f.smooth = smooth
        if uvs is not None:
            for lp, uv in zip(f.loops, uvs):
                lp[self.uvl].uv = uv
            f[self.flag] = 1
        return f

    def poly(self, pts3, role: str):
        return self.face(self.verts(pts3), role)

    def face_out(self, pts3, role: str, want, uvs=None):
        """Face whose normal is flipped, if needed, to agree with direction `want`."""
        pts = [Vector(p) for p in pts3]
        n = Vector((0.0, 0.0, 0.0))
        for k in range(len(pts)):
            a, b = pts[k], pts[(k + 1) % len(pts)]
            n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
        if n.dot(Vector(want)) < 0:
            pts.reverse()
            uvs = list(reversed(uvs)) if uvs else uvs
        return self.face(self.verts([tuple(p) for p in pts]), role, uvs)

    # -- lofts
    def loft(self, rings3, role, cap_top: str | None = None, cap_bottom: str | None = None, smooth: bool = False,
             developed_uv: bool = True, closed: bool = True):
        """Skin a stack of rings with equal point counts. `role` is a role name or f(segment, edge) -> role|None.
        Rings are 3D point lists; for vertical towers each ring is CCW seen from above, bottom first."""
        grid = [self.verts(r) for r in rings3]
        n = len(rings3[0])
        ne = n if closed else n - 1
        us = []
        for r in rings3:
            acc = [0.0]
            for i in range(ne):
                a, b = r[i], r[(i + 1) % n]
                acc.append(acc[-1] + math.dist(a[:2], b[:2]) if developed_uv else 0.0)
            us.append(acc)
        faces = []
        for j in range(len(rings3) - 1):
            for i in range(ne):
                rl = role(j, i) if callable(role) else role
                if rl is None:
                    continue
                i2 = (i + 1) % n
                vs = [grid[j][i], grid[j][i2], grid[j + 1][i2], grid[j + 1][i]]
                uvs = None
                z = (rings3[j][i][2], rings3[j][i2][2], rings3[j + 1][i2][2], rings3[j + 1][i][2])
                if developed_uv and max(z) - min(z) > 1e-4:  # horizontal ledges keep box UVs
                    uvs = [(us[j][i], z[0]), (us[j][i + 1], z[1]), (us[j + 1][i + 1], z[2]), (us[j + 1][i], z[3])]
                if vs[2] is vs[1] or vs[3] is vs[0]:
                    continue
                faces.append(self.face(vs, rl, uvs, smooth))
        if cap_top:
            self.face(list(grid[-1]), cap_top)
        if cap_bottom:
            self.face(list(reversed(grid[0])), cap_bottom)
        return faces

    def prism(self, ring: Ring, z0: float, z1: float, role, top: str | None = None, bottom: str | None = None,
              smooth: bool = False, developed_uv: bool = False):
        return self.loft([[(x, y, z0) for x, y in ring], [(x, y, z1) for x, y in ring]], role, top, bottom, smooth, developed_uv)

    def stack(self, levels: Sequence[tuple[float, Ring]], role, top: str | None = None, bottom: str | None = None,
              smooth: bool = False, developed_uv: bool = True):
        """Loft through (z, ring2d) levels (same point count)."""
        return self.loft([[(x, y, z) for x, y in r] for z, r in levels], role, top, bottom, smooth, developed_uv)

    def annulus(self, outer: Ring, inner: Ring, z: float, role: str, up: bool = True):
        """Flat strip between two outlines of equal point count (ledges, soffits, light lines)."""
        n = len(outer)
        o = self.verts([(x, y, z) for x, y in outer])
        i_ = self.verts([(x, y, z) for x, y in inner])
        for k in range(n):
            k2 = (k + 1) % n
            vs = [o[k], o[k2], i_[k2], i_[k]]
            self.face(vs if up else list(reversed(vs)), role)

    def band(self, ring: Ring, z0: float, z1: float, out: float, role: str, inner: float = 0.0, top: bool = True, bottom: bool = True):
        """Projecting slab edge / cornice hugging an outline (the inner face is hidden in the body)."""
        o, i_ = offset(ring, out), offset(ring, inner) if inner else ring
        self.prism(o, z0, z1, role)
        if top:
            self.annulus(o, i_, z1, role, up=True)
        if bottom:
            self.annulus(o, i_, z0, role, up=False)

    def obox(self, cx: float, cy: float, z0: float, z1: float, ax: float, ay: float, la: float, lb: float, role: str,
             top: bool = True, bottom: bool = False):
        """Box oriented with its first axis along (ax, ay)."""
        bx, by = -ay, ax
        ring = [(cx + ax * a * la / 2 + bx * b * lb / 2, cy + ay * a * la / 2 + by * b * lb / 2) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        self.prism(ring, z0, z1, role, role if top else None, role if bottom else None)

    def box(self, cx: float, cy: float, z0: float, sx: float, sy: float, sz: float, role: str, rot: float = 0.0,
            top: bool = True, bottom: bool = True):
        self.obox(cx, cy, z0, z0 + sz, math.cos(rot), math.sin(rot), sx, sy, role, top, bottom)

    def beam(self, p0, p1, w: float, d: float, nrm, role: str, caps: bool = True, flat: bool = False):
        """Straight member between two 3D points; width w across, depth d along `nrm` (outward).
        flat=True emits only the outward face (far LODs)."""
        p0, p1 = Vector(p0), Vector(p1)
        ax = (p1 - p0).normalized()
        n = Vector(nrm)
        n = (n - ax * n.dot(ax)).normalized()
        sd = n.cross(ax).normalized()  # (side, n, ax) right-handed
        if flat:
            o = n * (d / 2)
            pts = [p0 - sd * w / 2 + o, p0 + sd * w / 2 + o, p1 + sd * w / 2 + o, p1 - sd * w / 2 + o]
            # outward normal must be +n
            e1, e2 = pts[1] - pts[0], pts[3] - pts[0]
            if e1.cross(e2).dot(n) < 0:
                pts.reverse()
            self.poly(pts, role)
            return
        sec = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        r0 = [tuple(p0 + sd * a * w / 2 + n * b * d / 2) for a, b in sec]
        r1 = [tuple(p1 + sd * a * w / 2 + n * b * d / 2) for a, b in sec]
        self.loft([r0, r1], role, role if caps else None, role if caps else None, developed_uv=False)

    def column(self, cx: float, cy: float, z0: float, z1: float, r0: float, r1: float, role: str, seg: int = 12, top: bool = True):
        self.loft([[(x, y, z0) for x, y in circle(r0, seg, cx=cx, cy=cy)], [(x, y, z1) for x, y in circle(r1, seg, cx=cx, cy=cy)]],
                  role, role if top else None, None, smooth=True, developed_uv=False)

    def blob(self, cx: float, cy: float, z: float, rx: float, rz: float, role: str, subdiv: int = 1):
        """Soft canopy mass (tree crowns in sky gardens)."""
        tmp = bmesh.new()
        bmesh.ops.create_icosphere(tmp, subdivisions=subdiv, radius=1.0)
        for f in tmp.faces:
            vs = self.verts([(cx + v.co.x * rx, cy + v.co.y * rx, z + v.co.z * rz) for v in f.verts])
            self.face(vs, role, smooth=True)
        tmp.free()

    # -- output
    def tris(self) -> int:
        return sum(len(f.verts) - 2 for f in self.bm.faces)

    def finalize(self, name: str) -> bpy.types.Object:
        bm = self.bm
        bm.normal_update()
        for f in bm.faces:
            if f[self.flag]:
                continue
            nrm = f.normal
            ax = max(range(3), key=lambda i: abs(nrm[i]))
            for lp in f.loops:
                p = lp.vert.co
                if ax == 2:
                    u, v = p.x, p.y
                elif ax == 0:
                    u, v = p.y * (1 if nrm.x > 0 else -1), p.z
                else:
                    u, v = p.x * (-1 if nrm.y > 0 else 1), p.z
                lp[self.uvl].uv = (u, v)
        bm.faces.layers.int.remove(self.flag)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for r in self.roles:
            me.materials.append(px.mat(r))
        self.bm = None
        return px.link(bpy.data.objects.new(name, me))


# ----------------------------------------------------------------------------- shared assemblies


def lobby(B: Builder, ring: Ring, near: bool, h: float = 8.0, recess: float = 3.0, canopy_w: float = 12.0,
          canopy_d: float = 5.0, canopy_z: float = 5.0, core: float = 0.38, plinth: float = 0.15,
          soffit: str | None = "metal_alu", glass: str | None = None, mullion: float = 3.0, door: bool = True,
          entry_x: float = 0.0):
    """Street-level base under a tower whose body (outline `ring` at z=h) starts at height h.

    Double-height glass_clear lobby set back `recess` behind the tower line, lit interior (travertine floor,
    ceiling cove lines in light_warm, travertine core, granite desk), soffit light line under the overhang,
    entrance canopy with a light line and a revolving door on the -Y façade. Far LODs keep only the
    recessed glass (glass_dark) and the soffit."""
    inner = offset(ring, -recess)
    x0, y0, x1, y1 = bbox(ring)
    # plinth / paving step
    B.prism(offset(ring, 0.6), 0.0, plinth, "granite_dark", top="granite_dark")
    gl = glass or ("glass_clear" if near else "glass_dark")
    B.prism(inner, plinth, h, gl)
    if soffit:
        B.annulus(ring, inner, h, soffit, up=False)
        B.annulus(offset(ring, -recess * 0.45), offset(ring, -recess * 0.45 - 0.35), h - 0.03, "light_warm", up=False)
    if not near:
        return inner
    # interior
    B.annulus(inner, offset(inner, -0.02), plinth + 0.01, "travertine")  # threshold line (keeps the floor edge crisp)
    B.poly([(x, y, plinth + 0.02) for x, y in offset(inner, -0.02)], "travertine")
    B.poly([(x, y, h - 0.05) for x, y in reversed(offset(inner, -0.02))], "metal_alu")  # ceiling seen from inside
    ix0, iy0, ix1, iy1 = bbox(inner)
    # linear ceiling light lines inside the inscribed rectangle (reads calmly on any plan)
    sw, sd = (ix1 - ix0) * 0.66, (iy1 - iy0) * 0.66
    nl = max(2, int(sd / 3.2))
    for k in range(nl):
        yy = (iy0 + iy1) / 2 - sd / 2 + sd * (k + 0.5) / nl
        B.box((ix0 + ix1) / 2, yy, h - 0.1, sw, 0.22, 0.04, "light_warm", top=False)
    cw, cd = (ix1 - ix0) * core, (iy1 - iy0) * core
    ccx, ccy = (ix0 + ix1) / 2, (iy0 + iy1) / 2 + (iy1 - iy0) * 0.08
    B.box(ccx, ccy, plinth, cw, cd, h - plinth - 0.06, "travertine", top=False, bottom=False)
    B.box(ccx, ccy - cd / 2 - 0.02, 0.2 + plinth, cw * 0.55, 0.06, 0.08, "light_warm", top=False, bottom=False)  # core base reveal
    B.box(ccx, ccy - cd / 2 - 4.0, plinth, min(6.0, cw * 0.6), 1.0, 1.05, "granite_dark")  # reception desk
    # vertical mullions on the lobby glass
    for (x, y, tx, ty, nx, ny, _) in edge_samples(inner, mullion, margin=0.0, ends=True):
        B.obox(x + nx * 0.16, y + ny * 0.16, plinth, h, nx, ny, 0.18, 0.1, "metal_dark", top=False)  # outside the glass line
    # entrance on the front (-Y)
    ex = entry_x
    fy = _front_y(inner, ex)
    ty0 = _front_y(ring, ex)
    depth = (fy - ty0) + canopy_d
    cy = fy - depth / 2
    B.box(ex, cy, canopy_z, canopy_w, depth, 0.35, "metal_dark")
    # soffit: two slim light lines along the canopy edges, one across the front
    for sx in (-1, 1):
        B.box(ex + sx * (canopy_w / 2 - 0.5), cy, canopy_z - 0.02, 0.12, depth - 1.0, 0.02, "light_warm", top=False)
    B.box(ex, cy - depth / 2 + 0.5, canopy_z - 0.02, canopy_w - 1.0, 0.12, 0.02, "light_warm", top=False)
    if door:
        # bronze portal + revolving drum
        pw, ph = min(7.0, canopy_w - 0.6), 4.2
        for sx in (-1, 1):
            B.box(ex + sx * pw / 2, fy, plinth, 0.4, 0.6, ph, "metal_bronze")
        B.box(ex, fy, plinth + ph, pw + 0.4, 0.6, 0.45, "metal_bronze")
        B.column(ex, fy, plinth, plinth + 2.7, 1.7, 1.7, "glass_clear", seg=16, top=False)
        B.column(ex, fy, plinth + 2.7, plinth + 3.0, 1.8, 1.8, "metal_bronze", seg=16)
    return inner


def _front_y(ring: Ring, x: float = 0.0) -> float:
    """y of the outline where it crosses the vertical line at x on the -Y side."""
    best = None
    n = len(ring)
    for i in range(n):
        (x0, y0), (x1, y1) = ring[i], ring[(i + 1) % n]  # noqa: E501
        if (x0 - x) * (x1 - x) <= 0 and x0 != x1:
            t = (x - x0) / (x1 - x0)
            y = y0 + (y1 - y0) * t
            if best is None or y < best:
                best = y
    return best if best is not None else min(p[1] for p in ring)


# ----------------------------------------------------------------------------- LOD processing


def _subdiv_tris(me, max_len: float) -> int:
    bm = bmesh.new()
    bm.from_mesh(me)
    for _ in range(8):
        long = [e for e in bm.edges if e.calc_length() > max_len]
        if not long:
            break
        bmesh.ops.subdivide_edges(bm, edges=long, cuts=1, use_grid_fill=True)
    t = sum(len(f.verts) - 2 for f in bm.faces)
    bm.free()
    return t


def fit_subdivide(obj, budget: int, candidates=(3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 16.0, 24.0, 32.0, 48.0)) -> float | None:
    """Refine for AO at the smallest edge length (≥3 m) that keeps the mesh inside `budget` triangles."""
    for c in candidates:
        if _subdiv_tris(obj.data, c) <= budget:
            px.subdivide_long_edges(obj, c)
            return c
    return None


def tri_count(obj) -> int:
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def bake_ao_open(obj, samples: int = 32, distance: float = 8.0, transparent=("glass_clear",)) -> None:
    """pxkit.bake_ao, but see-through roles neither occlude nor receive: lobbies and lanterns behind
    glass_clear keep open-sky AO. Their own vertices get AO = 1."""
    me = obj.data
    idx = {i for i, m in enumerate(me.materials) if m and m.name[3:] in transparent}
    moved = set()
    for p in me.polygons:
        if p.material_index in idx:
            moved.update(p.vertices)
    for v in moved:
        me.vertices[v].co.z -= 50000.0
    px.bake_ao([obj], samples=samples, distance=distance, max_edge=None)
    attr = me.color_attributes["AO"]
    for v in moved:
        me.vertices[v].co.z += 50000.0
        attr.data[v].color = (1.0, 1.0, 1.0, 1.0)
    _fill_buried(me, attr)
    me.update()


def _fill_buried(me, attr, thr: float = 0.03, iters: int = 8) -> None:
    """Vertices that end up inside another member (fin roots, slab edges) bake black and would smear
    darkness across the visible face they bound; give them the mean of their visible neighbours."""
    ao = [d.color[0] for d in attr.data]
    nb = [[] for _ in ao]
    for e in me.edges:
        a, b = e.vertices
        nb[a].append(b)
        nb[b].append(a)
    bad = {i for i, v in enumerate(ao) if v < thr}
    for _ in range(iters):
        fixed = {}
        for i in bad:
            good = [ao[j] for j in nb[i] if j not in bad]
            if good:
                fixed[i] = sum(good) / len(good)
        if not fixed:
            break
        for i, v in fixed.items():
            ao[i] = v
        bad -= set(fixed)
    for i in range(len(ao)):
        c = ao[i]
        attr.data[i].color = (c, c, c, 1.0)


def process_lod(obj, path: str, near: bool, budget: int, ao_samples: int = 32) -> dict:
    """AO + export + meshopt. Returns stats."""
    edge = None
    if near:
        edge = fit_subdivide(obj, budget)
    else:
        # far: triangulate only (no refinement); AO kept for a consistent COLOR_0 attribute
        me = obj.data
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
        bm.to_mesh(me)
        bm.free()
    bake_ao_open(obj, samples=ao_samples if near else 16, distance=8.0)
    tris = tri_count(obj)
    px.export_glb(path, [obj])
    px.optimize_glb(path)
    return {"tris": tris, "ao_edge": edge}
