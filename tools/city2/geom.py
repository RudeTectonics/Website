"""
Geometry helpers for the Phase 2 city (bpy + numpy).

- fast_mesh: numpy vertices/faces -> mesh object (foreach_set; fast for millions of vertices)
- loft: stacked closed sections -> skin with UVs in metres (u = distance along the perimeter, v = height)
- sweep: a 2D profile swept along a 3D polyline with parallel-transport frames (ribs, ribbons, rails)
- plan frame: the city is authored in plan coordinates (a along the arrival axis, s to its right)
"""
from __future__ import annotations

import math

import bpy
import numpy as np

AXIS_AZ = 300.0                      # the arrival axis looks toward azimuth 300 deg (the summer sunset)
_az = math.radians(AXIS_AZ)
D = np.array([math.sin(_az), math.cos(_az)])        # forward (a)
R = np.array([math.cos(_az), -math.sin(_az)])       # right (s)


def P2W(a, s, z=0.0):
    """Plan (a, s, z) -> world (x east, y north, z)."""
    a = np.asarray(a, float)
    s = np.asarray(s, float)
    x = a * D[0] + s * R[0]
    y = a * D[1] + s * R[1]
    return np.stack([x, y, np.broadcast_to(np.asarray(z, float), x.shape)], -1)


def W2P(x, y):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    return x * D[0] + y * D[1], x * R[0] + y * R[1]


def plan_rot():
    """Rotation (about z) that turns plan axes (a -> +y, s -> +x) into world axes."""
    return math.atan2(D[1], D[0]) - math.pi / 2


def collection(name, parent=None):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in (parent or bpy.context.scene.collection).children:
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def fast_mesh(name, verts, faces, mat=None, coll=None, uvs=None, smooth=False, mats=None, mat_idx=None):
    """verts (N,3); faces: (F,k) int array or list of int arrays (mixed sizes allowed); uvs per loop (L,2)."""
    verts = np.asarray(verts, np.float32).reshape(-1, 3)
    if isinstance(faces, np.ndarray):
        flat = faces.reshape(-1).astype(np.int32)
        sizes = np.full(len(faces), faces.shape[1], np.int32)
    else:
        sizes = np.array([len(f) for f in faces], np.int32)
        flat = np.concatenate([np.asarray(f, np.int32) for f in faces]) if len(faces) else np.zeros(0, np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    me.loops.add(len(flat))
    me.loops.foreach_set("vertex_index", flat)
    me.polygons.add(len(sizes))
    starts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32)
    me.polygons.foreach_set("loop_start", starts)
    if uvs is not None:
        uv = me.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", np.asarray(uvs, np.float32).ravel())
    if mats:
        for m in mats:
            me.materials.append(m)
        if mat_idx is not None:
            me.polygons.foreach_set("material_index", np.asarray(mat_idx, np.int32))
    elif mat:
        me.materials.append(mat)
    me.update(calc_edges=True)
    me.validate(clean_customdata=False)
    if smooth:
        me.polygons.foreach_set("use_smooth", np.ones(len(sizes), bool))
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    return ob


def loft(name, sections, mat=None, coll=None, cap_top=True, cap_bottom=False, smooth=True, closed=True, uv_scale=1.0):
    """sections: list of (N,3) arrays, bottom to top, same N, counter-clockwise seen from above.
    UVs in metres: u along the perimeter of each section, v the height (z)."""
    S = np.asarray(sections, float)            # (M, N, 3)
    M, Nn, _ = S.shape
    verts = S.reshape(-1, 3)
    faces = []
    uvs = []
    seg = np.linalg.norm(np.roll(S, -1, axis=1) - S, axis=2) if closed else np.linalg.norm(np.diff(S, axis=1), axis=2)
    ucum = np.concatenate([np.zeros((M, 1)), np.cumsum(seg, axis=1)], axis=1)   # (M, N+1) when closed
    ncols = Nn if closed else Nn - 1
    for i in range(M - 1):
        for j in range(ncols):
            j2 = (j + 1) % Nn
            a, b, c, d = i * Nn + j, i * Nn + j2, (i + 1) * Nn + j2, (i + 1) * Nn + j
            faces.append(np.array([a, b, c, d]))
            u0, u1 = ucum[i, j], ucum[i, j + 1]
            u2, u3 = ucum[i + 1, j + 1], ucum[i + 1, j]
            uvs += [(u0, S[i, j, 2]), (u1, S[i, j2, 2]), (u2, S[i + 1, j2, 2]), (u3, S[i + 1, j, 2])]
    if cap_top and closed:
        top = np.arange((M - 1) * Nn, M * Nn)
        faces.append(top)
        uvs += [(p[0], p[1]) for p in S[-1]]
    if cap_bottom and closed:
        bot = np.arange(Nn)[::-1]
        faces.append(bot)
        uvs += [(p[0], p[1]) for p in S[0][::-1]]
    ob = fast_mesh(name, verts, faces, mat, coll, uvs=np.asarray(uvs) * uv_scale, smooth=smooth)
    return ob


def frames(pts, up=(0, 0, 1)):
    """Parallel-transport frames along a polyline: tangents T, normals Nrm, binormals B."""
    P = np.asarray(pts, float)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-12
    n0 = np.cross(T[0], up)
    if np.linalg.norm(n0) < 1e-6:
        n0 = np.cross(T[0], (1, 0, 0))
    n0 /= np.linalg.norm(n0)
    Nrm = [n0]
    for i in range(1, len(P)):
        n = Nrm[-1] - np.dot(Nrm[-1], T[i]) * T[i]
        n /= np.linalg.norm(n) + 1e-12
        Nrm.append(n)
    Nrm = np.array(Nrm)
    B = np.cross(T, Nrm)
    return T, Nrm, B


def sweep(name, pts, profile, mat=None, coll=None, closed_profile=True, frames_fn=None, twist=None, scale=None,
          cap=True, smooth=True):
    """Sweep a 2D profile (K,2) along pts (M,3). Optional per-point twist (radians) and scale (M,) or (M,2)."""
    P = np.asarray(pts, float)
    T, Nn, B = frames_fn(P) if frames_fn else frames(P)
    prof = np.asarray(profile, float)
    secs = []
    for i in range(len(P)):
        pr = prof.copy()
        if scale is not None:
            sc = np.asarray(scale[i], float)
            pr = pr * sc
        if twist is not None:
            c, s = math.cos(twist[i]), math.sin(twist[i])
            pr = pr @ np.array([[c, s], [-s, c]])
        secs.append(P[i] + pr[:, :1] * Nn[i] + pr[:, 1:2] * B[i])
    S = np.array(secs)
    M, K, _ = S.shape
    faces, uvs = [], []
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    vcum = np.concatenate([[0], np.cumsum(seg)])
    perim = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.vstack([prof, prof[:1]]), axis=0), axis=1))])
    kk = K if closed_profile else K - 1
    for i in range(M - 1):
        for j in range(kk):
            j2 = (j + 1) % K
            faces.append(np.array([i * K + j, i * K + j2, (i + 1) * K + j2, (i + 1) * K + j]))
            uvs += [(perim[j], vcum[i]), (perim[j + 1], vcum[i]), (perim[j + 1], vcum[i + 1]), (perim[j], vcum[i + 1])]
    if cap and closed_profile:
        faces.append(np.arange(K)[::-1])
        uvs += [tuple(p) for p in prof[::-1]]
        faces.append(np.arange((M - 1) * K, M * K))
        uvs += [tuple(p) for p in prof]
    return fast_mesh(name, S.reshape(-1, 3), faces, mat, coll, uvs=np.asarray(uvs), smooth=smooth)


def rounded_rect(w, d, r, n_corner=6):
    """Closed CCW outline of a rounded rectangle centred on the origin (w along x, d along y)."""
    r = min(r, w / 2 - 1e-3, d / 2 - 1e-3)
    pts = []
    for cx, cy, a0 in ((w / 2 - r, d / 2 - r, 0), (-w / 2 + r, d / 2 - r, 90), (-w / 2 + r, -d / 2 + r, 180),
                       (w / 2 - r, -d / 2 + r, 270)):
        for k in range(n_corner + 1):
            t = math.radians(a0 + 90 * k / n_corner)
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return np.array(pts)


def superellipse(w, d, n=4.0, count=48):
    t = np.linspace(0, 2 * math.pi, count, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    x = (w / 2) * np.sign(c) * np.abs(c) ** (2 / n)
    y = (d / 2) * np.sign(s) * np.abs(s) ** (2 / n)
    return np.stack([x, y], 1)


def resample_closed(pts, count):
    """Resample a closed 2D outline to `count` points evenly by arc length."""
    P = np.vstack([pts, pts[:1]])
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, cum[-1], count, endpoint=False)
    return np.stack([np.interp(t, cum, P[:, 0]), np.interp(t, cum, P[:, 1])], 1)


def place(ob, a, s, z=0.0, rot_plan=0.0):
    """Put an object authored at the origin (front toward +y = toward the camera's -a) at plan (a, s)."""
    w = P2W(a, s, z)
    ob.location = (float(w[0]), float(w[1]), float(w[2]))
    ob.rotation_euler = (0, 0, plan_rot() + rot_plan)
    return ob


def parent_all(name, obs, coll=None):
    e = bpy.data.objects.new(name, None)
    (coll or bpy.context.scene.collection).objects.link(e)
    for o in obs:
        o.parent = e
    return e
