"""
Render the drawing shots (A, B1, B2, B3) and the frontal sketch still (S0) with Cycles.

    python render_paper.py -- <shot> [--frames a:b] [--pct P] [--samples N] [--step K] [--out DIR]

The scene is a sheet of tracing paper at z = 0 (sheet millimetres -> metres), one warm desk lamp from the
upper-left of the sheet, and a pencil of which only the point and the sharpened cone (plus the start of the
lacquered hexagonal body) ever enter the frame. No hand is modelled: the cameras are framed so that a real
hand would sit outside the frame.

Graphite is revealed by the paper shader from the shot's maps (raster.py): per layer, graphite shows where
the stored stroke time <= now; `now` is set per frame. The pencil follows the same stroke samples, lifts
between strokes, leans slightly with its motion and carries a small tremor, so line and point stay locked.

Frames are written as 16-bit PNG (AgX view transform) to $PX_CINE_TMP/frames/<shot>/f_<film frame>.png.
"""
from __future__ import annotations

import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import bmesh  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import cine_common as cc  # noqa: E402
from tower_scene import N  # noqa: E402

MM = 0.001

# ----------------------------------------------------------------------------- shot design
# cam: az/el in degrees (direction from the target to the camera), dist mm, lens mm, fstop; follow: spring
# time constant (s) and the framing offset of the target from the pencil tip (mm, sheet frame);
# pencil: azimuth/elevation of the pencil axis (tip -> back); lamp: action centre (mm) for the lamp aim.
SHOTS = {
    "A": dict(maps="A", drawing="plan", phases=["A"],
              cam=dict(az=-138.0, el=30.0, dist=60.0, lens=100.0, fstop=9.0, push=(1.0, 0.90)),
              follow=dict(tau=0.8, offset=(1.5, -1.0), start=(-19.0, 15.0), lead=1.0),
              pencil=dict(az=-28.0, el=56.0, roll=18.0, approach=(0.0, 0.0)),
              lamp=dict(center=(-8.0, 16.0), energy=16.0, reveal=True)),
    "B1": dict(maps="B1", drawing="plan", phases=["B1"],
               cam=dict(az=-90.0, el=78.0, dist=74.0, lens=50.0, fstop=8.0, push=(1.0, 0.95)),
               follow=dict(tau=1.1, offset=(-7.0, 5.5), start=(-12.0, 11.0), lead=0.0),
               pencil=dict(az=-42.0, el=57.0, roll=40.0),
               lamp=dict(center=(-6.0, 4.0), energy=16.0)),
    "B2": dict(maps="B2", drawing="plan", phases=["B2"],
               cam=dict(az=-150.0, el=32.0, dist=58.0, lens=100.0, fstop=11.0, push=(1.0, 0.93)),
               follow=dict(tau=0.9, offset=(0.8, -0.8), start=(-14.8, 8.8), lead=0.6),
               pencil=dict(az=-32.0, el=54.0, roll=-10.0),
               lamp=dict(center=(-14.0, 8.0), energy=16.0)),
    "B3": dict(maps="B3", drawing="sketch", phases=["B3"],
               cam=dict(az=-100.0, el=36.0, dist=92.0, lens=70.0, fstop=8.0, push=(1.0, 1.05)),
               follow=dict(tau=1.4, offset=(-1.0, 4.0), start=None, lead=0.0),
               pencil=dict(az=-38.0, el=55.0, roll=60.0),
               lamp=dict(center=(115.0, 80.0), energy=16.0)),
}

SHOTS["S0"] = dict(maps="S0", drawing="sketch", phases=[], cam=dict(lens=50.0, fstop=8.0), follow=None,
                   pencil=dict(az=-38.0, el=55.0, roll=60.0), lamp=dict(center=(115.0, 80.0), energy=16.0))

LAMP_DIST = 420.0  # mm
LAMP_COLOR = (1.0, 0.83, 0.64)  # warm desk lamp (~3200 K), camera balanced slightly warmer than the lamp


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = dict(shot=a[0] if a else "A", frames=None, pct=100, samples=48, step=1, out=None)
    i = 1
    while i < len(a):
        k = a[i]
        if k == "--frames":
            x, y = a[i + 1].split(":"); o["frames"] = (int(x), int(y)); i += 2
        elif k == "--pct":
            o["pct"] = int(a[i + 1]); i += 2
        elif k == "--samples":
            o["samples"] = int(a[i + 1]); i += 2
        elif k == "--step":
            o["step"] = int(a[i + 1]); i += 2
        elif k == "--res":
            x, y = a[i + 1].split("x"); o["res"] = (int(x), int(y)); i += 2
        elif k == "--out":
            o["out"] = a[i + 1]; i += 2
        else:
            i += 1
    return o


# ----------------------------------------------------------------------------- smooth noise


class Noise1:
    def __init__(self, seed, rate):
        r = np.random.default_rng(seed)
        self.k = r.normal(0, 1, 512)
        self.rate = rate

    def __call__(self, t):
        x = t * self.rate + 3.0
        i = int(math.floor(x))
        f = x - i
        f = f * f * (3 - 2 * f)
        return self.k[i % 512] * (1 - f) + self.k[(i + 1) % 512] * f


# ----------------------------------------------------------------------------- pencil track


class Track:
    """Pencil tip position (mm, sheet frame) over shot-local time from the live strokes."""

    def __init__(self, strokes, sd):
        self.s = [dict(t=np.asarray(s["t"]), x=np.asarray(s["x"]), y=np.asarray(s["y"]), p=np.asarray(s["p"])) for s in strokes]
        self.s.sort(key=lambda s: s["t"][0])
        pz = sd["pencil"]
        az = math.radians(pz["az"])
        self.back = np.array([math.cos(az), math.sin(az)])

    def __call__(self, t):
        S = self.s
        if not S:
            return np.array([0.0, 0.0, 5.0]), 0.0
        for i, s in enumerate(S):
            if s["t"][0] <= t <= s["t"][-1]:
                x = np.interp(t, s["t"], s["x"])
                y = np.interp(t, s["t"], s["y"])
                p = np.interp(t, s["t"], s["p"])
                return np.array([x, y, 0.0]), float(p)
        if t < S[0]["t"][0]:
            # approach: descend onto the first point along a short arc from above / behind
            s = S[0]
            dt = S[0]["t"][0] - t
            k = min(1.0, dt / 0.45)
            e = k * k * (3 - 2 * k)
            p0 = np.array([s["x"][0], s["y"][0]])
            xy = p0 + self.back * 3.5 * e
            return np.r_[xy, 4.0 * e ** 0.8], 0.0
        if t > S[-1]["t"][-1]:
            s = S[-1]
            dt = t - s["t"][-1]
            k = min(1.0, dt / 0.6)
            e = k * k * (3 - 2 * k)
            p0 = np.array([s["x"][-1], s["y"][-1]])
            d = np.array([s["x"][-1] - s["x"][-3], s["y"][-1] - s["y"][-3]])
            d = d / (np.linalg.norm(d) + 1e-9)
            xy = p0 + d * 2.0 * min(1.0, dt / 0.15) + self.back * 9.0 * e
            return np.r_[xy, 10.0 * e ** 0.9 + 1.2 * min(1.0, dt / 0.12)], 0.0
        for a, b in zip(S[:-1], S[1:]):
            if a["t"][-1] < t < b["t"][0]:
                ta, tb = a["t"][-1], b["t"][0]
                k = (t - ta) / (tb - ta)
                e = k * k * k * (10 - 15 * k + 6 * k * k)
                pa = np.array([a["x"][-1], a["y"][-1]])
                pb = np.array([b["x"][0], b["y"][0]])
                dist = np.linalg.norm(pb - pa)
                h = min(4.0, 0.8 + 0.12 * dist)
                xy = pa + (pb - pa) * e
                z = h * math.sin(math.pi * min(1.0, k * 1.08)) ** 0.7 if k < 0.93 else h * 0.25 * (1 - k) / 0.07
                return np.r_[xy, max(0.0, z)], 0.0
        return np.array([S[-1]["x"][-1], S[-1]["y"][-1], 0.0]), 0.0


def spring_follow(points, dt, tau):
    """Critically damped follow of a 2D signal (camera operator lag)."""
    out = np.zeros_like(points)
    x = points[0].copy()
    v = np.zeros_like(x)
    w = 2.0 / max(tau, 1e-3)
    for i, p in enumerate(points):
        a = w * w * (p - x) - 2 * w * v
        v += a * dt
        x += v * dt
        out[i] = x
    return out


# ----------------------------------------------------------------------------- pencil model


def pencil_mesh():
    """Hexagonal pencil (7.0 mm across flats, rounded edges), sharpened cone with the scalloped paint edge,
    graphite core 2.0 mm with a worn rounded point. Local +Z is the axis, the lowest point of the tip at 0."""
    Ri, rc = 3.5, 0.45  # inscribed radius, corner rounding
    alpha = math.radians(10.5)
    tana = math.tan(alpha)
    r_lead, rho = 1.0, 0.28
    L = 140.0
    # rounded hexagon outline (polar samples)
    outline = []
    for k in range(6):
        c_ang = math.radians(60 * k)
        # corner centre at distance (Ri - rc)/cos30 along the corner direction
        cd = (Ri - rc) / math.cos(math.radians(30))
        cx, cy = cd * math.cos(c_ang), cd * math.sin(c_ang)
        for j in range(5):
            a = c_ang - math.radians(30) + math.radians(60) * j / 4
            outline.append((cx + rc * math.cos(a), cy + rc * math.sin(a)))
        # flat between corner k and k+1: add a few points
        nxt = math.radians(60 * (k + 1))
        cx2, cy2 = cd * math.cos(nxt), cd * math.sin(nxt)
        a1 = c_ang + math.radians(30)
        p1 = (cx + rc * math.cos(a1), cy + rc * math.sin(a1))
        p2 = (cx2 + rc * math.cos(a1), cy2 + rc * math.sin(a1))
        for j in range(1, 6):
            f = j / 6
            outline.append((p1[0] + (p2[0] - p1[0]) * f, p1[1] + (p2[1] - p1[1]) * f))
    th = np.array([math.atan2(y, x) for x, y in outline])
    rr = np.array([math.hypot(x, y) for x, y in outline])
    o = np.argsort(th)
    th, rr = th[o], rr[o]
    ncol = len(th)
    d = rho / math.sin(alpha)
    z_min = d - rho
    z_tan = d * math.cos(alpha) ** 2
    z_lead = r_lead / tana

    def ring_r(z):
        if z <= z_tan:
            return math.sqrt(max(0.0, rho * rho - (z - d) ** 2))
        return z * tana

    me = bpy.data.meshes.new("pencil")
    bm = bmesh.new()
    mat_idx = {"lead": 0, "wood": 1, "paint": 2}

    def grid(zfun, rfun, nrings, mat, cap_tip=False):
        rows = []
        for i in range(nrings):
            row = []
            for c in range(ncol):
                z = zfun(i, c)
                r = rfun(z, c)
                row.append(bm.verts.new((r * math.cos(th[c]) * MM, r * math.sin(th[c]) * MM, (z - z_min) * MM)))
            rows.append(row)
        for i in range(nrings - 1):
            for c in range(ncol):
                c2 = (c + 1) % ncol
                f = bm.faces.new([rows[i][c], rows[i][c2], rows[i + 1][c2], rows[i + 1][c]])
                f.material_index = mat_idx[mat]
                f.smooth = True
        if cap_tip:
            tip = bm.verts.new((0, 0, 0))
            for c in range(ncol):
                f = bm.faces.new([tip, rows[0][(c + 1) % ncol], rows[0][c]])
                f.material_index = mat_idx[mat]
                f.smooth = True
        return rows

    # lead: spherical cap + cone up to the wood
    nl = 22
    zl = [z_min + (z_lead - z_min) * (i / (nl - 1)) ** 1.6 for i in range(nl)]
    zl[0] = z_min + 0.004
    grid(lambda i, c: zl[i], lambda z, c: ring_r(z), nl, "lead", cap_tip=True)
    # wood cone from the lead to the scalloped paint edge (per column: z_b = r_hex / tan a)
    nw = 30
    grid(lambda i, c: z_lead + (rr[c] / tana - z_lead) * i / (nw - 1), lambda z, c: min(z * tana, rr[c]), nw, "wood")
    # painted hexagonal body from the scallop up
    zb = rr / tana
    nb = 14
    grid(lambda i, c: zb[c] + (L - zb[c]) * (i / (nb - 1)) ** 2.2, lambda z, c: rr[c], nb, "paint")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("Pencil", me)
    bpy.context.scene.collection.objects.link(o)
    for m in (mat_lead(), mat_wood(), mat_paint()):
        me.materials.append(m)
    return o


def mat_lead():
    m = bpy.data.materials.new("graphite_core")
    n = N(m)
    tc = n("ShaderNodeTexCoord")
    nz = n("ShaderNodeTexNoise", Scale=2500.0, Detail=4.0)
    n.link(tc.outputs["Object"], nz.inputs["Vector"])
    bp = n("ShaderNodeBump", Strength=0.25, Distance=0.00002)
    n.link(nz.outputs["Fac"], bp.inputs["Height"])
    b = n("ShaderNodeBsdfPrincipled", **{"Base Color": (0.05, 0.05, 0.052), "Metallic": 0.55, "Roughness": 0.33,
                                          "Specular IOR Level": 0.6})
    n.link(bp.outputs["Normal"], b.inputs["Normal"])
    o = n("ShaderNodeOutputMaterial")
    n.link(b, o.inputs["Surface"])
    return m


def mat_wood():
    """Cedar: growth bands crossing the cone (V-shaped streaks), fibres along the axis, blade ridges."""
    m = bpy.data.materials.new("cedar")
    n = N(m)
    tc = n("ShaderNodeTexCoord")
    mp = n("ShaderNodeMapping", Scale=(1000.0, 1000.0, 1000.0))
    n.link(tc.outputs["Object"], mp.inputs["Vector"])  # mm
    sep = n("ShaderNodeSeparateXYZ")
    n.link(mp, sep.inputs[0])
    # growth rings: bands along x (slat cut), bent by noise
    wn = n("ShaderNodeTexNoise", Scale=0.35, Detail=3.0)
    n.link(mp, wn.inputs["Vector"])
    band = n.math("ADD", (sep, "X"), n.math("MULTIPLY", (wn, "Fac"), 1.6))
    ring = n.math("SINE", n.math("MULTIPLY", band, 2.4))
    ringf = n.math("POWER", n.math("ADD", n.math("MULTIPLY", ring, 0.5), 0.5), 3.0)
    # fibres: noise stretched along the axis
    fm = n("ShaderNodeMapping", Scale=(14.0, 14.0, 0.7))
    n.link(mp, fm.inputs["Vector"])
    fib = n("ShaderNodeTexNoise", Scale=4.0, Detail=6.0)
    n.link(fm, fib.inputs["Vector"])
    c1 = n("ShaderNodeMix", _data_type="RGBA", A=(0.50, 0.31, 0.18), B=(0.33, 0.18, 0.095))
    n.link(ringf, c1.inputs["Factor"])
    c2 = n("ShaderNodeMix", _data_type="RGBA", _blend_type="MULTIPLY", Factor=0.35)
    n.link(c1.outputs["Result"], c2.inputs["A"])
    n.link(fib.outputs["Color"], c2.inputs["B"])
    # blade ridges around the cone (sharpener chatter), plus fibre bump
    rid = n.math("SINE", n.math("MULTIPLY", (sep, "Z"), 2 * math.pi / 0.32))
    hgt = n.math("ADD", n.math("MULTIPLY", rid, 0.4), (fib, "Fac"))
    bp = n("ShaderNodeBump", Strength=0.35, Distance=0.00003)
    n.link(hgt, bp.inputs["Height"])
    b = n("ShaderNodeBsdfPrincipled", Roughness=0.62, **{"Specular IOR Level": 0.35, "Sheen Weight": 0.3})
    n.link(c2.outputs["Result"], b.inputs["Base Color"])
    n.link(bp.outputs["Normal"], b.inputs["Normal"])
    o = n("ShaderNodeOutputMaterial")
    n.link(b, o.inputs["Surface"])
    return m


def mat_paint():
    """Deep green-black lacquer with a clear coat and a faint orange peel."""
    m = bpy.data.materials.new("lacquer")
    n = N(m)
    tc = n("ShaderNodeTexCoord")
    nz = n("ShaderNodeTexNoise", Scale=900.0, Detail=2.0)
    n.link(tc.outputs["Object"], nz.inputs["Vector"])
    bp = n("ShaderNodeBump", Strength=0.04, Distance=0.00005)
    n.link(nz.outputs["Fac"], bp.inputs["Height"])
    b = n("ShaderNodeBsdfPrincipled", **{"Base Color": (0.004, 0.014, 0.009), "Roughness": 0.35, "Coat Weight": 0.5,
                                          "Coat Roughness": 0.08})
    n.link(bp.outputs["Normal"], b.inputs["Coat Normal"])
    o = n("ShaderNodeOutputMaterial")
    n.link(b, o.inputs["Surface"])
    return m


# ----------------------------------------------------------------------------- paper


def load_img(path, noncolor=True, interp="Linear", ext="CLIP"):
    im = bpy.data.images.load(path, check_existing=True)
    if noncolor:
        im.colorspace_settings.name = "Non-Color"
    return im, interp, ext


def paper_material(maps_meta, maps_dir, now_default=0.0):
    m = bpy.data.materials.new("tracing_paper")
    n = N(m)
    x0, y0, x1, y1 = maps_meta["rect"]
    shot = maps_meta["shot"]
    tc = n("ShaderNodeTexCoord")
    mp = n("ShaderNodeMapping", Scale=(1000.0 / (x1 - x0), 1000.0 / (y1 - y0), 1.0),
           Location=(-x0 / (x1 - x0), -y0 / (y1 - y0), 0.0))
    n.link(tc.outputs["Object"], mp.inputs["Vector"])

    def tex(fname, noncolor=True, interp="Linear", ext="CLIP", vec=None):
        t = n("ShaderNodeTexImage", _interpolation=interp, _extension=ext)
        t.image = bpy.data.images.load(os.path.join(maps_dir, fname) if not os.path.isabs(fname) else fname, check_existing=True)
        if noncolor:
            t.image.colorspace_settings.name = "Non-Color"
        n.link(vec if vec is not None else mp.outputs[0], t.inputs["Vector"])
        return t

    tt = tex(f"{shot}_time.png", interp="Closest")
    cv = tex(f"{shot}_cov.png")
    un = tex(f"{shot}_under.png")
    to = tex(f"{shot}_tooth.png")
    now = n("ShaderNodeValue")
    now.name = "NOW"
    now.outputs[0].default_value = now_default
    st = n("ShaderNodeSeparateColor")
    n.link(tt.outputs["Color"], st.inputs[0])
    sv = n("ShaderNodeSeparateColor")
    n.link(cv.outputs["Color"], sv.inputs[0])
    keep = None
    for k in range(3):
        tk = n.math("SUBTRACT", n.math("MULTIPLY", st.outputs[k], 8.0), 1.0)
        vis = n.math("LESS_THAN", tk, n.math("ADD", now, 1e-4))
        ck = n.math("MULTIPLY", sv.outputs[k], vis)
        inv = n.math("SUBTRACT", 1.0, ck)
        keep = inv if keep is None else n.math("MULTIPLY", keep, inv)
    g = n.math("SUBTRACT", 1.0, keep)
    # paper colour: cloudy formation (ambientCG Paper003) at ~90 mm, low contrast, warm, plus the underlay
    mm = n("ShaderNodeMapping", Scale=(1000.0 / 90.0, 1000.0 / 90.0, 1.0))
    n.link(tc.outputs["Object"], mm.inputs["Vector"])
    cl = tex(os.path.join(cc.TEX_DIR, "Paper003_Color.jpg"), noncolor=False, ext="REPEAT", vec=mm.outputs[0])
    lo = n("ShaderNodeMix", _data_type="RGBA", Factor=0.55, B=(0.78, 0.78, 0.78))
    n.link(cl.outputs["Color"], lo.inputs["A"])
    warm = n("ShaderNodeMix", _data_type="RGBA", _blend_type="MULTIPLY", Factor=1.0, B=(0.99, 0.96, 0.91))
    n.link(lo.outputs["Result"], warm.inputs["A"])
    und = n("ShaderNodeMix", _data_type="RGBA", A=(1, 1, 1), B=(0.80, 0.80, 0.82))
    n.link(n.math("MULTIPLY", un.outputs["Color"], 1.0), und.inputs["Factor"])
    mf = n("ShaderNodeMapping", Scale=(1000.0 / 18.0, 1000.0 / 18.0, 1.0))
    n.link(tc.outputs["Object"], mf.inputs["Vector"])
    fc = tex(os.path.join(cc.TEX_DIR, "Paper001_Color.jpg"), noncolor=False, ext="REPEAT", vec=mf.outputs[0])
    fcv = n("ShaderNodeMix", _data_type="RGBA", Factor=0.55, B=(0.9, 0.9, 0.9))
    n.link(fc.outputs["Color"], fcv.inputs["A"])
    fib = n("ShaderNodeMix", _data_type="RGBA", _blend_type="MULTIPLY", Factor=1.0)
    n.link(warm.outputs["Result"], fib.inputs["A"])
    n.link(fcv.outputs["Result"], fib.inputs["B"])
    pc = n("ShaderNodeMix", _data_type="RGBA", _blend_type="MULTIPLY", Factor=1.0)
    n.link(fib.outputs["Result"], pc.inputs["A"])
    n.link(und.outputs["Result"], pc.inputs["B"])
    # tooth normal (ambientCG Paper001) at ~30 mm, plus the shot's own tooth map as a tiny bump
    mn = n("ShaderNodeMapping", Scale=(1000.0 / 18.0, 1000.0 / 18.0, 1.0))
    n.link(tc.outputs["Object"], mn.inputs["Vector"])
    nt = tex(os.path.join(cc.TEX_DIR, "Paper001_NormalGL.jpg"), ext="REPEAT", vec=mn.outputs[0])
    nm = n("ShaderNodeNormalMap", Strength=0.45)
    n.link(nt.outputs["Color"], nm.inputs["Color"])
    paper = n("ShaderNodeBsdfPrincipled", Roughness=0.62, **{"Specular IOR Level": 0.32, "Sheen Weight": 0.35,
                                                              "Sheen Roughness": 0.5})
    n.link(pc.outputs["Result"], paper.inputs["Base Color"])
    n.link(nm.outputs["Normal"], paper.inputs["Normal"])
    graph = n("ShaderNodeBsdfPrincipled", **{"Base Color": (0.028, 0.027, 0.027), "Metallic": 0.1, "Roughness": 0.55,
                                              "Specular IOR Level": 0.32})
    n.link(nm.outputs["Normal"], graph.inputs["Normal"])
    mix = n("ShaderNodeMixShader")
    n.link(n.math("MULTIPLY", g, 0.96), mix.inputs["Fac"])
    n.link(paper, mix.inputs[1])
    n.link(graph, mix.inputs[2])
    o = n("ShaderNodeOutputMaterial")
    n.link(mix, o.inputs["Surface"])
    return m, now


# ----------------------------------------------------------------------------- scene


def setup(shot, o):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sd = SHOTS[shot]
    maps_dir = os.path.join(cc.TMP, "maps")
    meta = cc.load_json(os.path.join(maps_dir, f"{sd['maps']}_maps.json"))
    # paper: 2 m square plane, object frame = sheet frame in metres
    me = bpy.data.meshes.new("paper")
    bm = bmesh.new()
    s = 1.0
    vs = [bm.verts.new(v) for v in [(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)]]
    bm.faces.new(vs)
    bm.to_mesh(me)
    bm.free()
    paper = bpy.data.objects.new("Paper", me)
    sc.collection.objects.link(paper)
    pm, now = paper_material(meta, maps_dir)
    me.materials.append(pm)
    pencil = pencil_mesh()
    # world: very dim warm room tone, so shadows keep some detail
    w = bpy.data.worlds.new("room")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background") or w.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.030, 0.024, 0.019, 1)
    bg.inputs["Strength"].default_value = 0.35
    if not any(l.to_node.type == "OUTPUT_WORLD" for l in w.node_tree.links):
        out = w.node_tree.nodes.get("World Output") or w.node_tree.nodes.new("ShaderNodeOutputWorld")
        w.node_tree.links.new(bg.outputs[0], out.inputs[0])
    # lamp
    ld = bpy.data.lights.new("lamp", "SPOT")
    ld.color = LAMP_COLOR
    ld.shadow_soft_size = 0.022
    ld.spot_size = math.radians(34)
    ld.spot_blend = 1.0
    lamp = bpy.data.objects.new("lamp", ld)
    sc.collection.objects.link(lamp)
    c = np.array(sd["lamp"]["center"])
    ldir = np.array([math.cos(cc.LAMP_ELEV) * math.cos(cc.LAMP_DIR_AZ), math.cos(cc.LAMP_ELEV) * math.sin(cc.LAMP_DIR_AZ), math.sin(cc.LAMP_ELEV)])
    lamp.location = Vector(((c[0] + ldir[0] * LAMP_DIST) * MM, (c[1] + ldir[1] * LAMP_DIST) * MM, ldir[2] * LAMP_DIST * MM))
    # camera
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = sd["cam"]["lens"]
    cam.data.sensor_width = 36.0
    cam.data.clip_start = 0.002
    cam.data.clip_end = 10.0
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = sd["cam"]["fstop"]
    cam.data.dof.aperture_blades = 7
    cam.data.dof.aperture_rotation = math.radians(12)
    # render
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = o["samples"]
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.03
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 4
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 2
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.render.threads_mode = "FIXED"
    sc.render.threads = int(os.environ.get("PX_THREADS", 3))
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = o.get("res") or (cc.W, cc.H)
    sc.render.resolution_percentage = o["pct"]
    sc.view_settings.view_transform = "AgX"
    looks = [l.identifier for l in bpy.types.ColorManagedViewSettings.bl_rna.properties["look"].enum_items]
    sc.view_settings.look = "AgX - Base Contrast" if "AgX - Base Contrast" in looks else "None"
    ims = sc.render.image_settings
    if hasattr(ims, "media_type"):
        ims.media_type = "IMAGE"
    ims.file_format = "PNG"
    ims.color_mode = "RGB"
    ims.color_depth = "16"
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    return dict(sc=sc, sd=sd, meta=meta, now=now, pencil=pencil, lamp=lamp, cam=cam, paper=paper)


def look_at(obj, loc, target, roll=0.0):
    obj.location = Vector(loc)
    d = Vector(target) - Vector(loc)
    q = d.to_track_quat("-Z", "Y")
    obj.rotation_euler = (q @ __import__("mathutils").Quaternion((0, 0, 1), roll)).to_euler()


def plan_shot(shot, n_frames):
    """Precompute per-frame pencil and camera states for a shot (shot-local time t = i / 24)."""
    sd = SHOTS[shot]
    strokes = [s for s in cc.load_json(cc.p("strokes", f"{sd['drawing']}.json")) if s["phase"] in sd["phases"]]
    tr = Track(strokes, sd)
    sub = 8
    dt = 1.0 / (cc.FPS * sub)
    ts_ = np.arange(-1.0, n_frames / cc.FPS + 0.5, dt)
    tips = np.array([tr(t)[0] for t in ts_])
    fo = sd["follow"]
    # the operator frames the drawing point, not the lifted pencil: hold the last contact position in lifts
    held = tips[:, :2].copy()
    for i in range(1, len(held)):
        if tips[i, 2] > 0.05:
            held[i] = held[i - 1]
    # anticipate like an operator: lead the target by the (smoothed) drawing velocity x tau
    vel = np.gradient(held, dt, axis=0)
    vel = spring_follow(vel, dt, 0.25)
    tgt_raw = held + vel * fo["tau"] * fo.get("lead", 0.0) + np.array(fo["offset"])
    if fo.get("start") is not None:
        k0 = int(1.0 / dt)
        tgt_raw[:k0] = np.array(fo["start"])  # the operator starts framed on the start position
    tgt = spring_follow(tgt_raw, dt, fo["tau"])
    foc = spring_follow(tips[:, :3], dt, 0.03)
    states = []
    nz = [Noise1(11 + i, r) for i, r in enumerate((0.9, 1.3, 0.35, 0.6, 9.0, 11.0))]
    for i in range(n_frames):
        t = i / cc.FPS
        k = int(round((t + 1.0) / dt))
        tip, pr = tr(t)
        # velocity for the lean
        tip2, _ = tr(t + 1.0 / 96)
        vel = (tip2[:2] - tip[:2]) * 96.0
        states.append(dict(t=t, tip=tip, p=pr, vel=vel, tgt=tgt[k], foc=foc[k],
                           n=[f(t) for f in nz]))
    return states, strokes


def pencil_pose(st, sd):
    pz = sd["pencil"]
    nn = st["n"]
    az = math.radians(pz["az"] + 3.0 * nn[0] + 0.6 * nn[4])
    el = math.radians(pz["el"] + 2.0 * nn[1] + 0.4 * nn[5])
    axis = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    v = st["vel"]
    sp = float(np.linalg.norm(v))
    if sp > 1e-3:
        lean = min(4.0, sp * 0.05)  # degrees: the top leads the point a little in fast strokes
        dirv = Vector((v[0] / sp, v[1] / sp, 0.0))
        axis = (axis + dirv * math.radians(lean)).normalized()
    roll = math.radians(pz["roll"] + 14.0 * nn[2])
    q = Vector((0, 0, 1)).rotation_difference(axis)
    from mathutils import Quaternion

    q = q @ Quaternion((0, 0, 1), roll)
    tip = st["tip"]
    # pressure: a hair of flex/compression in contact (sub-0.02 mm), tremor already in the stroke path
    return Vector((tip[0] * MM, tip[1] * MM, tip[2] * MM)), q


def camera_pose(st, sd, frac):
    c = sd["cam"]
    push = c.get("push", (1.0, 1.0))
    dist = c["dist"] * (push[0] + (push[1] - push[0]) * cc.ease(frac))
    az, el = math.radians(c["az"]), math.radians(c["el"])
    tg = np.r_[st["tgt"], 0.0]
    off = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)]) * dist
    loc = tg + off
    return loc * MM, tg * MM


def render(shot, o):
    S = setup(shot, o)
    sd = S["sd"]
    info = cc.SHOT[shot]
    n = info["n"]
    states, _ = plan_shot(shot, n)
    fr = o["frames"] or (0, n)
    out_dir = o["out"] or os.path.join(cc.TMP, "frames", shot)
    os.makedirs(out_dir, exist_ok=True)
    ld = S["lamp"].data
    lamp_center = np.array(sd["lamp"]["center"]) * MM
    t_start = time.time()
    done = 0
    for i in range(fr[0], fr[1], o["step"]):
        st = states[i]
        t = st["t"]
        loc, q = pencil_pose(st, sd)
        S["pencil"].location = loc
        S["pencil"].rotation_mode = "QUATERNION"
        S["pencil"].rotation_quaternion = q
        # motion blur needs the neighbour poses: key this frame and the next
        cl, ct = camera_pose(st, sd, i / max(1, n - 1))
        look_at(S["cam"], cl, ct)
        bpy.context.view_layer.update()
        f = Vector((st["foc"][0] * MM, st["foc"][1] * MM, (st["foc"][2] + 0.4) * MM)) - S["cam"].location
        fwd = S["cam"].matrix_world.to_quaternion() @ Vector((0, 0, -1))
        S["cam"].data.dof.focus_distance = max(0.005, f.dot(fwd))
        # lamp: aim at the action centre; in shot A the light comes up from darkness and the pool slides in
        energy = sd["lamp"]["energy"]
        aim = lamp_center.copy()
        if sd["lamp"].get("reveal"):
            k = cc.ease((t - 0.25) / 3.0)
            energy *= k ** 1.5
            aim = aim + np.array([0.110, -0.060]) * (1 - cc.ease((t - 0.0) / 3.4)) ** 1.3
        ld.energy = energy
        look_at(S["lamp"], S["lamp"].location, (aim[0], aim[1], 0.0))
        S["now"].outputs[0].default_value = t
        # motion blur: insert keys at frame and frame+1 for the pencil
        sc = S["sc"]
        S["pencil"].location = loc
        S["pencil"].rotation_quaternion = q
        S["pencil"].keyframe_insert("location", frame=1)
        S["pencil"].keyframe_insert("rotation_quaternion", frame=1)
        if i + 1 < len(states):
            loc2, q2 = pencil_pose(states[i + 1], sd)
        else:
            loc2, q2 = loc, q
        S["pencil"].location = loc2
        S["pencil"].rotation_quaternion = q2
        S["pencil"].keyframe_insert("location", frame=2)
        S["pencil"].keyframe_insert("rotation_quaternion", frame=2)
        sc.frame_set(1)
        film_f = info["f0"] + i
        sc.render.filepath = os.path.join(out_dir, f"f_{film_f:04d}.png")
        bpy.ops.render.render(write_still=True)
        done += 1
        el = time.time() - t_start
        print(f"[{shot}] frame {film_f} t={t:.2f}s  {el / done:.1f}s/frame", flush=True)
    tot = time.time() - t_start
    with open(os.path.join(cc.TMP, "render_times.txt"), "a") as fh:
        fh.write(f"{shot}\tframes {fr[0]}-{fr[1]} step {o['step']}\t{o['pct']}%\t{o['samples']} spp\t{tot:.0f}s\t{tot / max(1, done):.1f}s/frame\n")


def render_s0(o):
    """Frontal still of the finished sketch, framed exactly on camera C's overscan (orthographic, top-down),
    lit by the same lamp as shot B3. This is the first stage of sequence C."""
    S = setup("S0", o)
    sc = S["sc"]
    S["pencil"].hide_render = True
    W_, H_ = cc.SKETCH_MM
    cam = S["cam"]
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = W_ * MM
    cam.data.dof.use_dof = False
    cam.location = Vector((W_ / 2 * MM, H_ / 2 * MM, 0.3))
    cam.rotation_euler = (0, 0, 0)
    cam.data.clip_end = 1.0
    sc.render.resolution_x, sc.render.resolution_y = cc.STAGE_W, cc.STAGE_H
    sc.render.resolution_percentage = o["pct"]
    sc.render.use_motion_blur = False
    sc.cycles.samples = max(o["samples"], 64)
    ld = S["lamp"].data
    ld.energy = SHOTS["S0"]["lamp"]["energy"]
    ld.spot_size = math.radians(70)
    c = np.array((96.0, 54.0)) * MM
    look_at(S["lamp"], S["lamp"].location, (c[0], c[1], 0.0))
    S["now"].outputs[0].default_value = 99.0
    out = o["out"] or os.path.join(cc.TMP, "stages")
    os.makedirs(out, exist_ok=True)
    sc.render.filepath = os.path.join(out, "sketch.png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    # the same sheet before the drawing: background for the clean-line and later stages
    S["now"].outputs[0].default_value = -5.0
    sc.render.filepath = os.path.join(out, "paper_blank.png")
    bpy.ops.render.render(write_still=True)
    print("S0 still", time.time() - t0)


if __name__ == "__main__":
    o = args()
    if o["shot"] == "S0":
        render_s0(o)
    else:
        render(o["shot"], o)
