"""
Procedural Mexican fan palms (Washingtonia robusta): the tall, slender Los Angeles street palm.

Each prototype is one mesh: a slightly leaning, gently curved trunk with a flared base, ring texture and a darker
"boot" under the crown; a crown of ~30 palmate leaves (petiole + pleated fan whose outer half splits into drooping
segments), young leaves upright, old ones hanging; optionally a skirt of dead brown fronds. Geometry only (no alpha
textures), so silhouettes stay crisp against the sky and instancing stays cheap (~14k triangles per palm).
"""
from __future__ import annotations

import math

import bpy
import numpy as np


def _mat(name, color, rough, trans=0.0, sheen=0.0, bump=None):
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if trans > 0:
        b.inputs["Transmission Weight"].default_value = 0.0
        try:
            b.inputs["Subsurface Weight"].default_value = trans
            b.inputs["Subsurface Radius"].default_value = (0.02, 0.03, 0.01)
        except KeyError:
            pass
    # per-object and per-position colour variation (no two palms identical)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.9 if bump is None else 3.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs["Factor"].default_value = 0.55
    mix.inputs[6].default_value = (*color, 1)
    nt.links.new(nz.outputs["Color"], mix.inputs[7])
    gain = nt.nodes.new("ShaderNodeMath")
    gain.operation = "MULTIPLY"
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    if bump == "rings":
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.wave_type = "BANDS"
        wv.bands_direction = "Z"
        wv.inputs["Scale"].default_value = 6.0
        wv.inputs["Distortion"].default_value = 3.0
        wv.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = 0.6
        nt.links.new(wv.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def materials():
    return dict(
        bark=_mat("palm_bark", (0.21, 0.185, 0.155), 0.85, bump="rings"),
        boot=_mat("palm_boot", (0.17, 0.12, 0.08), 0.95, bump="rings"),
        frond=_mat("palm_frond", (0.10, 0.16, 0.05), 0.55, trans=0.25),
        dead=_mat("palm_frond_dead", (0.36, 0.27, 0.15), 0.9),
    )


class _Mesh:
    def __init__(self):
        self.V, self.F, self.M = [], [], []
        self.n = 0

    def add(self, verts, faces, mi):
        verts = np.asarray(verts, np.float64).reshape(-1, 3)
        for f in faces:
            self.F.append([i + self.n for i in f])
            self.M.append(mi)
        self.V.append(verts)
        self.n += len(verts)

    def grid(self, P, mi, closed=False):
        """P: (rows, cols, 3) -> quads"""
        r, c = P.shape[:2]
        faces = []
        cc = c if closed else c - 1
        for i in range(r - 1):
            for j in range(cc):
                j1 = (j + 1) % c
                faces.append([i * c + j, i * c + j1, (i + 1) * c + j1, (i + 1) * c + j])
        self.add(P.reshape(-1, 3), faces, mi)


def _leaf(mb, rng, origin, az, el, Lp, R, mi, spread=1.85, nseg=32, droop=0.55, dead=False):
    up = np.array([0.0, 0.0, 1.0])
    d = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
    l = np.cross(d, up)
    if np.linalg.norm(l) < 1e-6:
        l = np.array([1.0, 0.0, 0.0])
    l /= np.linalg.norm(l)
    n = np.cross(l, d)
    # petiole: a thin 4-sided tube, slightly arched
    pts = [origin + d * Lp * t + n * 0.08 * math.sin(math.pi * t) for t in np.linspace(0, 1, 5)]
    ring = []
    for p in pts:
        w = 0.035
        ring.append([p + l * w, p + n * w, p - l * w, p - n * w])
    mb.grid(np.array(ring), mi, closed=True)
    C = origin + d * Lp
    half = spread / 2
    nb = 2 * nseg + 1                                  # boundary vertices: ridge / valley alternating

    def pos(phi, r, extra=0.0, fold=0.0):
        u = math.cos(phi) * d + math.sin(phi) * l
        p = C + u * r + n * fold
        p[2] -= (droop + extra) * R * (r / R) ** 2
        return p

    # inner fan (continuous)
    rin = np.linspace(0.04 * R, 0.55 * R, 4)
    P = np.zeros((len(rin), nb, 3))
    for i, r in enumerate(rin):
        for j in range(nb):
            phi = -half + spread * j / (nb - 1)
            fold = (0.05 if j % 2 else -0.05) * r
            P[i, j] = pos(phi, r, 0.0, fold)
    mb.grid(P, mi)
    # outer split segments: each one droops a little differently
    rout = np.linspace(0.55 * R, R, 4)
    for s_ in range(nseg):
        j0, j1 = 2 * s_, 2 * s_ + 2
        ex = float(rng.uniform(0.0, 0.5 if not dead else 0.2))
        Q = np.zeros((len(rout), 3, 3))
        for i, r in enumerate(rout):
            t = (r - rout[0]) / (rout[-1] - rout[0])
            w = 1.0 - 0.85 * t                            # tapering segment
            for k, jj in enumerate((j0, j0 + 1, j1)):
                phi_c = -half + spread * (j0 + 1) / (nb - 1)
                phi = phi_c + (-half + spread * jj / (nb - 1) - phi_c) * w
                fold = (0.05 if jj % 2 else -0.05) * r * w
                Q[i, k] = pos(phi, r, ex * t * t, fold)
        mb.grid(Q, mi)


def make_palm(name, height=20.0, seed=1, skirt=False, coll=None):
    """Build one palm prototype standing at the origin. Returns the object."""
    rng = np.random.default_rng(seed)
    M = materials()
    mats = [M["bark"], M["boot"], M["frond"], M["dead"]]
    mb = _Mesh()
    # trunk axis: lean + gentle S-curve
    lean_az = rng.uniform(0, 2 * math.pi)
    lean = rng.uniform(0.02, 0.07) * height
    zs = np.linspace(0.0, height, max(24, int(height / 0.35)))
    axis = []
    for z in zs:
        t = z / height
        off = lean * t ** 1.6 + 0.25 * math.sin(t * math.pi * 1.3) * rng.uniform(0.6, 1.0)
        axis.append([off * math.cos(lean_az), off * math.sin(lean_az), z])
    axis = np.array(axis)
    sides = 12
    ang = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    rings = []
    for k, z in enumerate(zs):
        t = z / height
        r = 0.21 + 0.09 * (1 - t) ** 2 + 0.28 * math.exp(-z / 0.7)
        rings.append(axis[k] + np.stack([r * np.cos(ang), r * np.sin(ang), np.zeros(sides)], -1))
    rings = np.array(rings)
    nboot = max(3, int(1.1 / (zs[1] - zs[0])))
    mb.grid(rings[:-nboot + 1], 0, closed=True)
    boot = rings[-nboot:].copy()
    for k in range(len(boot)):                       # the boot: wider, rough, where old leaf bases remain
        c = axis[len(zs) - nboot + k]
        boot[k] = c + (boot[k] - c) * (1.35 + 0.25 * k / len(boot))
    mb.grid(boot, 1, closed=True)
    top = axis[-1] + np.array([0, 0, 0.15])
    # crown
    nleaf = int(rng.integers(34, 42))
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(nleaf):
        t = i / (nleaf - 1)                           # 0 = youngest (upright), 1 = oldest (hanging)
        el = math.radians(72 - 115 * t ** 0.9 + rng.uniform(-8, 8))
        az = i * golden + rng.uniform(-0.2, 0.2)
        o = top + np.array([math.cos(az) * 0.18, math.sin(az) * 0.18, -0.35 * t])
        _leaf(mb, rng, o, az, el, rng.uniform(1.3, 1.9), rng.uniform(1.2, 1.6), 2,
              spread=rng.uniform(1.7, 2.0), droop=0.35 + 0.4 * t)
    if skirt:
        for i in range(int(rng.integers(18, 26))):
            az = i * golden * 1.7 + rng.uniform(-0.3, 0.3)
            o = top + np.array([math.cos(az) * 0.3, math.sin(az) * 0.3, -0.9 - rng.uniform(0, 1.6)])
            _leaf(mb, rng, o, az, math.radians(-82 + rng.uniform(-5, 5)), rng.uniform(0.6, 1.1),
                  rng.uniform(0.9, 1.2), 3, spread=rng.uniform(0.5, 0.8), nseg=12, droop=0.1, dead=True)
    V = np.concatenate(mb.V)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", V.astype(np.float32).ravel())
    sizes = np.array([len(f) for f in mb.F], np.int32)
    me.loops.add(int(sizes.sum()))
    me.loops.foreach_set("vertex_index", np.concatenate(mb.F).astype(np.int32))
    me.polygons.add(len(mb.F))
    starts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32)
    me.polygons.foreach_set("loop_start", starts)
    me.polygons.foreach_set("material_index", np.array(mb.M, np.int32))
    for m in mats:
        me.materials.append(m)
    me.update(calc_edges=True)
    me.validate()
    for p in me.polygons:
        p.use_smooth = p.material_index in (0, 1)
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    return ob


VARIANTS = [  # (height m, skirt)
    (15.0, False), (19.0, True), (23.0, False), (26.0, False), (29.0, True),
]


def prototypes(coll):
    return [make_palm(f"proto_palm_{i}", h, seed=100 + i, skirt=sk, coll=coll) for i, (h, sk) in enumerate(VARIANTS)]
