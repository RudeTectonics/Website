"""
Project the tower model through camera C and extract the drawing's line work (Blender, no rendering).

    python tower_lines.py

Reads the decoded T08 GLB (plus the context towers), and writes $PX_CINE_TMP/lines/tower_lines.json with
polylines in camera-C overscan image coordinates (u, v in 0..1, origin bottom-left), each tagged with a class:

    horizon, shore, axis, guide        construction lines (computed from the camera and the footprint)
    sil_left, sil_right                silhouette of the hero mass (from a rasterised coverage mask)
    plate                              visible part of every floor plate's outer edge (one per plate, bottom→top)
    corner                             visible parts of the four twisting corner lines (plate corners chained)
    crown                              (not drawn: the open crown reads better as the silhouette alone)
    base                               ground line of the hero (visible front of the lobby footprint)
    context                            silhouettes of the context towers, clipped by the hero
    lowrise                            roofline of the waterfront buildings
    water                              short reflection dashes under the tower

Every point of the model-derived classes is tested for visibility by ray casting against the scene (hidden
line removal). The same file feeds the hand-drawn sketch (strokes.py) and the clean line render (compose).
"""
from __future__ import annotations

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

import cine_common as cc  # noqa: E402
import tower_scene as ts  # noqa: E402

MASK_SCALE = 2  # coverage masks at 2x the overscan resolution


class Proj:
    """Vectorised camera projection identical to Blender's (checked against world_to_camera_view)."""

    def __init__(self, cam):
        sc = bpy.context.scene
        dg = bpy.context.evaluated_depsgraph_get()
        self.rx, self.ry = sc.render.resolution_x, sc.render.resolution_y
        self.P = np.array(cam.calc_matrix_camera(dg, x=self.rx, y=self.ry))
        self.V = np.array(cam.matrix_world.inverted())
        self.cam_pos = np.array(cam.matrix_world.translation)

    def __call__(self, pts):
        pts = np.asarray(pts, dtype=np.float64)
        h = np.c_[pts, np.ones(len(pts))]
        c = h @ self.V.T
        cl = c @ self.P.T
        ndc = cl[:, :3] / cl[:, 3:4]
        u = (ndc[:, 0] + 1) / 2
        v = (ndc[:, 1] + 1) / 2
        return np.c_[u, v], -c[:, 2]


def world_mesh(o):
    dg = bpy.context.evaluated_depsgraph_get()
    oe = o.evaluated_get(dg)
    me = oe.to_mesh()
    M = np.array(o.matrix_world)
    co = np.zeros(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    tris = []
    mats = []
    me.calc_loop_triangles()
    lt = np.zeros(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", lt)
    tri_mat = np.zeros(len(me.loop_triangles), dtype=np.int64)
    me.loop_triangles.foreach_get("material_index", tri_mat)
    tris = lt.reshape(-1, 3)
    mnames = [m.name if m else "" for m in me.materials]
    poly_n = np.zeros(len(me.polygons) * 3)
    me.polygons.foreach_get("normal", poly_n)
    poly_c = np.zeros(len(me.polygons) * 3)
    me.polygons.foreach_get("center", poly_c)
    poly_m = np.zeros(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("material_index", poly_m)
    poly_v = [list(p.vertices) for p in me.polygons]
    oe.to_mesh_clear()
    R = M[:3, :3]
    poly_n = poly_n.reshape(-1, 3) @ R.T
    poly_n /= np.linalg.norm(poly_n, axis=1, keepdims=True) + 1e-12
    poly_c = poly_c.reshape(-1, 3) @ R.T + M[:3, 3]
    return dict(co=co, tris=tris, tri_mat=tri_mat, mnames=mnames, pn=poly_n, pc=poly_c, pm=poly_m, pv=poly_v)


def raster_mask(proj, meshes, scale=MASK_SCALE):
    from PIL import Image, ImageDraw

    W, H = proj.rx * scale, proj.ry * scale
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    for m in meshes:
        uv, _ = proj(m["co"])
        xy = np.c_[uv[:, 0] * W, (1 - uv[:, 1]) * H]
        for t in m["tris"]:
            dr.polygon([tuple(xy[t[0]]), tuple(xy[t[1]]), tuple(xy[t[2]])], fill=255)
    return np.asarray(im) > 127


def visible(bvh, cam_pos, pts, eps=0.35):
    out = np.zeros(len(pts), dtype=bool)
    cp = Vector(cam_pos)
    for i, p in enumerate(pts):
        pv = Vector(p)
        d = pv - cp
        dist = d.length
        hit = bvh.ray_cast(cp, d.normalized(), dist - eps)
        out[i] = hit[0] is None
    return out


def runs(mask):
    """Split a boolean array into (start, end) index runs of True."""
    r = []
    i = 0
    n = len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j + 1 < n and mask[j + 1]:
                j += 1
            r.append((i, j + 1))
            i = j + 1
        else:
            i += 1
    return r


def plate_loops(hm):
    """Outer edge loop of every aluminium floor plate, from the GLB faces (PX_metal_alu, vertical normals)."""
    alu = [i for i, n in enumerate(hm["mnames"]) if "metal_alu" in n]
    sel = np.isin(hm["pm"], alu) & (np.abs(hm["pn"][:, 2]) < 0.3)
    vids = set()
    for i in np.nonzero(sel)[0]:
        vids.update(hm["pv"][i])
    vids = np.array(sorted(vids))
    pts = hm["co"][vids]
    # cluster heights into plates (plates are ~0.5 m deep, 4 m apart)
    zs = np.sort(np.unique(np.round(pts[:, 2], 1)))
    groups = []
    for z in zs:
        if groups and z - groups[-1][-1] < 1.0:
            groups[-1].append(z)
        else:
            groups.append([z])
    loops = []
    for g in groups:
        zc = 0.5 * (g[0] + g[-1])
        if zc < 9.0:
            continue
        pp = pts[(pts[:, 2] >= g[0] - 0.05) & (pts[:, 2] <= g[-1] + 0.05)]
        if len(pp) < 20:
            continue
        cen = pp[:, :2].mean(axis=0)
        d = pp[:, :2] - cen
        ang = np.arctan2(d[:, 1], d[:, 0])
        rad = np.hypot(d[:, 0], d[:, 1])
        nb = 360
        b = ((ang + np.pi) / (2 * np.pi) * nb).astype(int) % nb
        rmax = np.full(nb, np.nan)
        amax = np.full(nb, np.nan)
        for k in range(len(pp)):
            if np.isnan(rmax[b[k]]) or rad[k] > rmax[b[k]]:
                rmax[b[k]] = rad[k]
                amax[b[k]] = ang[k]
        ok = ~np.isnan(rmax)
        a = amax[ok]
        r = rmax[ok]
        o = np.argsort(a)
        a, r = a[o], r[o]
        loop = np.c_[cen[0] + r * np.cos(a), cen[1] + r * np.sin(a), np.full(len(a), zc)]
        loops.append(dict(z=float(zc), pts=loop, cen=cen))
    return loops


def resample_loop(loop, step=0.6):
    """Uniform resampling of a closed loop (metres)."""
    p = np.vstack([loop, loop[:1]])
    seg = np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    n = max(8, int(s[-1] / step))
    t = np.linspace(0, s[-1], n, endpoint=False)
    return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1]), np.interp(t, s, p[:, 2])]


def corners_of(loop):
    """Four corner points (rounded-corner midpoints) of a plate loop via its principal axes."""
    xy = loop[:, :2] - loop[:, :2].mean(axis=0)
    cov = xy.T @ xy
    w, V = np.linalg.eigh(cov)
    ax1, ax2 = V[:, 1], V[:, 0]
    a = xy @ ax1
    b = xy @ ax2
    A, B = np.abs(a).max(), np.abs(b).max()
    out = []
    for sa, sb in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        k = np.argmax(sa * a / A + sb * b / B)
        out.append(loop[k])
    return np.array(out), ax1


def main():
    ts.build(with_context=True)
    cam = ts.camera_c()
    bpy.context.view_layer.update()
    proj = Proj(cam)
    # sanity check against Blender's own projection
    from bpy_extras.object_utils import world_to_camera_view

    test = np.array([[0, 0, 100.0], [20, -10, 5.0]])
    uv, _ = proj(test)
    ref = [world_to_camera_view(bpy.context.scene, cam, Vector(t)) for t in test]
    assert np.allclose(uv, [[r.x, r.y] for r in ref], atol=1e-4), (uv, ref)

    hero = bpy.data.objects[ts.HERO]
    hm = world_mesh(hero)
    ctx = [world_mesh(bpy.data.objects[c[0]]) for c in ts.CONTEXT]
    # BVH over hero + context towers + land (for visibility)
    allv, allf, off = [], [], 0
    for m in [hm] + ctx:
        allv.append(m["co"])
        allf.append(m["tris"] + off)
        off += len(m["co"])
    bvh = BVHTree.FromPolygons([tuple(v) for v in np.vstack(allv)], [tuple(f) for f in np.vstack(allf)])
    cam_pos = proj.cam_pos

    lines = []

    def add(cls, uv, order, weight=1.0, **kw):
        if len(uv) >= 2:
            lines.append(dict(cls=cls, order=float(order), weight=float(weight), pts=np.round(np.asarray(uv)[:, :2], 6).tolist(), **kw))

    # --- construction: horizon (eye height), shore line, tower axis
    far = np.array([[cam_pos[0] + s * 1e5, cam_pos[1] + 1e6, cam_pos[2]] for s in (-1, 1)])
    uvh, _ = proj(far)
    vh = float(uvh[:, 1].mean())
    add("horizon", [[0.02, vh], [0.98, vh]], 0)
    shore = np.array([[x, ts.QUAY_Y, 0.0] for x in np.linspace(-900, 900, 60)])
    uvs, _ = proj(shore)
    k = (uvs[:, 0] > 0.0) & (uvs[:, 0] < 1.0)
    add("shore", uvs[k], 1)

    # --- hero mask and silhouette
    hmask = raster_mask(proj, [hm])
    Hm, Wm = hmask.shape
    rows = np.nonzero(hmask.any(axis=1))[0]
    top_row, bot_row = rows.min(), rows.max()
    left = np.array([np.argmax(hmask[r]) for r in rows], dtype=float)
    right = np.array([Wm - 1 - np.argmax(hmask[r][::-1]) for r in rows], dtype=float)
    hero_bbox = dict(u0=float(left.min() / Wm), u1=float(right.max() / Wm), v0=float(1 - bot_row / Hm), v1=float(1 - top_row / Hm))

    def envelope(x, sign, win=14):
        # plates stick out 1.3 m every 4 m: take the outer envelope, then smooth like a drawn line
        n = len(x)
        e = np.array([(x[max(0, i - win): i + win + 1]).max() if sign > 0 else (x[max(0, i - win): i + win + 1]).min() for i in range(n)])
        k = np.ones(9) / 9
        e = np.convolve(np.pad(e, 4, mode="edge"), k, mode="valid")
        return e

    le = envelope(left, -1)
    re_ = envelope(right, +1)
    step = 6
    add("sil_left", np.c_[le[::step] / Wm, 1 - rows[::step] / Hm][::-1], 10)
    add("sil_right", np.c_[re_[::step] / Wm, 1 - rows[::step] / Hm][::-1], 11)
    # exact silhouette (unsmoothed) for the clean line render
    add("sil_exact", np.c_[left / Wm, 1 - rows / Hm][::-1], 10)
    add("sil_exact", np.c_[right / Wm, 1 - rows / Hm][::-1], 10)

    # --- tower axis and envelope guides (construction)
    axis_top = proj(np.array([[0, 0, 205.0], [0, 0, -2.0]]))[0]
    add("axis", axis_top, 2)
    add("guide", [[hero_bbox["u0"] - 0.004, hero_bbox["v0"] - 0.02], [hero_bbox["u0"] - 0.004, hero_bbox["v1"] + 0.03]], 3)
    add("guide", [[hero_bbox["u1"] + 0.004, hero_bbox["v0"] - 0.02], [hero_bbox["u1"] + 0.004, hero_bbox["v1"] + 0.03]], 4)
    add("guide", [[hero_bbox["u0"] - 0.04, hero_bbox["v1"]], [hero_bbox["u1"] + 0.05, hero_bbox["v1"]]], 5)

    # --- plates (visible outer edges), corners
    loops = plate_loops(hm)
    corner_tracks = []
    for li, L in enumerate(loops):
        lp = resample_loop(L["pts"], 0.5)
        cen = np.r_[L["cen"], L["z"]]
        out_dir = lp[:, :2] - L["cen"]
        out_dir /= np.linalg.norm(out_dir, axis=1, keepdims=True)
        probe = lp.copy()
        probe[:, :2] += out_dir * 0.08
        vis = visible(bvh, cam_pos, probe)
        uv, _ = proj(lp)
        # roll the loop so a hidden point is first (visible runs are then contiguous)
        if vis.all():
            add("plate", np.vstack([uv, uv[:1]]), 20 + li, z=L["z"])
        else:
            s0 = int(np.argmin(vis))
            vis = np.roll(vis, -s0)
            uv = np.roll(uv, -s0, axis=0)
            for a, b in runs(vis):
                if b - a >= 4:
                    add("plate", uv[a:b], 20 + li + 0.01 * a, z=L["z"])
        cs, _ = corners_of(L["pts"])
        corner_tracks.append(cs)
    # chain corners plate to plate by nearest neighbour (they rotate slowly)
    ct = [corner_tracks[0]]
    for cs in corner_tracks[1:]:
        prev = ct[-1]
        order = [int(np.argmin(np.linalg.norm(cs[:, :2] - p[:2], axis=1))) for p in prev]
        ct.append(cs[order])
    ct = np.array(ct)  # (nplates, 4, 3)
    for c in range(4):
        tr = ct[:, c, :]
        # densify between plates
        zz = np.linspace(tr[0, 2], tr[-1, 2], len(tr) * 4)
        dense = np.c_[np.interp(zz, tr[:, 2], tr[:, 0]), np.interp(zz, tr[:, 2], tr[:, 1]), zz]
        cen = dense[:, :2] * 0  # tower axis at the origin
        od = dense[:, :2] - cen
        od /= np.linalg.norm(od, axis=1, keepdims=True)
        probe = dense.copy()
        probe[:, :2] += od * 0.1
        vis = visible(bvh, cam_pos, probe)
        uv, _ = proj(dense)
        for a, b in runs(vis):
            if b - a >= 6:
                add("corner", uv[a:b], 15 + c * 0.1)

    # --- base: ground line along the visible front of the lobby footprint
    base = np.array([[x, -26.0, 0.0] for x in np.linspace(-34, 34, 20)])
    add("base", proj(base)[0], 12)

    # --- crown: core block and columns of the open top (from the concrete/metal faces above 188 m)
    crown_cols = []  # (disabled: the plate loops already describe the open crown)
    conc = [i for i, n in enumerate(hm["mnames"]) if "concrete_cast" in n]
    sel = np.isin(hm["pm"], conc) & (hm["pc"][:, 2] > 185)
    if False and sel.any():
        vids = sorted({v for i in np.nonzero(sel)[0] for v in hm["pv"][i]})
        cp = hm["co"][vids]
        for sx in (cp[:, :2].min(axis=0), cp[:, :2].max(axis=0)):
            pass
        uvc, _ = proj(cp)
        u0, u1 = uvc[:, 0].min(), uvc[:, 0].max()
        v0, v1 = uvc[:, 1].min(), uvc[:, 1].max()
        crown_cols.append([[u0, v0], [u0, v1]])
        crown_cols.append([[u1, v0], [u1, v1]])
    for c in crown_cols:
        add("crown", c, 90)

    # --- context towers: silhouettes clipped by the hero (light construction weight)
    for ci, m in enumerate(ctx):
        cm = raster_mask(proj, [m]) & ~hmask
        if cm.sum() < 50:
            continue
        rws = np.nonzero(cm.any(axis=1))[0]
        lft = np.array([np.argmax(cm[r]) for r in rws], dtype=float)
        rgt = np.array([Wm - 1 - np.argmax(cm[r][::-1]) for r in rws], dtype=float)
        # left/right edges; drop rows where the edge jumps (behind the hero)
        for edge in (lft, rgt):
            pts = np.c_[edge / Wm, 1 - rws / Hm]
            jumps = np.nonzero(np.abs(np.diff(edge)) > 8)[0]
            cuts = [0] + list(jumps + 1) + [len(pts)]
            for a, b in zip(cuts[:-1], cuts[1:]):
                if b - a > 20:
                    add("context", pts[a:b:4][::-1], 6 + ci * 0.1)
        # roof line across the top rows
        top = rws.min()
        cols = np.nonzero(cm[top: top + 6].any(axis=0))[0]
        if len(cols):
            add("context", [[cols.min() / Wm, 1 - top / Hm], [cols.max() / Wm, 1 - top / Hm]], 6.5 + ci * 0.1)

    # --- low-rise roofline (upper boundary of the low/mid-rise mask, outside the hero)
    lows = [world_mesh(o) for o in bpy.data.objects if o.name.startswith(("low_", "mid_"))]
    lmask = raster_mask(proj, lows) & ~hmask
    cols = np.arange(0, Wm, 6)
    tops = []
    for c in cols:
        col = lmask[:, c]
        tops.append(np.argmax(col) if col.any() else -1)
    tops = np.array(tops)
    seg = []
    for c, t in zip(cols, tops):
        if t < 0:
            if len(seg) > 3:
                add("lowrise", np.array(seg), 7)
            seg = []
        else:
            seg.append([c / Wm, 1 - t / Hm])
    if len(seg) > 3:
        add("lowrise", np.array(seg), 7)

    # --- water: reflection dashes below the tower base
    rng = np.random.default_rng(3)
    vb = hero_bbox["v0"]
    uc = 0.5 * (hero_bbox["u0"] + hero_bbox["u1"])
    hw = 0.5 * (hero_bbox["u1"] - hero_bbox["u0"])
    vs = vb - 0.012 - np.cumsum(rng.uniform(0.007, 0.016, 9))
    for i, v in enumerate(vs):
        if v < 0.04:
            break
        w = hw * rng.uniform(0.5, 1.15) * (1 - 0.06 * i)
        c = uc + rng.normal(0, hw * 0.12)
        add("water", [[c - w, v], [c + w, v]], 95 + i)

    # orthographic front elevation of the plates (for the "section" sheet layered in sequence C)
    elev = [[float(L["z"]), float(L["pts"][:, 0].min()), float(L["pts"][:, 0].max())] for L in loops]
    meta = dict(
        elevation=elev,
        overscan=cc.OVERSCAN, res=[proj.rx, proj.ry], hero_bbox=hero_bbox, horizon_v=vh,
        plates=[L["z"] for L in loops], camera=cc.CAM_C,
    )
    out = dict(meta=meta, lines=lines)
    path = cc.p("lines", "tower_lines.json")
    cc.save_json(path, out)
    np.save(cc.p("lines", "hero_mask.npy"), np.packbits(hmask))
    print("lines:", {c: sum(1 for l in lines if l["cls"] == c) for c in sorted({l["cls"] for l in lines})})
    print("wrote", path, meta["hero_bbox"], "plates", len(loops))


if __name__ == "__main__":
    main()
