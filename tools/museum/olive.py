"""Procedural olive trees (Olea europaea) for the museum's garden (1 January 2027).

Poly Haven, the source of every other plant here, has no olive tree, so these are generated: a gnarled trunk of two or
three twisting stems, an open crown of branches, and foliage of small sprigs of narrow leaves, dark grey-green above and
silver beneath. The bark and the sprigs are painted here with numpy, so nothing is downloaded and nothing is licensed.

make_olive(seed) returns a hidden mesh object (origin at the foot of the trunk, height in ob["h"]) in the form museum4's
put() expects of a prototype, with two materials: olive_bark and olive_leaf (alpha-clipped cards).
"""
import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

TEX = {}


# ------------------------------------------------------------------------------------------------ textures
def _smooth_noise(h, w, cells_y, cells_x, rng):
    """Value noise: a coarse random lattice, upsampled with a smoothstep blend (tileable in x)."""
    g = rng.random((cells_y + 2, cells_x + 1))
    g[:, -1] = g[:, 0]
    ys = np.linspace(0, cells_y, h, endpoint=False)
    xs = np.linspace(0, cells_x, w, endpoint=False)
    y0, x0 = ys.astype(int), xs.astype(int)
    fy, fx = ys - y0, xs - x0
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    a = g[y0][:, x0]
    b = g[y0][:, x0 + 1]
    c = g[y0 + 1][:, x0]
    d = g[y0 + 1][:, x0 + 1]
    top = a + (b - a) * fx[None, :]
    bot = c + (d - c) * fx[None, :]
    return top + (bot - top) * fy[:, None]


def _image(name, rgba):
    h, w = rgba.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=True)
    im.pixels.foreach_set(np.ascontiguousarray(rgba[::-1]).reshape(-1).astype(np.float32))
    im.pack()
    return im


def bark_image():
    if "bark" in TEX:
        return TEX["bark"]
    rng = np.random.default_rng(7)
    H, W = 1024, 512
    # long vertical fissures (noise stretched along the stem), finer cracks, and a few pale lichen flecks
    f = 0.55 * _smooth_noise(H, W, 6, 22, rng) + 0.3 * _smooth_noise(H, W, 18, 60, rng) + 0.15 * _smooth_noise(H, W, 60, 120, rng)
    fiss = np.clip((f - 0.36) / 0.3, 0, 1) ** 0.7               # 0 in the crevices, 1 on the ridges
    tone = 0.85 + 0.3 * _smooth_noise(H, W, 10, 8, rng)
    base = np.array([0.40, 0.37, 0.33])
    crev = np.array([0.10, 0.09, 0.085])
    col = crev[None, None, :] + (base - crev)[None, None, :] * fiss[:, :, None]
    col *= tone[:, :, None]
    lich = np.clip((_smooth_noise(H, W, 30, 30, rng) - 0.78) * 6, 0, 1)[:, :, None]
    col = col * (1 - 0.5 * lich) + np.array([0.56, 0.58, 0.50])[None, None, :] * 0.5 * lich
    rgba = np.concatenate([np.clip(col, 0, 1), np.ones((H, W, 1))], axis=2)
    TEX["bark"] = _image("olive_bark_tex", rgba)
    return TEX["bark"]


def _leaf(img, cx, cy, ang, L, Wd, colour, rib):
    """Paint one narrow pointed leaf from (cx, cy) along angle ang (pixels), antialiased, into img (H x W x 4)."""
    H, W = img.shape[:2]
    ca, sa = math.cos(ang), math.sin(ang)
    ex, ey = cx + ca * L, cy + sa * L
    x0, x1 = int(max(0, min(cx, ex) - Wd - 2)), int(min(W - 1, max(cx, ex) + Wd + 2))
    y0, y1 = int(max(0, min(cy, ey) - Wd - 2)), int(min(H - 1, max(cy, ey) + Wd + 2))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1].astype(np.float32)
    u = (xx - cx) * ca + (yy - cy) * sa                         # along the leaf
    v = -(xx - cx) * sa + (yy - cy) * ca                        # across it
    t = np.clip(u / L, 0, 1)
    half = Wd * 0.5 * np.sin(np.pi * t) ** 0.85 * (1 - 0.25 * t)   # lanceolate: widest just below the middle
    d = half - np.abs(v)
    a = np.clip(d + 0.5, 0, 1) * ((u > 0) & (u < L))
    shade = colour * (0.88 + 0.22 * t[..., None]) * (1 - 0.12 * np.clip(np.abs(v) / (half + 1e-3), 0, 1)[..., None])
    shade = np.where((np.abs(v) < 0.7)[..., None] & (t[..., None] > 0.05), shade * 0.6 + rib * 0.4, shade)
    sub = img[y0:y1 + 1, x0:x1 + 1]
    sub[..., :3] = sub[..., :3] * (1 - a[..., None]) + shade * a[..., None]
    sub[..., 3] = np.maximum(sub[..., 3], a)


def leaf_image():
    """A 2 x 2 atlas of olive sprigs: a fine twig with pairs of narrow leaves, about half dark and half silver."""
    if "leaf" in TEX:
        return TEX["leaf"]
    rng = random.Random(11)
    N = 1024
    img = np.zeros((N, N, 4), np.float32)
    img[..., :3] = (0.45, 0.49, 0.40)                           # the colour that bleeds into the clipped edges
    dark, mid, silver = np.array([0.40, 0.45, 0.33]), np.array([0.56, 0.60, 0.48]), np.array([0.76, 0.79, 0.72])
    for cell in range(4):
        ox, oy = (cell % 2) * 512, (cell // 2) * 512
        # the twig: from the bottom centre, curving up and a little sideways
        bend = rng.uniform(-0.5, 0.5)
        pts = []
        for i in range(40):
            t = i / 39
            pts.append((ox + 256 + bend * 120 * t * t + 18 * math.sin(t * 3 + cell), oy + 500 - 470 * t))
        for (x, y) in pts:
            img[int(y) - 1:int(y) + 2, int(x) - 1:int(x) + 2, :3] = (0.24, 0.21, 0.17)
            img[int(y) - 1:int(y) + 2, int(x) - 1:int(x) + 2, 3] = 1.0
        n_pairs = rng.randint(11, 14)
        for k in range(n_pairs):
            t = 0.12 + 0.86 * k / n_pairs
            i = min(38, int(t * 39))
            (x, y), (x2, y2) = pts[i], pts[i + 1]
            along = math.atan2(y2 - y, x2 - x)
            for side in (-1, 1):
                ang = along + side * rng.uniform(0.45, 0.85)
                L = rng.uniform(120, 165) * (1.0 - 0.3 * t)
                Wd = L * rng.uniform(0.22, 0.28)
                r = rng.random()
                col = silver if r < 0.45 else (mid if r < 0.8 else dark)
                col = col * rng.uniform(0.9, 1.08)
                _leaf(img, x, y, ang, L, Wd, col, col * 1.25 + 0.05)
        # a side twig from the lower third, with its own pairs
        (x0b, y0b) = pts[12]
        side = -1 if bend > 0 else 1
        for k in range(rng.randint(5, 7)):
            t = k / 6
            x, y = x0b + side * 150 * t, y0b - 120 * t
            for s2 in (-1, 1):
                ang = math.atan2(-120, side * 150) + s2 * rng.uniform(0.5, 0.9)
                L = rng.uniform(100, 140) * (1 - 0.3 * t)
                r = rng.random()
                col = silver if r < 0.45 else (mid if r < 0.8 else dark)
                _leaf(img, x, y, ang, L, L * rng.uniform(0.22, 0.28), col * rng.uniform(0.9, 1.08), col * 1.25 + 0.05)
        # the tip: one leaf straight on
        (x, y), (x2, y2) = pts[-2], pts[-1]
        _leaf(img, x2, y2, math.atan2(y2 - y, x2 - x), 70, 13, mid, mid * 1.3)
    img[..., :3] = np.clip(img[..., :3], 0, 1)
    TEX["leaf"] = _image("olive_leaf_tex", img)
    return TEX["leaf"]


# ------------------------------------------------------------------------------------------------ materials
def _bsdf_material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    return m, nt, b


def bark_material():
    m = bpy.data.materials.get("olive_bark")
    if m:
        return m
    m, nt, b = _bsdf_material("olive_bark")
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bark_image()
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.92
    return m


def leaf_material():
    m = bpy.data.materials.get("olive_leaf")
    if m:
        return m
    m, nt, b = _bsdf_material("olive_leaf")
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = leaf_image()
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    # alpha clipped at one half: a Math "round" between the texture's alpha and the shader is what the glTF exporter reads
    # as alpha mode MASK, and Cycles sees the same hard edge
    r = nt.nodes.new("ShaderNodeMath")
    r.operation = "ROUND"
    nt.links.new(t.outputs["Alpha"], r.inputs[0])
    nt.links.new(r.outputs[0], b.inputs["Alpha"])
    b.inputs["Roughness"].default_value = 0.55
    for k in ("Subsurface Weight", "Transmission Weight"):
        if k in b.inputs:
            b.inputs[k].default_value = 0.0
    if hasattr(m, "blend_method"):
        try:
            m.blend_method = "CLIP"
        except Exception:
            pass
    return m


# ------------------------------------------------------------------------------------------------ geometry
class _Mesh:
    def __init__(self):
        self.v, self.f, self.uv, self.mi = [], [], [], []

    def tube(self, pts, radii, sides, gnarl, rng, uscale=1.0):
        """A tube along pts (list of Vector) with radii; ridged and lumpy (gnarl), UVs wrapping the bark around it."""
        n = len(pts)
        # parallel-transport frames
        tangents = []
        for i in range(n):
            a, b = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
            tangents.append((b - a).normalized())
        up = Vector((0, 0, 1)) if abs(tangents[0].z) < 0.95 else Vector((1, 0, 0))
        nrm = tangents[0].cross(up).normalized()
        base = len(self.v)
        s_acc = 0.0
        phase = rng.uniform(0, 6.28)
        for i in range(n):
            if i:
                s_acc += (pts[i] - pts[i - 1]).length
                axis = tangents[i - 1].cross(tangents[i])
                if axis.length > 1e-6:
                    ang = tangents[i - 1].angle(tangents[i])
                    nrm = Quaternion(axis.normalized(), ang) @ nrm
            bi = tangents[i].cross(nrm).normalized()
            r = radii[i]
            twist = s_acc * 1.3 + phase
            for k in range(sides + 1):
                th = 2 * math.pi * k / sides
                ridge = 1.0 + gnarl * (0.55 * math.sin(4 * th + twist) + 0.3 * math.sin(7 * th - 1.7 * twist) + 0.25 * math.sin(2 * th + 0.6 * twist))
                rr = r * max(0.55, ridge)
                p = pts[i] + (nrm * math.cos(th) + bi * math.sin(th)) * rr
                self.v.append(p)
                self.uv.append((k / sides * uscale, s_acc / (2 * math.pi * max(0.05, radii[0])) * uscale * 0.5))
        for i in range(n - 1):
            for k in range(sides):
                a = base + i * (sides + 1) + k
                b = a + sides + 1
                self.f.append((a, a + 1, b + 1, b))
                self.mi.append(0)

    def card(self, c, normal, up, size, cell, rot):
        """One sprig card centred at c, facing normal; atlas cell 0..3."""
        right = up.cross(normal)
        if right.length < 1e-4:
            right = Vector((1, 0, 0))
        right.normalize()
        up2 = normal.cross(right).normalized()
        q = Quaternion(normal, rot)
        right, up2 = q @ right, q @ up2
        h = size * 0.5
        ox, oy = (cell % 2) * 0.5, (cell // 2) * 0.5
        base = len(self.v)
        # the twig's foot (bottom centre of the cell) sits at c: the sprig grows out from the branch
        for (sx, sy, u, v) in ((-1, 0, 0, 0), (1, 0, 1, 0), (1, 2, 1, 1), (-1, 2, 0, 1)):
            self.v.append(c + right * (sx * h) + up2 * (sy * h))
            self.uv.append((ox + u * 0.5, 1.0 - (oy + (1 - v) * 0.5)))
        self.f.append((base, base + 1, base + 2, base + 3))
        self.mi.append(1)


def _bezier(p0, p1, p2, n):
    return [p0 * ((1 - t) ** 2) + p1 * (2 * (1 - t) * t) + p2 * (t * t) for t in (i / (n - 1) for i in range(n))]


def make_olive(seed, name=None, height=6.0, leafiness=1.0, girth=1.0, stems=None, leaf=1.0, spread=1.0):
    """girth < 1 and stems 1-2 make a young, slender tree (2 January 2027: the garden's delicate olives)"""
    rng = random.Random(seed)
    nprng = np.random.default_rng(seed)
    M = _Mesh()
    tips = []
    n_stems = stems if stems else rng.choice((2, 3, 3))
    trunk_h = height * rng.uniform(0.24, 0.3) * (1.0 + 0.5 * (1.0 - girth))
    spin = rng.choice((-1, 1))
    for s in range(n_stems):
        a = 2 * math.pi * s / n_stems + rng.uniform(-0.3, 0.3)
        # the stems rise close together and wind round one another, as an old olive's fused trunks do
        pts = []
        lean = rng.uniform(0.15, 0.32) * height / 6.0
        for i in range(16):
            t = i / 15
            ang = a + spin * t * rng.uniform(0.8, 1.4)
            rad = (0.1 + 0.12 * math.sin(t * math.pi)) * girth + lean * t * t
            pts.append(Vector((math.cos(ang) * rad, math.sin(ang) * rad, -0.05 + t * trunk_h * rng.uniform(0.97, 1.03))))
        top = pts[-1]
        r0 = rng.uniform(0.15, 0.2) * height / 6.0 * girth
        radii = [r0 * (1.6 - 0.6 * min(1, i / 3)) * (1 - 0.35 * i / 15) for i in range(16)]
        M.tube(pts, radii, 12, 0.24, rng)
        # primary branches from the stem's top, spread all round: together the stems make one rounded crown
        nb = rng.randint(3, 4)
        for b in range(nb):
            ba = a + (b - (nb - 1) / 2) * rng.uniform(0.7, 1.1) + rng.uniform(-0.3, 0.3)
            reach = height * rng.uniform(0.2, 0.36) * spread
            rise = height * rng.uniform(0.3, 0.5)
            p0 = top
            p2 = top + Vector((math.cos(ba) * reach, math.sin(ba) * reach, rise))
            p1 = (p0 + p2) * 0.5 + Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), -rise * 0.15))
            bp = _bezier(p0, p1, p2, 9)
            br = [radii[-1] * 0.7 * (1 - 0.75 * i / 8) + 0.01 * girth for i in range(9)]
            M.tube(bp, br, 8, 0.12, rng)
            # secondary branches along the outer half, each ending in foliage
            for c in range(rng.randint(3, 5)):
                i0 = rng.randint(3, 7)
                q0 = bp[i0]
                ca = ba + rng.uniform(-1.5, 1.5)
                L = height * rng.uniform(0.1, 0.2) * spread
                q2 = q0 + Vector((math.cos(ca) * L, math.sin(ca) * L, L * rng.uniform(-0.1, 0.6)))
                q1 = (q0 + q2) * 0.5 + Vector((0, 0, -L * 0.12))
                cp = _bezier(q0, q1, q2, 5)
                M.tube(cp, [br[i0] * 0.7 * (1 - 0.7 * i / 4) + 0.006 for i in range(5)], 5, 0.05, rng)
                tips.append((cp, (q2 - q0).normalized()))
            tips.append((bp[4:], (p2 - p0).normalized()))
    # foliage: sprig cards clustered around the ends of the branches, an open, airy crown with gaps of sky
    for (path, d) in tips:
        n_cards = int(rng.randint(34, 46) * leafiness)
        for _ in range(n_cards):
            p = path[rng.randint(max(0, len(path) - 4), len(path) - 1)]
            g3 = lambda m, sd: m + max(-1.6, min(1.6, rng.gauss(0, 1))) * sd
            off = Vector((g3(0, 0.5), g3(0, 0.5), g3(0.05, 0.32))) * (height / 6.0) * spread
            c = p + off
            out = (off + d * 0.4 + Vector((0, 0, 0.25))).normalized()
            nrm = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0.3, 0.8))).normalized()
            M.card(c, nrm, out, rng.uniform(0.38, 0.55) * (height / 6.0) * leaf, rng.randint(0, 3), rng.uniform(-0.6, 0.6))
    me = bpy.data.meshes.new(name or f"olive_{seed}")
    me.from_pydata([tuple(v) for v in M.v], [], M.f)
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            uvl.data[li].uv = M.uv[me.loops[li].vertex_index]
    me.materials.append(bark_material())
    me.materials.append(leaf_material())
    for poly, mi in zip(me.polygons, M.mi):
        poly.material_index = mi
        poly.use_smooth = mi == 0
    ob = bpy.data.objects.new(name or f"olive_{seed}", me)
    bpy.context.collection.objects.link(ob)
    vs = np.array([v.co[:] for v in me.vertices])
    lo, hi = vs.min(0), vs.max(0)
    me.transform(Matrix.Translation((0, 0, -lo[2])))
    ob["h"] = float(hi[2] - lo[2])
    return ob
