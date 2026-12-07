"""
Phase 3 modelling library (bpy + numpy).

- MB: a mesh builder that accumulates many solids into one object, with a material index and a random value
  ("rnd", a face attribute the materials read) per face, and box-projected UVs in metres.
- Primitives: boxes (oriented), extruded polygons, lofts through rings, swept profiles, tubes.
- facade(): a real curtain wall: a glass skin, mullion fins, slab-edge bands, and the interior behind it (slabs,
  lit ceilings, cores, blinds at random heights), so glazing has depth in Cycles and in the real-time export.
- sdf_mesh(): a signed-distance field on a grid, meshed with marching cubes (scikit-image), for sculptural shells.

Local frame for buildings: +x = plan s (right), +y = plan a (forward), z up; geom.place() puts them in the plan.
"""
from __future__ import annotations

import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import geom as G  # noqa: E402


# ------------------------------------------------------------------------------------------------ mesh builder

class MB:
    def __init__(self, name):
        self.name = name
        self.V, self.F, self.M, self.R, self.S = [], [], [], [], []
        self.n = 0
        self.mats = []

    def mat(self, m):
        if m is None:
            return 0
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def add(self, verts, faces, mat=None, rnd=0.0, smooth=False):
        verts = np.asarray(verts, np.float64).reshape(-1, 3)
        k = self.mat(mat)
        for f in faces:
            self.F.append([i + self.n for i in f])
            self.M.append(k)
            self.R.append(float(rnd) if np.isscalar(rnd) else 0.0)
            self.S.append(smooth)
        if not np.isscalar(rnd):
            self.R[-len(faces):] = list(np.asarray(rnd, float))
        self.V.append(verts)
        self.n += len(verts)

    # ---- primitives
    def box(self, c, size, mat=None, rot=0.0, rnd=0.0):
        """Axis box (centre c, size (w, d, h)) rotated by rot about z."""
        w, d, h = size
        x = np.array([-1, 1, 1, -1, -1, 1, 1, -1]) * w / 2
        y = np.array([-1, -1, 1, 1, -1, -1, 1, 1]) * d / 2
        z = np.array([-1, -1, -1, -1, 1, 1, 1, 1]) * h / 2
        cr, sr = math.cos(rot), math.sin(rot)
        v = np.stack([c[0] + cr * x - sr * y, c[1] + sr * x + cr * y, c[2] + z], -1)
        self.add(v, BOX_F, mat, rnd)

    def seg_box(self, p0, p1, w, h, mat=None, up=(0, 0, 1), rnd=0.0):
        """A rectangular bar from p0 to p1 (section w x h; h along `up` projected)."""
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        t = p1 - p0
        Lg = np.linalg.norm(t)
        if Lg < 1e-6:
            return
        t /= Lg
        u = np.asarray(up, float)
        if abs(np.dot(u, t)) > 0.95:
            u = np.array([1.0, 0, 0]) if abs(t[0]) < 0.9 else np.array([0, 1.0, 0])
        a = np.cross(t, u)
        a /= np.linalg.norm(a)
        b = np.cross(a, t)
        corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        v = [p + a * (sa * w / 2) + b * (sb * h / 2) for p in (p0, p1) for sa, sb in corners]
        self.add(np.array(v), [[0, 1, 2, 3][::-1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]],
                 mat, rnd)

    def prism(self, outline, z0, z1, mat=None, cap_top=True, cap_bot=True, rnd=0.0, side_mat=None, smooth=False):
        o = np.asarray(outline, float)
        if _area(o) < 0:
            o = o[::-1]
        n = len(o)
        v = np.concatenate([np.c_[o, np.full(n, z0)], np.c_[o, np.full(n, z1)]])
        faces = [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
        self.add(v, faces, side_mat or mat, rnd, smooth)
        if cap_top:
            self.fill(np.c_[o, np.full(n, z1)], mat, up=True, rnd=rnd)
        if cap_bot:
            self.fill(np.c_[o, np.full(n, z0)], mat, up=False, rnd=rnd)

    def fill(self, ring3, mat=None, up=True, rnd=0.0):
        """Cap a closed planar ring (fan from the centroid; fine for star-shaped outlines)."""
        r = np.asarray(ring3, float)
        c = r.mean(0)
        n = len(r)
        v = np.vstack([r, c])
        faces = [[i, (i + 1) % n, n] if up else [(i + 1) % n, i, n] for i in range(n)]
        self.add(v, faces, mat, rnd)

    def ngon(self, ring3, mat=None, rnd=0.0):
        self.add(np.asarray(ring3, float), [list(range(len(ring3)))], mat, rnd)

    def loft(self, rings, mat=None, closed=True, cap_top=False, cap_bot=False, rnd=0.0, smooth=True):
        """rings: list of (n, 3) arrays with equal n."""
        R = np.asarray(rings, float)
        k, n = R.shape[:2]
        faces = []
        m = n if closed else n - 1
        for j in range(k - 1):
            for i in range(m):
                i1 = (i + 1) % n
                faces.append([j * n + i, j * n + i1, (j + 1) * n + i1, (j + 1) * n + i])
        self.add(R.reshape(-1, 3), faces, mat, rnd, smooth)
        if cap_top:
            self.fill(R[-1], mat, True, rnd)
        if cap_bot:
            self.fill(R[0], mat, False, rnd)

    def tube(self, pts, radius, mat=None, sides=8, rnd=0.0, cap=True):
        pts = np.asarray(pts, float)
        _, Nn, Bn = G.frames(pts)
        ang = np.linspace(0, 2 * math.pi, sides, endpoint=False)
        rr = np.broadcast_to(np.asarray(radius, float), (len(pts),))
        rings = [p + rr[i] * (np.cos(ang)[:, None] * Nn[i] + np.sin(ang)[:, None] * Bn[i]) for i, p in enumerate(pts)]
        self.loft(rings, mat, True, cap, cap, rnd, smooth=True)

    def sweep(self, pts, profile, mat=None, rnd=0.0, closed_profile=True, smooth=False, up=(0, 0, 1)):
        """profile: (m, 2) in the (side, up) plane of each frame."""
        pts = np.asarray(pts, float)
        prof = np.asarray(profile, float)
        rings = []
        u = np.asarray(up, float)
        for i in range(len(pts)):
            t = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
            t /= np.linalg.norm(t)
            a = np.cross(t, u)
            if np.linalg.norm(a) < 1e-6:
                a = np.array([1.0, 0, 0])
            a /= np.linalg.norm(a)
            b = np.cross(a, t)
            rings.append(pts[i] + prof[:, :1] * a + prof[:, 1:2] * b)
        self.loft(rings, mat, closed_profile, False, False, rnd, smooth)

    # ---- build
    def build(self, coll, smooth_all=False):
        if not self.V:
            return None
        V = np.concatenate(self.V).astype(np.float32)
        me = bpy.data.meshes.new(self.name)
        me.vertices.add(len(V))
        me.vertices.foreach_set("co", V.ravel())
        sizes = np.array([len(f) for f in self.F], np.int32)
        flat = np.concatenate([np.asarray(f, np.int32) for f in self.F])
        starts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32)
        me.loops.add(len(flat))
        me.loops.foreach_set("vertex_index", flat)
        me.polygons.add(len(self.F))
        me.polygons.foreach_set("loop_start", starts)
        me.polygons.foreach_set("material_index", np.asarray(self.M, np.int32))
        me.polygons.foreach_set("use_smooth", np.asarray(self.S, bool) | smooth_all)
        at = me.attributes.new("rnd", "FLOAT", "FACE")
        at.data.foreach_set("value", np.asarray(self.R, np.float32))
        # box-projected UVs in metres
        uv = me.uv_layers.new(name="UVMap")
        fv = V[flat]
        fi = np.repeat(np.arange(len(sizes)), sizes)
        p0 = V[flat[starts]]
        p1 = V[flat[starts + 1]]
        p2 = V[flat[starts + 2]]
        nrm = np.abs(np.cross(p1 - p0, p2 - p0))
        ax = np.argmax(nrm, 1)[fi]
        U = np.where(ax == 0, fv[:, 1], fv[:, 0])
        Vv = np.where(ax == 2, fv[:, 1], fv[:, 2])
        uv.data.foreach_set("uv", np.stack([U, Vv], -1).astype(np.float32).ravel())
        me.validate(clean_customdata=False)
        me.update()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        (coll or bpy.context.scene.collection).objects.link(ob)
        return ob


BOX_F = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]


def _area(o):
    x, y = o[:, 0], o[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


# ------------------------------------------------------------------------------------------------ outlines

def resample(o, step=None, count=None):
    o = np.asarray(o, float)
    seg = np.linalg.norm(np.roll(o, -1, 0) - o, axis=1)
    L = np.concatenate([[0], np.cumsum(seg)])
    total = L[-1]
    if count is None:
        count = max(8, int(round(total / step)))
    t = np.linspace(0, total, count, endpoint=False)
    oo = np.vstack([o, o[:1]])
    return np.stack([np.interp(t, L, oo[:, 0]), np.interp(t, L, oo[:, 1])], -1)


def offset(o, d):
    """Offset a closed CCW outline outward by d (miter, limited)."""
    o = np.asarray(o, float)
    if _area(o) < 0:
        o = o[::-1]
    p, n_ = np.roll(o, 1, 0), np.roll(o, -1, 0)
    e1 = o - p
    e2 = n_ - o
    n1 = np.stack([e1[:, 1], -e1[:, 0]], -1)
    n2 = np.stack([e2[:, 1], -e2[:, 0]], -1)
    n1 /= np.maximum(np.linalg.norm(n1, axis=1, keepdims=True), 1e-9)
    n2 /= np.maximum(np.linalg.norm(n2, axis=1, keepdims=True), 1e-9)
    b = n1 + n2
    b /= np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-9)
    cosh = np.clip(np.sum(b * n1, 1), 0.35, 1.0)
    return o + b * (d / cosh)[:, None]


def rrect(w, d, r, n=8):
    return G.rounded_rect(w, d, r, n)


def superellipse(w, d, e=4.0, count=96):
    t = np.linspace(0, 2 * math.pi, count, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    return np.stack([w / 2 * np.sign(c) * np.abs(c) ** (2 / e), d / 2 * np.sign(s) * np.abs(s) ** (2 / e)], -1)


def rot2(o, ang):
    c, s = math.cos(ang), math.sin(ang)
    o = np.asarray(o, float)
    return np.stack([c * o[:, 0] - s * o[:, 1], s * o[:, 0] + c * o[:, 1]], -1)


def normals2(o):
    t = np.roll(o, -1, 0) - np.roll(o, 1, 0)
    n = np.stack([t[:, 1], -t[:, 0]], -1)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


# ------------------------------------------------------------------------------------------------ curtain wall

def facade(name, coll, outline_fn, floors, M, rng, *, glass, frame, spandrel=None, mull_step=1.5, fin_depth=0.25,
           fin_w=0.07, fin_every=1, band=0.9, interior=True, lit=0.55, warmth=0.5, blinds=True, core=0.32,
           skip_fins=None, transom=False, fin_mat=None):
    """Curtain wall around outlines that may change per floor.

    outline_fn(z) -> (n, 2) closed CCW outline with the same n for every z (vertices = mullion lines).
    floors: increasing floor levels (the last one is the roof). M: material dict from mats3.
    Returns a list of objects (glass, frame, interior)."""
    gl = MB(name + "_glass")
    fr = MB(name + "_frame")
    it = MB(name + "_interior")
    rings = [np.asarray(outline_fn(z), float) for z in floors]
    n = len(rings[0])
    # glass skin between floors (spandrel band at each slab)
    for j in range(len(floors) - 1):
        z0, z1 = floors[j], floors[j + 1]
        r0, r1 = rings[j], rings[j + 1]
        zb = z0 + band * 0.55
        zt = z1 - band * 0.45
        if spandrel is not None and band > 0:
            # band: from slab-0.45*band to slab+0.55*band
            lo = np.c_[r0, np.full(n, z0 - band * 0.45 if j > 0 else z0)]
            mid = np.c_[r0 + (r1 - r0) * ((band * 0.55) / (z1 - z0)), np.full(n, zb)]
            fr.loft([lo, mid], spandrel, smooth=False)
            top = np.c_[r0 + (r1 - r0) * ((z1 - z0 - band * 0.45) / (z1 - z0)), np.full(n, zt)]
            gl.loft([mid, top], glass, smooth=False, rnd=rng.random())
            hi = np.c_[r1, np.full(n, z1)]
            fr.loft([top, hi], spandrel, smooth=False)
        else:
            gl.loft([np.c_[r0, np.full(n, z0)], np.c_[r1, np.full(n, z1)]], glass, smooth=False, rnd=rng.random())
    # mullion fins at every fin_every-th vertex
    nr = [normals2(r) for r in rings]
    for i in range(0, n, fin_every):
        if skip_fins is not None and skip_fins(i):
            continue
        pts_in = [np.r_[rings[j][i], floors[j]] for j in range(len(floors))]
        pts_out = [np.r_[rings[j][i] + nr[j][i] * fin_depth, floors[j]] for j in range(len(floors))]
        # a thin fin: a quad strip with thickness (two faces) built as a lofted rectangle section
        t = np.r_[rings[0][(i + 1) % n] - rings[0][i - 1], 0]
        t /= max(np.linalg.norm(t), 1e-9)
        sec = []
        for j in range(len(floors)):
            tt = np.r_[rings[j][(i + 1) % n] - rings[j][i - 1], 0]
            tt /= max(np.linalg.norm(tt), 1e-9)
            pi, po = pts_in[j], pts_out[j]
            sec.append(np.array([pi - tt * fin_w / 2, po - tt * fin_w / 2, po + tt * fin_w / 2, pi + tt * fin_w / 2]))
        fr.loft(sec, fin_mat or frame, closed=True, smooth=False)
    if transom:
        for j in range(1, len(floors) - 1):
            r = rings[j]
            z = floors[j] + transom
            ring = np.c_[r + nr[j] * 0.04, np.full(n, z)]
            fr.loft([ring - [0, 0, 0.04], ring + [0, 0, 0.04]], frame, smooth=False)
    # interior: slabs, ceilings (lit per floor and bay), core, blinds
    if interior:
        for j in range(len(floors) - 1):
            z0 = floors[j]
            r = offset(rings[j], -0.35)
            c = r.mean(0)
            # floor slab top surface (finish), ceiling of the floor below (emissive panel material, rnd per floor)
            it.fill(np.c_[r, np.full(n, z0 + 0.02)], M["int_floor"], True)
            if j > 0:
                it.fill(np.c_[r, np.full(n, z0 - 0.62)], M["int_ceiling"], False, rnd=rng.random())
                # slab edge seen through glass (dark)
                ring_a = np.c_[r, np.full(n, z0 - 0.62)]
                ring_b = np.c_[r, np.full(n, z0)]
                it.loft([ring_a, ring_b], M["int_dark"], smooth=False)
            # core
            rc = c + (r - c) * core
            it.prism(rc, z0, floors[j + 1] - 0.6, M["int_core"], cap_top=False, cap_bot=False)
            if blinds:
                # blinds/curtains drawn to random heights in some bays, just behind the glass
                rb = offset(rings[j], -0.18)
                h = floors[j + 1] - z0 - 0.7
                for i in range(n):
                    q = rng.random()
                    if q < 0.55:
                        continue
                    drop = h * (0.25 + 0.75 * rng.random())
                    a, b = rb[i], rb[(i + 1) % n]
                    zt = floors[j + 1] - 0.65
                    it.ngon([np.r_[a, zt - drop], np.r_[b, zt - drop], np.r_[b, zt], np.r_[a, zt]], M["int_blind"],
                            rnd=rng.random())
    obs = [gl.build(coll), fr.build(coll)]
    if interior:
        obs.append(it.build(coll))
    return [o for o in obs if o is not None]


# ------------------------------------------------------------------------------------------------ SDF meshing

def sdf_mesh(name, coll, field, origin, step, mat=None, level=0.0, smooth=True, decimate=None):
    """Mesh the zero level of a sampled field (nx, ny, nz) with origin (x0, y0, z0) and grid step (m)."""
    from skimage import measure
    verts, faces, _, _ = measure.marching_cubes(field, level=level, spacing=(step, step, step), allow_degenerate=False)
    verts = verts + np.asarray(origin, float)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
    faces = faces[:, ::-1].astype(np.int32)              # outward normals for a field negative inside
    me.loops.add(faces.size)
    me.loops.foreach_set("vertex_index", faces.ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", np.arange(0, faces.size, 3, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.full(len(faces), smooth))
    me.validate()
    me.update()
    if mat is not None:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    if decimate:
        mod = ob.modifiers.new("dec", "DECIMATE")
        mod.ratio = decimate
    return ob


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def box_uv(ob, scale=1.0):
    """Box-projected UVs in metres for a mesh without them (e.g. a marching-cubes shell)."""
    me = ob.data
    if "UVMap" in me.uv_layers:
        return
    uv = me.uv_layers.new(name="UVMap")
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    li = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", li)
    nrm = np.empty(len(me.polygons) * 3, np.float32)
    me.polygons.foreach_get("normal", nrm)
    nrm = np.abs(nrm.reshape(-1, 3))
    tot = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", tot)
    ax = np.repeat(np.argmax(nrm, 1), tot)
    p = co[li]
    U = np.where(ax == 0, p[:, 1], p[:, 0])
    V = np.where(ax == 2, p[:, 1], p[:, 2])
    uv.data.foreach_set("uv", (np.stack([U, V], -1) / scale).astype(np.float32).ravel())


def place(ob_list, name, coll, a, s, z=0.0, rot=0.0):
    e = G.parent_all(name, [o for o in ob_list if o is not None], coll)
    G.place(e, a, s, z, rot)
    return e
