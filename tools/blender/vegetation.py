"""
PARALLAX vegetation & rock pipeline: CC0 Poly Haven plants/rocks -> web-ready, LOD'd GLBs + impostor atlases.

Run with the Blender-as-a-module Python (bpy 5.x):

    PH_CACHE=/path/to/cache GLTF_TRANSFORM=/path/to/gltf-transform \
    python tools/blender/vegetation.py [ids...] [--skip-impostor] [--no-export]

Sources are fetched first with tools/assets/fetch_polyhaven.py (same PH_CACHE, resolution 1k).
Outputs go to app/public/models/vegetation/ (GLBs, impostors/*.webp, manifest.json); reviews (Cycles previews,
contact sheet) go to VEG_WORK.

Conventions (see pxkit): metres, Blender +Z up (glTF/three.js +Y up), origin at the trunk base / footprint centre on
the ground. Frame 0 of an impostor looks at the tree from three.js +Z (Blender -Y).

Trees
  The Poly Haven trees model every leaf/needle twig as geometry (0.5-17 M triangles), so a decimate is useless and
  random thinning of 5 cm leaves cannot reach 15 k triangles. Instead:
  * wood = trunk + branches whose island is larger than `twig_max`; welded, then trunk and branches are collapse-
    decimated separately (45/55 % of the budget) - only the branch pieces the budget can afford (~16 tris each) are
    kept - and triangles lying off the source surface (decimation slivers) are removed.
  * foliage = leaf/twig islands + small branch islands. It is replaced by *cluster cards*: the foliage volume is
    voxelised (voxel size solved so the occupied voxel count matches the card budget); each occupied voxel gets one
    double-sided quad at the area-weighted centroid, facing outward from the trunk axis with random tilt/roll.
    The quads sample a 2x2 atlas of "cluster sprites": real foliage cut out of the tree in a sphere and rendered
    orthographically with Cycles (unlit albedo + alpha, and a tangent-space normal map from camera-space normals).
    LOD0 and LOD1 use their own atlases (smaller voxels / larger voxels).
  * card vertex normals are bent towards the crown-centre radial direction (soft volumetric shading).
  * "_wind" vertex attribute (vec4, glTF custom attribute _WIND): x = height / tree height, y = horizontal distance
    from the trunk axis / crown radius, z = per-card random phase (0 on wood), w = 1 on leaves, 0 on wood.
  Impostor: the *full* source tree is rendered from 8 azimuths (45 deg steps, 8 deg above the horizon, orthographic)
  into a horizontal atlas; colour = unlit albedo, straight alpha; normal = object-space (three.js axes) encoded *0.5+0.5.
Shrubs / grass / fern: one variant, leaf islands thinned (survivors scaled up), simplified with meshoptimizer.
Rocks: collapse decimate, tangent-space normal map baked from the high-poly (incl. its normal map) with Cycles.
"""
from __future__ import annotations

import json
import math
import zlib
import os
import random
import shutil
import struct
import subprocess
import sys
import time

import bpy  # noqa: E402  (must precede bmesh / mathutils)
import bmesh
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pxkit  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(REPO, "app", "public", "models", "vegetation")
IMP = os.path.join(OUT, "impostors")
CACHE = os.environ.get("PH_CACHE", os.path.expanduser("~/.cache/polyhaven"))
WORK = os.environ.get("VEG_WORK", "/tmp/parallax-veg")
HDRI = os.path.join(REPO, "app", "public", "env", "venice_sunset_1k.hdr")
GT = os.environ.get("GLTF_TRANSFORM", "npx --yes @gltf-transform/cli@4")
RES = "1k"
THREADS = int(os.environ.get("VEG_THREADS", "3"))

# --------------------------------------------------------------------------------------------- asset table
# node: glTF node(s) to keep (Poly Haven packs several variants per file). twig_max: wood islands with a bounding
# diagonal below this (m) are treated as foliage. wood0/wood1: triangle budgets for the wood. cards0/1: card budget.
TREES = {
    "jacaranda_tree": dict(node=["jacaranda_tree_LOD0"], wood_tex=1024, twig_max=1.6, wood0=7000, wood1=900, cards0=17000, cards1=1950),
    "island_tree_01": dict(node=["island_tree_01_LOD0"], twig_max=0.35, wood0=4500, wood1=900, cards0=10000, cards1=1950),
    "island_tree_02": dict(node=["island_tree_02_LOD0"], twig_max=0.35, wood0=4500, wood1=900, cards0=10000, cards1=1950),
    "tree_small_02": dict(node=["tree_small_02_LOD0"], twig_max=0.3, wood0=4000, wood1=800, cards0=10500, cards1=2050),
    "pine_tree_01": dict(node=["pine_tree_01_b_LOD0"], up_bias=0.8, sprite_elev=1.0, sprite_depth=0.9, card_scale=1.6, wood_tex=1024, twig_max=0.5, wood0=5000, wood1=800, cards0=18000, cards1=2050),
    "fir_tree_01": dict(node=["fir_tree_01_b_LOD0"], up_bias=0.8, sprite_elev=1.0, sprite_depth=0.9, card_scale=1.6, twig_max=0.5, wood0=4000, wood1=700, cards0=10500, cards1=2150),
}
# keep: fraction of leaf islands kept (survivors scaled by keep**-grow); target: final triangle budget.
SHRUBS = {
    "searsia_lucida": dict(kind="shrub", node=["searsia_lucida_a_LOD0"], keep=0.3, target=4000, min_island=0.015, quads=True, wood_target=1100),
    "shrub_02": dict(kind="shrub", node=["shrub_02_a"], keep=0.75, target=4000),
    "shrub_03": dict(kind="shrub", node=["shrub_03_a"], keep=1.0, target=4000),
    "shrub_04": dict(kind="shrub", node=["shrub_04"], keep=0.45, target=4000, regroup=4),
    "fern_02": dict(kind="shrub", node=["fern_02_b"], keep=1.0, target=4000),
    "grass_medium_01": dict(kind="grass", node=["grass_medium_01_mid_a_LOD0", "grass_medium_01_tall_a_LOD0", "grass_medium_01_tall_c_LOD0"], keep=0.6, target=1500, patch=True),
}
ROCKS = {
    "boulder_01": dict(target=6000),
    "namaqualand_boulder_02": dict(target=6000),
    "namaqualand_boulder_04": dict(target=6000),
    "rock_moss_set_01": dict(target=6000),
    "mountainside": dict(target=15000),
}


def log(*a):
    print("[veg]", *a, flush=True)


def sh(cmd: str) -> str:
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{cmd}\n{r.stdout}\n{r.stderr}")
    return r.stdout


# --------------------------------------------------------------------------------------------- source handling


def source_gltf(asset_id: str) -> str:
    p = os.path.join(CACHE, asset_id, RES, f"{asset_id}_{RES}.gltf")
    if not os.path.exists(p):
        raise FileNotFoundError(f"{p}: run tools/assets/fetch_polyhaven.py {asset_id} --res {RES} --cache {CACHE}")
    return p


def source_info(asset_id: str) -> dict:
    with open(os.path.join(CACHE, asset_id, "info.json")) as f:
        return json.load(f)


def subset_gltf(src: str, keep_nodes: list[str], dst: str) -> str:
    """Write a glTF with only `keep_nodes` (and only their bytes of the .bin) - avoids importing 17 M triangle files."""
    g = json.load(open(src))
    keep = [i for i, n in enumerate(g["nodes"]) if n.get("name") in keep_nodes]
    if len(keep) != len(keep_nodes):
        raise KeyError(f"{src}: nodes {keep_nodes} not all found")
    meshes = sorted({g["nodes"][i]["mesh"] for i in keep})
    accs = set()
    for m in meshes:
        for p in g["meshes"][m]["primitives"]:
            accs |= set(p["attributes"].values())
            accs.add(p["indices"])
    bvs = sorted({g["accessors"][a]["bufferView"] for a in accs})
    out = bytearray()
    new_bv = []
    with open(os.path.join(os.path.dirname(src), g["buffers"][0]["uri"]), "rb") as f:
        for b in bvs:
            v = dict(g["bufferViews"][b])
            f.seek(v.get("byteOffset", 0))
            data = f.read(v["byteLength"])
            while len(out) % 4:
                out.append(0)
            v["byteOffset"] = len(out)
            out += data
            new_bv.append(v)
    bv_idx = {b: i for i, b in enumerate(bvs)}
    acc_list = sorted(accs)
    acc_idx = {a: i for i, a in enumerate(acc_list)}
    new_acc = []
    for a in acc_list:
        x = dict(g["accessors"][a])
        x["bufferView"] = bv_idx[x["bufferView"]]
        new_acc.append(x)
    new_meshes = []
    for m in meshes:
        mm = json.loads(json.dumps(g["meshes"][m]))
        for p in mm["primitives"]:
            p["attributes"] = {k: acc_idx[v] for k, v in p["attributes"].items()}
            p["indices"] = acc_idx[p["indices"]]
        new_meshes.append(mm)
    m_idx = {m: i for i, m in enumerate(meshes)}
    nodes = []
    for i in keep:
        n = dict(g["nodes"][i])
        n["mesh"] = m_idx[n["mesh"]]
        n.pop("children", None)
        if len(keep) == 1:
            n.pop("translation", None)
        nodes.append(n)
    g2 = dict(g, nodes=nodes, meshes=new_meshes, accessors=new_acc, bufferViews=new_bv, scenes=[{"nodes": list(range(len(nodes)))}], scene=0)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    binname = os.path.splitext(os.path.basename(dst))[0] + ".bin"
    g2["buffers"] = [{"uri": binname, "byteLength": len(out)}]
    rel = os.path.relpath(os.path.dirname(src), os.path.dirname(dst))
    for im in g2.get("images", []):
        im["uri"] = os.path.join(rel, im["uri"])
    with open(os.path.join(os.path.dirname(dst), binname), "wb") as f:
        f.write(out)
    with open(dst, "w") as f:
        json.dump(g2, f)
    return dst


def import_source(asset_id: str, nodes: list[str] | None) -> list[bpy.types.Object]:
    src = source_gltf(asset_id)
    if nodes:
        src = subset_gltf(src, nodes, os.path.join(WORK, "src", f"{asset_id}.gltf"))
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=src)
    objs = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    for o in [o for o in bpy.data.objects if o not in before and o.type != "MESH"]:
        bpy.data.objects.remove(o)
    for o in objs:
        o.parent = None
    bpy.context.view_layer.update()
    for o in objs:
        me = o.data
        me.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
    return objs


def alpha_image(asset_id: str, mat: bpy.types.Material) -> bpy.types.Image | None:
    """Poly Haven ships cut-outs as separate *_alpha_<res>.png next to the JPEG colour map."""
    tex = base_color_image(mat)
    if not tex or not tex.image:
        return None
    name = os.path.basename(tex.image.filepath or tex.image.name)
    stem = name.split("_diff")[0] if "_diff" in name else None
    if not stem:
        return None
    p = os.path.join(CACHE, asset_id, RES, "textures", f"{stem}_alpha_{RES}.png")
    if not os.path.exists(p):
        return None
    img = bpy.data.images.load(p, check_existing=True)
    img.colorspace_settings.name = "Non-Color"
    return img


def bsdf_of(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def upstream_image(sock):
    for l in sock.links:
        n = l.from_node
        if n.type == "TEX_IMAGE":
            return n
        for i in n.inputs:
            if i.is_linked:
                r = upstream_image(i)
                if r:
                    return r
    return None


def base_color_image(mat):
    return upstream_image(bsdf_of(mat).inputs["Base Color"])


# --------------------------------------------------------------------------------------------- mesh arrays


class MeshData:
    """Triangle soup view of a mesh: co (V,3), tri (T,3) vertex ids, uv (T,3,2), mi (T,), materials."""

    def __init__(self, co, tri, uv, mi, materials, nrm=None):
        self.co, self.tri, self.uv, self.mi, self.materials, self.nrm = co, tri, uv, mi, materials, nrm

    @staticmethod
    def from_object(o: bpy.types.Object) -> "MeshData":
        me = o.data
        me.calc_loop_triangles()
        nt = len(me.loop_triangles)
        tri = np.empty(nt * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", tri)
        loops = np.empty(nt * 3, np.int32)
        me.loop_triangles.foreach_get("loops", loops)
        mi = np.empty(nt, np.int32)
        me.loop_triangles.foreach_get("material_index", mi)
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        uvl = me.uv_layers.active
        uv_all = np.empty(len(me.loops) * 2, np.float32)
        uvl.data.foreach_get("uv", uv_all)
        uv = uv_all.reshape(-1, 2)[loops].reshape(-1, 3, 2)
        cn = np.empty(len(me.loops) * 3, np.float32)
        me.corner_normals.foreach_get("vector", cn)
        nrm = cn.reshape(-1, 3)[loops].reshape(-1, 3, 3)
        return MeshData(co.reshape(-1, 3), tri.reshape(-1, 3), uv, mi, list(me.materials), nrm)

    def subset(self, mask) -> "MeshData":
        tri = self.tri[mask]
        used, inv = np.unique(tri.ravel(), return_inverse=True)
        return MeshData(self.co[used], inv.reshape(-1, 3).astype(np.int32), self.uv[mask], self.mi[mask], self.materials,
                        None if self.nrm is None else self.nrm[mask])

    @property
    def ntri(self):
        return len(self.tri)

    def centroids(self):
        return self.co[self.tri].mean(1)

    def areas(self):
        p = self.co[self.tri]
        return 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)


def concat(parts: list[MeshData]) -> MeshData:
    mats = []
    for p in parts:
        for m in p.materials:
            if m not in mats:
                mats.append(m)
    co, tri, uv, mi, nrm = [], [], [], [], []
    off = 0
    for p in parts:
        co.append(p.co)
        tri.append(p.tri + off)
        off += len(p.co)
        uv.append(p.uv)
        remap = np.array([mats.index(m) for m in p.materials] or [0], np.int32)
        mi.append(remap[p.mi])
        nrm.append(p.nrm if p.nrm is not None else np.zeros((p.ntri, 3, 3), np.float32))
    return MeshData(np.concatenate(co), np.concatenate(tri), np.concatenate(uv), np.concatenate(mi), mats, np.concatenate(nrm))


def build_object(name: str, d: MeshData, attrs: dict[str, np.ndarray] | None = None, custom_normals=True) -> bpy.types.Object:
    t = d.tri
    ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
    if not ok.all():
        d = MeshData(d.co, d.tri[ok], d.uv[ok], d.mi[ok], d.materials, None if d.nrm is None else d.nrm[ok])
    me = bpy.data.meshes.new(name)
    nt = d.ntri
    me.vertices.add(len(d.co))
    me.vertices.foreach_set("co", d.co.astype(np.float32).ravel())
    me.loops.add(nt * 3)
    me.loops.foreach_set("vertex_index", d.tri.astype(np.int32).ravel())
    me.polygons.add(nt)
    me.polygons.foreach_set("loop_start", np.arange(0, nt * 3, 3, dtype=np.int32))
    me.polygons.foreach_set("material_index", d.mi.astype(np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(nt, bool))
    uvl = me.uv_layers.new(name="UVMap")
    uvl.data.foreach_set("uv", d.uv.astype(np.float32).ravel())
    for m in d.materials:
        me.materials.append(m)
    me.update(calc_edges=True)
    me.validate(clean_customdata=False)
    if custom_normals and d.nrm is not None and np.abs(d.nrm).sum() > 0 and len(me.loops) == nt * 3:
        n = d.nrm.reshape(-1, 3)
        n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-8)
        me.normals_split_custom_set([tuple(v) for v in n])
    for k, v in (attrs or {}).items():
        a = me.attributes.new(k, "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", v.astype(np.float32).ravel())
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def islands(nv: int, tri: np.ndarray) -> np.ndarray:
    """Connected-component label per vertex (min-label propagation with pointer jumping)."""
    lab = np.arange(nv)
    a = np.concatenate([tri[:, 0], tri[:, 1], tri[:, 2]])
    b = np.concatenate([tri[:, 1], tri[:, 2], tri[:, 0]])
    while True:
        old = lab.copy()
        m = np.minimum(lab[a], lab[b])
        np.minimum.at(lab, a, m)
        np.minimum.at(lab, b, m)
        lab = lab[lab]
        if np.array_equal(lab, old):
            return lab


def island_stats(d: MeshData, tri_island: np.ndarray):
    """Per island: bbox diagonal (m) and centroid, indexed by compact island id."""
    uid, inv = np.unique(tri_island, return_inverse=True)
    p = d.co[d.tri]  # T,3,3
    lo = np.full((len(uid), 3), np.inf)
    hi = np.full((len(uid), 3), -np.inf)
    np.minimum.at(lo, inv, p.min(1))
    np.maximum.at(hi, inv, p.max(1))
    return inv, np.linalg.norm(hi - lo, axis=1), (lo + hi) / 2


def weld(o: bpy.types.Object, dist=1e-4):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bm.to_mesh(o.data)
    bm.free()


def build_kd(d: MeshData, max_edge=0.05):
    """KD-tree of points on the source surface: vertices plus samples on triangles larger than max_edge."""
    from mathutils.kdtree import KDTree
    p = d.co[d.tri]
    pts = [d.co, p.mean(1)]
    big = np.linalg.norm(p - np.roll(p, 1, 1), axis=2).max(1) > max_edge
    if big.any():
        b = p[big]
        pts += [(b[:, 0] + b[:, 1]) / 2, (b[:, 1] + b[:, 2]) / 2, (b[:, 2] + b[:, 0]) / 2]
    pts = np.concatenate(pts)
    kd = KDTree(len(pts))
    for i, v in enumerate(pts):
        kd.insert(v, i)
    kd.balance()
    return kd


def drop_shards(d: MeshData, kd, tol: float):
    """Remove decimation artefacts: triangles whose centroid or edge midpoints lie off the source surface
    (collapse decimation of thin, drooping branches can produce metre-long slivers spanning empty air)."""
    p = d.co[d.tri]
    samples = np.stack([p.mean(1), (p[:, 0] + p[:, 1]) / 2, (p[:, 1] + p[:, 2]) / 2, (p[:, 2] + p[:, 0]) / 2,
                        (2 * p[:, 0] + p[:, 1] + p[:, 2]) / 4, (p[:, 0] + 2 * p[:, 1] + p[:, 2]) / 4, (p[:, 0] + p[:, 1] + 2 * p[:, 2]) / 4], 1)
    dist = np.array([[kd.find(v)[2] for v in tri] for tri in samples]).max(1)
    L = np.linalg.norm(p - np.roll(p, 1, 1), axis=2).max(1)
    ok = dist <= np.maximum(tol, 0.2 * L)
    return (d.subset(ok) if not ok.all() else d), int((~ok).sum())


def decimated(d: MeshData, target: int, name: str) -> MeshData:
    o = build_object(name, d, custom_normals=False)
    weld(o)
    for _ in range(3):
        decimate(o, target)
    r = MeshData.from_object(o)
    bpy.data.meshes.remove(o.data)
    return r


def decimate(o: bpy.types.Object, target: int) -> None:
    o.data.calc_loop_triangles()
    n = len(o.data.loop_triangles)
    if n <= target:
        return
    m = o.modifiers.new("dec", "DECIMATE")
    m.decimate_type = "COLLAPSE"
    m.ratio = target / n
    m.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.ops.object.modifier_apply(modifier=m.name)


# --------------------------------------------------------------------------------------------- render materials


def unlit_variants(asset_id: str, mats: list[bpy.types.Material]):
    """For each source material: (albedo emission + alpha, object-space normal, camera-space normal) variants."""
    out = {}
    for m in mats:
        a_img = alpha_image(asset_id, m)
        vs = {}
        for kind in ("albedo", "nrm_obj", "nrm_cam"):
            v = m.copy()
            v.name = f"{m.name}__{kind}"
            nt = v.node_tree
            bsdf = bsdf_of(v)
            outn = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
            emit = nt.nodes.new("ShaderNodeEmission")
            if kind == "albedo":
                tex = base_color_image(v)
                if tex is not None:  # bypass the COLOR_0 multiply (white in these assets, absent on rebuilt meshes)
                    nt.links.new(tex.outputs["Color"], emit.inputs["Color"])
                elif bsdf.inputs["Base Color"].is_linked:
                    nt.links.new(bsdf.inputs["Base Color"].links[0].from_socket, emit.inputs["Color"])
                else:
                    emit.inputs["Color"].default_value = bsdf.inputs["Base Color"].default_value
            else:
                geo = nt.nodes.new("ShaderNodeNewGeometry")
                vt = nt.nodes.new("ShaderNodeVectorTransform")
                vt.vector_type = "NORMAL"
                vt.convert_from = "WORLD"
                vt.convert_to = "WORLD"
                nt.links.new(geo.outputs["Normal"], vt.inputs["Vector"])
                vec = vt.outputs["Vector"]
                if kind == "nrm_obj":  # Blender (x, y, z) -> three.js (x, z, -y)
                    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
                    comb = nt.nodes.new("ShaderNodeCombineXYZ")
                    neg = nt.nodes.new("ShaderNodeMath")
                    neg.operation = "MULTIPLY"
                    neg.inputs[1].default_value = -1
                    nt.links.new(vec, sep.inputs[0])
                    nt.links.new(sep.outputs["X"], comb.inputs["X"])
                    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
                    nt.links.new(sep.outputs["Y"], neg.inputs[0])
                    nt.links.new(neg.outputs[0], comb.inputs["Z"])
                    vec = comb.outputs[0]
                else:  # card tangent space = dot with the sprite camera's right / up / towards-camera axes (set per render)
                    comb = nt.nodes.new("ShaderNodeCombineXYZ")
                    for ax, slot in (("right", "X"), ("up", "Y"), ("back", "Z")):
                        dot = nt.nodes.new("ShaderNodeVectorMath")
                        dot.operation = "DOT_PRODUCT"
                        dot.name = f"VEG_ax_{ax}"
                        nt.links.new(vec, dot.inputs[0])
                        nt.links.new(dot.outputs["Value"], comb.inputs[slot])
                    vec = comb.outputs[0]
                ma = nt.nodes.new("ShaderNodeVectorMath")
                ma.operation = "MULTIPLY_ADD"
                ma.inputs[1].default_value = (0.5, 0.5, 0.5)
                ma.inputs[2].default_value = (0.5, 0.5, 0.5)
                nt.links.new(vec, ma.inputs[0])
                nt.links.new(ma.outputs[0], emit.inputs["Color"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            tr = nt.nodes.new("ShaderNodeBsdfTransparent")
            mix.inputs[0].default_value = 1.0
            if a_img is not None:
                src_tex = base_color_image(v)
                at = nt.nodes.new("ShaderNodeTexImage")
                at.image = a_img
                if src_tex and src_tex.inputs["Vector"].is_linked:
                    nt.links.new(src_tex.inputs["Vector"].links[0].from_socket, at.inputs["Vector"])
                nt.links.new(at.outputs["Color"], mix.inputs[0])
            nt.links.new(tr.outputs[0], mix.inputs[1])
            nt.links.new(emit.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], outn.inputs["Surface"])
            vs[kind] = v
        vs["has_alpha"] = a_img is not None
        out[m.name] = vs
    return out


def set_variant(objs, variants, kind):
    for o in objs:
        for s in o.material_slots:
            base = s.material.name.split("__")[0]
            if base in variants:
                s.material = variants[base][kind]


def render_setup(rx, ry, samples=16):
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    scn.cycles.device = "CPU"
    scn.cycles.samples = samples
    scn.cycles.use_adaptive_sampling = False
    scn.cycles.use_denoising = False
    scn.cycles.max_bounces = 0
    scn.cycles.transparent_max_bounces = 96
    scn.render.threads_mode = "FIXED"
    scn.render.threads = THREADS
    scn.render.use_persistent_data = True
    scn.render.film_transparent = True
    scn.render.resolution_x, scn.render.resolution_y = rx, ry
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    scn.render.image_settings.color_mode = "RGBA"
    scn.render.image_settings.color_depth = "8"
    scn.view_settings.look = "None"
    scn.view_settings.exposure = 0
    scn.view_settings.gamma = 1
    world = scn.world or bpy.data.worlds.new("World")
    scn.world = world
    world.use_nodes = True
    world.node_tree.nodes.clear()
    o = world.node_tree.nodes.new("ShaderNodeOutputWorld")
    bg = world.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0
    world.node_tree.links.new(bg.outputs[0], o.inputs[0])


def ortho_camera(name="VEG_cam"):
    cam = bpy.data.objects.get(name)
    if not cam:
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        bpy.context.scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.clip_start = 0.01
    cam.data.clip_end = 1000
    bpy.context.scene.camera = cam
    return cam


def aim(cam, eye: Vector, target: Vector, up=Vector((0, 0, 1))):
    fwd = (target - eye).normalized()
    right = fwd.cross(up)
    if right.length < 1e-6:
        right = fwd.cross(Vector((0, 1, 0)))
    right.normalize()
    upv = right.cross(fwd).normalized()
    m = Matrix((right, upv, -fwd)).transposed()
    cam.matrix_world = Matrix.Translation(eye) @ m.to_4x4()
    return right, upv, fwd


def render_to(path, view_transform):
    scn = bpy.context.scene
    scn.view_settings.view_transform = view_transform
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


# --------------------------------------------------------------------------------------------- image helpers (numpy)


def load_rgba(path) -> np.ndarray:
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return np.flipud(px.reshape(h, w, 4))  # top row first


def save_png(arr: np.ndarray, path: str, colorspace="sRGB"):
    h, w, _ = arr.shape
    img = bpy.data.images.new(os.path.basename(path), w, h, alpha=True)
    img.colorspace_settings.name = colorspace if colorspace != "sRGB" else "sRGB"
    img.alpha_mode = "STRAIGHT"
    img.pixels.foreach_set(np.flipud(arr).astype(np.float32).ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    return path


def bleed(arr: np.ndarray, levels=10) -> np.ndarray:
    """Push-pull fill of RGB under transparent pixels (prevents dark fringes when mip-mapping alpha cut-outs)."""
    rgb, a = arr[..., :3], arr[..., 3:4]
    w = (a > 0.02).astype(np.float32)
    pyr = [(rgb * w, w)]
    for _ in range(levels):
        c, ww = pyr[-1]
        h2, w2 = c.shape[0] // 2 * 2, c.shape[1] // 2 * 2
        if h2 < 2 or w2 < 2:
            break
        c = c[:h2, :w2].reshape(h2 // 2, 2, w2 // 2, 2, 3).sum((1, 3))
        ww = ww[:h2, :w2].reshape(h2 // 2, 2, w2 // 2, 2, 1).sum((1, 3))
        pyr.append((c, ww))
    fill = pyr[-1][0] / np.maximum(pyr[-1][1], 1e-6)
    for c, ww in reversed(pyr[:-1]):
        up = np.repeat(np.repeat(fill, 2, 0), 2, 1)
        up = np.pad(up, ((0, c.shape[0] - up.shape[0]), (0, c.shape[1] - up.shape[1]), (0, 0)), mode="edge")
        cur = c / np.maximum(ww, 1e-6)
        fill = np.where(ww > 0, cur, up)
    out = arr.copy()
    out[..., :3] = np.where(w > 0, rgb, fill)
    return out


# --------------------------------------------------------------------------------------------- trees


def tree_split(asset_id, d: MeshData, twig_max: float):
    """Boolean masks (wood, foliage) per triangle."""
    alpha_mats = np.array([alpha_image(asset_id, m) is not None for m in d.materials])
    lab = islands(len(d.co), d.tri)
    tri_isl = lab[d.tri[:, 0]]
    inv, diag, _ = island_stats(d, tri_isl)
    leafy = alpha_mats[d.mi]
    # only twig/branch materials may join the foliage (trunk stubs and roots would look like slabs on the cards)
    twiggy = np.array([("branch" in m.name or "bark" in m.name) and "trunk" not in m.name for m in d.materials])
    small = (diag[inv] < twig_max) & twiggy[d.mi]
    foliage = leafy | small
    return ~foliage, foliage, diag[inv]


def trunk_base(d: MeshData, wood):
    co = d.co[np.unique(d.tri[wood].ravel())]
    zmin = co[:, 2].min()
    low = co[co[:, 2] < zmin + 0.4]
    return Vector((float(np.median(low[:, 0])), float(np.median(low[:, 1])), 0.0))


def voxel_cards(cent, area, target, rng, min_fill=0.15):
    """Choose voxel size so ~target voxels hold foliage; returns (centres, weight, voxel size)."""
    lo = cent.min(0)
    ext = cent.max(0) - lo
    def occupied(s):
        off = rng.uniform(0, s, 3) * 0
        key = np.floor((cent - lo + off) / s).astype(np.int64)
        k = key[:, 0] * 1_000_003 + key[:, 1] * 1009 + key[:, 2]
        u, inv = np.unique(k, return_inverse=True)
        w = np.bincount(inv, weights=area)
        keep = w > min_fill * np.median(w)
        return u, inv, w, keep
    a, b = 0.02, float(ext.max())
    for _ in range(40):
        s = math.sqrt(a * b)
        u, inv, w, keep = occupied(s)
        if keep.sum() > target:
            a = s
        else:
            b = s
    s = b
    u, inv, w, keep = occupied(s)
    cx = np.stack([np.bincount(inv, weights=area * cent[:, i]) for i in range(3)], 1) / np.maximum(w, 1e-9)[:, None]
    return cx[keep], w[keep], s


def make_cards(centres, weight, size, axis_xy, crown_c, rng, tiles, ht, crown_r, tilt=0.8, density_scale=True, up_bias=0.0):
    """Quads (2 tris) per centre. Returns MeshData (single material placeholder) + wind attribute."""
    n = len(centres)
    radial = centres - crown_c
    radial[:, 2] *= 0.6
    radial /= np.maximum(np.linalg.norm(radial, axis=1, keepdims=True), 1e-6)
    rnd = rng.normal(size=(n, 3))
    rnd /= np.linalg.norm(rnd, axis=1, keepdims=True)
    nrm = radial + tilt * rnd
    nrm[:, 2] += up_bias  # conifers: cards lean towards horizontal branch sprays
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    flip = (nrm * radial).sum(1) < 0
    nrm[flip] *= -1
    ref = np.where(np.abs(nrm[:, 2:3]) < 0.95, np.array([[0, 0, 1.0]]), np.array([[1.0, 0, 0]]))
    u = np.cross(ref, nrm)
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    v = np.cross(nrm, u)
    ang = rng.uniform(-0.6, 0.6, n)  # roll, kept moderate so sprites stay roughly upright
    cu, su = np.cos(ang)[:, None], np.sin(ang)[:, None]
    u, v = cu * u + su * v, -su * u + cu * v
    if density_scale:
        rel = np.clip(weight / np.median(weight), 0.35, 1.6) ** 0.35
    else:
        rel = np.ones(n)
    h = (size / 2) * rel[:, None] * rng.uniform(0.85, 1.15, (n, 1))
    corners = np.stack([centres - h * u - h * v, centres + h * u - h * v, centres + h * u + h * v, centres - h * u + h * v], 1)
    co = corners.reshape(-1, 3)
    base = np.arange(n)[:, None] * 4
    tri = np.concatenate([base + np.array([[0, 1, 2]]), base + np.array([[0, 2, 3]])], 1).reshape(-1, 3)
    t = rng.integers(0, len(tiles), n)
    uvq = np.zeros((n, 4, 2), np.float32)
    for i, (u0, v0, u1, v1) in enumerate(tiles):
        sel = t == i
        uvq[sel] = np.array([[u0, v0], [u1, v0], [u1, v1], [u0, v1]], np.float32)
    uv = np.concatenate([uvq[:, [0, 1, 2]], uvq[:, [0, 2, 3]]], 1).reshape(-1, 3, 2)
    # bent normals: card normal blended with the crown radial direction
    vn = corners - crown_c
    vn[..., 2] *= 0.7
    vn /= np.maximum(np.linalg.norm(vn, axis=2, keepdims=True), 1e-6)
    vn = 0.35 * nrm[:, None, :] + 0.65 * vn
    vn /= np.linalg.norm(vn, axis=2, keepdims=True)
    vn = vn.reshape(-1, 3)
    nrm_t = vn[tri]
    d = MeshData(co.astype(np.float32), tri.astype(np.int32), uv, np.zeros(len(tri), np.int32), [], nrm_t.astype(np.float32))
    phase = np.repeat(rng.uniform(0, 1, n), 4)
    hr = np.clip(co[:, 2] / ht, 0, 1)
    rr = np.clip(np.linalg.norm(co[:, :2] - axis_xy, axis=1) / max(crown_r, 1e-3), 0, 1)
    wind = np.stack([hr, rr, phase, np.ones_like(hr)], 1)
    return d, wind


def render_sprites(asset_id, fol: MeshData, variants, centres, weight, radius, tile_px, crown_c, out_png, rng, n_tiles=4, depth=1.6,
                   min_cover=0.3, elev=0.35):
    """Render n_tiles cluster sprites (2x2 atlas): foliage in a square prism (2r x 2r, 2*depth*r deep) around dense
    voxel centres, seen from outside the crown. Candidates with too little alpha coverage are rejected."""
    cent = fol.centroids()
    dense = np.argsort(-weight)[: max(n_tiles * 6, len(weight) // 4)]
    dense = dense[rng.permutation(len(dense))]
    cam = ortho_camera()
    cam.data.ortho_scale = radius * 2
    render_setup(tile_px, tile_px, samples=24)
    bpy.context.scene.render.use_persistent_data = False
    g = 2
    atlas = {k: np.zeros((tile_px * g, tile_px * g, 4), np.float32) for k in ("albedo", "nrm_cam")}
    yy, xx = (np.mgrid[0:tile_px, 0:tile_px] + 0.5) / tile_px * 2 - 1
    edge_mask = np.clip((1.0 - np.hypot(xx, yy)) / 0.12, 0, 1).astype(np.float32)
    tile, tries = 0, 0
    best = None
    for ci in dense:
        if tile >= n_tiles:
            break
        c = centres[ci]
        out_dir = c - crown_c
        out_dir[2] = elev * np.linalg.norm(out_dir[:2]) + 0.1
        out_dir = Vector(out_dir).normalized()
        cv = Vector(c)
        right, upv, fwd = aim(cam, cv + out_dir * (radius * (depth + 2)), cv)
        rel = cent - c
        # a disc (not the square frame) so no leaf is cut by the tile border: straight edges would show on the cards
        sel = (np.hypot(rel @ np.array(right), rel @ np.array(upv)) < radius * 0.8) & (np.abs(rel @ np.array(fwd)) < radius * depth)
        if sel.sum() < 20:
            continue
        o = build_object(f"sprite_{tile}", fol.subset(sel), custom_normals=False)
        for vs in variants.values():
            nt = vs["nrm_cam"].node_tree
            for ax, vec in (("right", right), ("up", upv), ("back", -fwd)):
                nt.nodes[f"VEG_ax_{ax}"].inputs[1].default_value = vec
        imgs = {}
        for kind, vt in (("albedo", "Standard"), ("nrm_cam", "Raw")):
            set_variant([o], variants, kind)
            p = os.path.join(WORK, asset_id, f"sprite_{tile_px}_{tile}_{kind}.png")
            render_to(p, vt)
            imgs[kind] = load_rgba(p)
            imgs[kind][..., 3] *= edge_mask  # leaves poking out of the disc fade before the tile border
            if kind == "albedo":
                cover = float((imgs["albedo"][..., 3] > 0.5).mean())
                if cover < min_cover and tries < 6:
                    break
        bpy.data.meshes.remove(o.data)
        if len(imgs) < 2:
            tries += 1
            continue
        log(asset_id, f"sprite {tile_px}px #{tile}: coverage {cover:.2f}")
        tries = 0
        r, cc = divmod(tile, g)
        for kind, img in imgs.items():
            if kind == "nrm_cam":
                img[..., :3] = np.clip(img[..., :3], 0, 1)
            atlas[kind][r * tile_px:(r + 1) * tile_px, cc * tile_px:(cc + 1) * tile_px] = img
        tile += 1
    paths = {}
    for kind, arr in atlas.items():
        arr = bleed(arr)
        if kind == "nrm_cam":
            arr[..., 3] = atlas["albedo"][..., 3]
            # where coverage is partial the normal is still valid; flat default under fully transparent pixels
            m = atlas["albedo"][..., 3] < 0.02
            arr[m, :3] = (0.5, 0.5, 1.0)
        paths[kind] = save_png(arr, out_png.replace(".png", f"_{kind}.png"), "Non-Color" if kind != "albedo" else "sRGB")
    # Blender UV (origin bottom-left) for tile i at row r (from top), col c
    tiles = []
    inset = 0.5 / (tile_px * g)
    for i in range(n_tiles):
        r, cc = divmod(i, g)
        u0, u1 = cc / g + inset, (cc + 1) / g - inset
        v1, v0 = 1 - r / g - inset, 1 - (r + 1) / g + inset
        tiles.append((u0, v0, u1, v1))
    return paths, tiles


def render_impostor(asset_id, objs, variants, d: MeshData, out_color, out_normal):
    co = d.co
    elev = math.radians(8)
    ws, hs = [], []
    los = []
    for k in range(8):
        th = math.radians(45 * k)
        view = np.array([math.sin(th), -math.cos(th), 0.0])  # camera position direction (Blender), frame 0 = -Y
        right = np.array([math.cos(th), math.sin(th), 0.0])
        up = np.array([-math.sin(elev) * view[0], -math.sin(elev) * view[1], math.cos(elev)])
        x = co @ right
        y = co @ up
        # robust extents: a handful of stray leaf vertices should not shrink the whole impostor
        ws.append(np.percentile(np.abs(x), 99.95) * 2)
        hs.append(np.percentile(y, 99.98))
        los.append(y.min())
    W = max(ws) * 1.03
    top, bot = max(hs), min(los)
    Hn = (top - bot) * 1.03
    aspect = 0.5 if W / Hn < 0.75 else 1.0
    fw = max(W, Hn * aspect)
    fh = fw / aspect
    bottom = bot - (fh - (top - bot)) / 2 if aspect == 1.0 else bot - 0.015 * (top - bot)
    pivot_y = (0 - bottom) / fh
    px_w, px_h = (256, 512) if aspect == 0.5 else (384, 384)
    cam = ortho_camera()
    cam.data.ortho_scale = max(fw, fh)
    render_setup(px_w, px_h, samples=32)
    frames = {"albedo": [], "nrm_obj": []}
    for k in range(8):
        th = math.radians(45 * k)
        view = Vector((math.sin(th) * math.cos(elev), -math.cos(th) * math.cos(elev), math.sin(elev)))
        # centre of frame in world: on the trunk axis, vertically at bottom + fh/2 along camera-up
        cam_up = Vector((-math.sin(elev) * math.sin(th), math.sin(elev) * math.cos(th), math.cos(elev)))
        centre = cam_up * (bottom + fh / 2)
        eye = centre + view * 200
        aim(cam, eye, centre, up=Vector((0, 0, 1)))
        for kind, vt in (("albedo", "Standard"), ("nrm_obj", "Raw")):
            set_variant(objs, variants, kind)
            p = os.path.join(WORK, asset_id, f"imp_{k}_{kind}.png")
            render_to(p, vt)
            frames[kind].append(load_rgba(p))
    col = np.concatenate(frames["albedo"], 1)
    nrm = np.concatenate(frames["nrm_obj"], 1)
    nrm[..., 3] = col[..., 3]
    col = bleed(col)
    nrm = bleed(nrm)
    tmpc = save_png(col, os.path.join(WORK, asset_id, "imp_color.png"))
    tmpn = save_png(nrm, os.path.join(WORK, asset_id, "imp_normal.png"), "Non-Color")
    to_webp(tmpc, out_color, 90)
    to_webp(tmpn, out_normal, 92)
    return dict(frames=8, frameAspect=aspect, frameWidthPx=px_w, frameHeightPx=px_h, worldWidth=round(fw, 3), worldHeight=round(fh, 3),
                pivotY=round(pivot_y, 4), elevationDeg=8)


def to_webp(src, dst, q=90):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    code = (
        "import sys;from PIL import Image;im=Image.open(sys.argv[1]);"
        "im.save(sys.argv[2],'WEBP',quality=int(sys.argv[3]),method=6,exact=True)"
    )
    subprocess.run(["python3", "-c", code, src, dst, str(q)], check=True)


def card_material(name, color_png, normal_png):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = bsdf_of(m)
    tc = nt.nodes.new("ShaderNodeTexImage")
    tc.image = bpy.data.images.load(color_png, check_existing=False)
    tc.image.alpha_mode = "STRAIGHT"
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = bpy.data.images.load(normal_png, check_existing=False)
    tn.image.colorspace_settings.name = "Non-Color"
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tc.outputs["Alpha"], bsdf.inputs["Alpha"])
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.75
    m.surface_render_method = "DITHERED"
    return m


def set_texture_size(mats, size):
    """Point every image of `mats` at a copy resized to <= size (cached in WORK); originals are remembered."""
    for m in mats:
        for n in m.node_tree.nodes:
            if n.type != "TEX_IMAGE" or not n.image:
                continue
            src = n.get("veg_src") or bpy.path.abspath(n.image.filepath)
            n["veg_src"] = src
            stem, ext = os.path.splitext(os.path.basename(src))
            dst = os.path.join(WORK, "tex", f"{stem}_{size}{ext}")
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                code = ("import sys;from PIL import Image;im=Image.open(sys.argv[1]);s=int(sys.argv[3]);"
                        "im=im.resize((min(s,im.width),min(s,im.height)),Image.LANCZOS) if im.width>s else im;"
                        "im.save(sys.argv[2],quality=95) if sys.argv[2].lower().endswith(('.jpg','.jpeg')) else im.save(sys.argv[2])")
                subprocess.run(["python3", "-c", code, src, dst, str(size)], check=True)
            cs = n.image.colorspace_settings.name
            img = bpy.data.images.load(dst, check_existing=True)
            img.colorspace_settings.name = cs
            n.image = img


def clean_wood_material(m):
    """Keep base colour (+ its texture transform) and normal map; constant roughness; no specular/IOR extensions."""
    nt = m.node_tree
    bsdf = bsdf_of(m)
    for sock in ("Roughness", "Metallic"):
        for l in list(bsdf.inputs[sock].links):
            nt.links.remove(l)
    bsdf.inputs["Roughness"].default_value = 0.85
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["IOR"].default_value = 1.5
    bsdf.inputs["Specular IOR Level"].default_value = 0.5
    for n in list(nt.nodes):
        if n.type == "TEX_IMAGE" and n.image and ("_rough" in n.image.name or "_arm" in n.image.name):
            nt.nodes.remove(n)
    # drop the COLOR_0 multiply (all white in these assets) so the exporter does not require vertex colours
    for n in list(nt.nodes):
        if n.type == "MIX" and n.blend_type == "MULTIPLY":
            a = n.inputs[6] if len(n.inputs) > 7 else n.inputs[1]
            src = next((l.from_socket for l in a.links), None)
            if src is not None:
                for l in list(n.outputs[2 if len(n.outputs) > 2 else 0].links) + list(n.outputs[0].links):
                    nt.links.new(src, l.to_socket)
            nt.nodes.remove(n)
    return m


def process_tree(asset_id: str, cfg: dict, skip_impostor=False):
    t0 = time.time()
    pxkit.reset()
    rng = np.random.default_rng(zlib.crc32(asset_id.encode()))
    os.makedirs(os.path.join(WORK, asset_id), exist_ok=True)
    objs = import_source(asset_id, cfg["node"])
    src = objs[0] if len(objs) == 1 else pxkit.join(objs, asset_id)
    d = MeshData.from_object(src)
    wood, fol_mask, tri_diag = tree_split(asset_id, d, cfg["twig_max"])
    if fol_mask.mean() < 0.1:
        raise RuntimeError(f"{asset_id}: almost no foliage found - are the *_alpha maps fetched?")
    base = trunk_base(d, wood)
    src.data.transform(Matrix.Translation(-base))
    d.co -= np.array(base, np.float32)
    H = float(d.co[:, 2].max())
    fol = d.subset(fol_mask)
    fc = fol.centroids()
    crown_r = float(np.percentile(np.linalg.norm(fc[:, :2], axis=1), 98))
    crown_c = np.array([0, 0, float(np.average(fc[:, 2], weights=fol.areas()))], np.float32)
    wv = d.co[np.unique(d.tri[wood].ravel())]
    wv = wv[wv[:, 2] < 1.0]
    foot_r = float(np.percentile(np.linalg.norm(wv[:, :2], axis=1), 99)) if len(wv) else 0.3
    log(asset_id, f"tris {d.ntri} wood {wood.sum()} foliage {fol_mask.sum()} H {H:.2f} crown_r {crown_r:.2f} base {tuple(round(x, 3) for x in base)}")
    variants = unlit_variants(asset_id, d.materials)
    info = dict(height_m=round(H, 2), crown_radius_m=round(crown_r, 2), footprint_radius_m=round(max(foot_r, 0.05), 2))

    # ---- impostor from the full-resolution tree
    if not skip_impostor:
        info["impostor"] = render_impostor(asset_id, [src], variants, d, os.path.join(IMP, f"{asset_id}_color.webp"),
                                           os.path.join(IMP, f"{asset_id}_normal.webp"))
        log(asset_id, "impostor", info["impostor"], f"{time.time() - t0:.0f}s")
    src.hide_render = True

    # ---- wood LODs
    wood_d = d.subset(wood)
    wmats = [m for m in wood_d.materials]
    counts = np.bincount(wood_d.mi, minlength=len(wmats))
    dominant = int(counts.argmax())
    small_mat = counts < 0.04 * counts.sum()
    wood_d.mi = np.where(small_mat[wood_d.mi], dominant, wood_d.mi)
    _, wmid = np.unique(np.round(wood_d.co / 1e-4).astype(np.int64), axis=0, return_inverse=True)  # weld UV seams
    wmid = wmid.ravel()
    w_lab = islands(int(wmid.max()) + 1, wmid[wood_d.tri])[wmid]
    w_inv, w_diag, _ = island_stats(wood_d, w_lab[wood_d.tri[:, 0]])
    w_rank = np.argsort(-w_diag)
    wood_kd = build_kd(wood_d)
    w_tdiag = tri_diag[wood].copy()
    trunkish = np.array([not (("branch" in m.name or "bark" in m.name) and "trunk" not in m.name) for m in wood_d.materials])
    w_tdiag[trunkish[wood_d.mi]] = np.inf  # trunk pieces (possibly split at UV seams) are never dropped
    lods = {}
    fc_all, fa_all = fol.centroids(), fol.areas()
    for lod, (wt, ct, tile_px) in enumerate([(cfg["wood0"], cfg["cards0"], 512), (cfg["wood1"], cfg["cards1"], 256)]):
        # decimation cannot remove islands: keep only the largest wood islands the budget can afford
        # and collapse stalls at a few triangles per branch tip: drop ever larger (unwelded) branch pieces until it fits
        big = np.isin(w_inv, w_rank[: max(8, int(0.05 * wt))])
        # trunk and branches are decimated separately: a joint collapse spends the budget on the many thin branches and
        # can reduce a smooth 230k-triangle trunk to a dozen metre-long shards (seen on the jacaranda)
        is_trunk = trunkish[wood_d.mi]
        n_trunk, n_branch = int((big & is_trunk).sum()), int((big & ~is_trunk).sum())
        share = 1.0 if n_branch == 0 else (0.45 if lod == 0 else 0.55)
        parts = []
        if n_trunk:
            parts.append(decimated(wood_d.subset(big & is_trunk), int(wt * share), f"{asset_id}_trunk{lod}"))
        thr = cfg["twig_max"]
        if n_branch:
            b_budget = max(wt - (parts[0].ntri if parts else 0), 50)
            # collapse stalls at a few triangles per branch tip, and a branch squeezed below ~16 triangles turns into a
            # flat shard: keep only the largest pieces (unwelded island diagonal >= thr) the budget can afford
            while np.unique(w_tdiag[big & ~is_trunk & (w_tdiag >= thr)]).size * 16 > b_budget and thr < 1e3:
                thr *= 1.25
            for attempt in range(8):
                bd = decimated(wood_d.subset(big & ~is_trunk & (w_tdiag >= thr)), b_budget, f"{asset_id}_branch{lod}")
                if bd.ntri <= b_budget * 1.08 or attempt == 7:
                    break
                thr *= 1.5
            parts.append(bd)
        wd = concat(parts) if len(parts) > 1 else parts[0]
        wd, dropped = drop_shards(wd, wood_kd, tol=0.12 if lod == 0 else 0.25)
        log(asset_id, f"lod{lod} wood: trunk {parts[0].ntri if n_trunk else 0} + branches (pieces >= {thr:.2f} m) "
                      f"{parts[-1].ntri if n_branch else 0}, {dropped} off-surface shards removed -> {wd.ntri}")
        # foliage cards
        centres, weight, s = voxel_cards(fc_all, fa_all, ct // 2, rng)
        size = s * cfg.get("card_scale", 1.8)
        paths, tiles = render_sprites(asset_id, fol, variants, centres, weight, size / 2, tile_px, crown_c,
                                      os.path.join(WORK, asset_id, f"atlas_lod{lod}.png"), rng,
                                      depth=cfg.get("sprite_depth", 1.6), elev=cfg.get("sprite_elev", 0.35))
        cards, wind_c = make_cards(centres, weight, size, np.zeros(2), crown_c, rng, tiles, H, crown_r, up_bias=cfg.get("up_bias", 0.0))
        cm = card_material(f"{asset_id}_leaves_lod{lod}", paths["albedo"], paths["nrm_cam"])
        cards.materials = [cm]
        hr = np.clip(wd.co[:, 2] / H, 0, 1)
        rr = np.clip(np.linalg.norm(wd.co[:, :2], axis=1) / crown_r, 0, 1)
        wind_w = np.stack([hr, rr, np.zeros_like(hr), np.zeros_like(hr)], 1)
        allm = concat([wd, cards])
        wind = np.concatenate([wind_w, wind_c])
        o = build_object(f"{asset_id}_lod{lod}", allm, {"_wind": wind})
        o.hide_render = True
        lods[lod] = o
        log(asset_id, f"lod{lod}: wood {wd.ntri} cards {cards.ntri} voxel {s:.2f} m -> {allm.ntri} tris")
    for m in set(wmats):
        clean_wood_material(m)
    # ---- preview LOD0 | LOD1
    w = crown_r * 2.3
    lods[1].location.x = w
    pv = os.path.join(WORK, "previews", f"{asset_id}.png")
    os.makedirs(os.path.dirname(pv), exist_ok=True)
    preview_pair(pv, [lods[0], lods[1]], w, H)
    lods[1].location.x = 0
    # ---- export
    tris = {}
    for lod, o in lods.items():
        p = os.path.join(OUT, f"{asset_id}_lod{lod}.glb")
        set_texture_size(set(wmats), cfg.get("wood_tex", 512) if lod == 0 else 256)
        export_glb(p, [o])
        patch_materials(p, alpha_names=[f"{asset_id}_leaves_lod{lod}"])
        compress(p, 1024 if lod == 0 else 512)
        tris[f"lod{lod}"] = count_tris(p)
    info["tris"] = tris
    info["files"] = {"lod0": f"{asset_id}_lod0.glb", "lod1": f"{asset_id}_lod1.glb",
                     "impostor_color": f"impostors/{asset_id}_color.webp", "impostor_normal": f"impostors/{asset_id}_normal.webp"}
    info["kind"] = "tree"
    log(asset_id, "done", tris, f"{time.time() - t0:.0f}s")
    return info


# --------------------------------------------------------------------------------------------- preview / export


def preview_pair(path, objs, spacing, height, samples=32):
    scn = bpy.context.scene
    scn.cycles.max_bounces = 6
    scn.cycles.transparent_max_bounces = 32
    scn.render.use_persistent_data = False
    scn.view_settings.view_transform = "AgX"
    scn.render.film_transparent = False
    scn.render.image_settings.color_mode = "RGB"
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = o not in objs
    ground = bpy.data.objects.get("VEG_ground")
    if not ground:
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=400)
        ground = pxkit.mesh_object("VEG_ground", bm, "lawn")
    ground.hide_render = False
    span = spacing + max(spacing, height * 0.8)
    cx = spacing / 2
    dist = max(span / (2 * math.tan(math.radians(20))) * 1.05, height * 1.2 / (2 * 0.2025))
    cam_loc = (cx, -dist, height * 0.45 + dist * 0.06)
    pxkit.preview(path, cam_loc, (cx, 0, height * 0.45), hdri=HDRI, lens=50, res=(640, 360), samples=samples)
    scn.camera = bpy.data.objects.get("PX_preview_cam")
    ground.hide_render = True


def export_glb(path, objs):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.hide_render = False
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
                              export_materials="EXPORT", export_image_format="AUTO", export_normals=True, export_texcoords=True,
                              export_vertex_color="NONE", export_attributes=True, export_extras=False, export_tangents=False)
    return path


def read_glb(path):
    with open(path, "rb") as f:
        data = f.read()
    jl = struct.unpack_from("<I", data, 12)[0]
    js = json.loads(data[20:20 + jl])
    rest = data[20 + jl:]
    return js, rest


def write_glb(path, js, rest):
    j = json.dumps(js, separators=(",", ":")).encode()
    j += b" " * ((4 - len(j) % 4) % 4)
    total = 12 + 8 + len(j) + len(rest)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(j), 0x4E4F534A))
        f.write(j)
        f.write(rest)


def patch_materials(path, alpha_names=(), cutoff=0.5, double_sided=True):
    js, rest = read_glb(path)
    for m in js.get("materials", []):
        m.pop("extensions", None)
        m.pop("extras", None)
        if m.get("name") in alpha_names:
            m["alphaMode"] = "MASK"
            m["alphaCutoff"] = cutoff
            m["doubleSided"] = True
        else:
            m.pop("alphaMode", None)
            m.pop("alphaCutoff", None)
            m["doubleSided"] = double_sided
    if "extensionsUsed" in js:
        js["extensionsUsed"] = [e for e in js["extensionsUsed"] if e not in ("KHR_materials_specular", "KHR_materials_ior")]
        if not js["extensionsUsed"]:
            js.pop("extensionsUsed")
    write_glb(path, js, rest)


def compress(path, tex_size):
    tmp1 = path + ".1.glb"
    tmp2 = path + ".2.glb"
    sh(f"{GT} resize {path} {tmp1} --width {tex_size} --height {tex_size}")
    sh(f"{GT} webp {tmp1} {tmp2} --quality 82")
    sh(f"{GT} meshopt {tmp2} {path} --level medium")
    for t in (tmp1, tmp2):
        os.remove(t)


def count_tris(path):
    js, _ = read_glb(path)
    n = 0
    for m in js["meshes"]:
        for p in m["primitives"]:
            n += js["accessors"][p["indices"]]["count"] // 3
    return n


# --------------------------------------------------------------------------------------------- manifest


def update_manifest(entries: dict):
    path = os.path.join(OUT, "manifest.json")
    man = {"version": 1, "assets": []}
    if os.path.exists(path):
        man = json.load(open(path))
    by = {a["id"]: a for a in man["assets"]}
    for k, v in entries.items():
        info = source_info(k)
        e = {"id": k}
        e.update(v)
        e["source_url"] = f"https://polyhaven.com/a/{k}"
        e["authors"] = sorted(info.get("authors", {}).keys())
        e["license"] = "CC0-1.0"
        keys = ["id", "kind", "files", "height_m", "crown_radius_m", "footprint_radius_m", "tris", "impostor", "nodes",
                "source_url", "authors", "license"]
        by[k] = {kk: e[kk] for kk in keys if kk in e}
    order = list(TREES) + list(SHRUBS) + list(ROCKS)
    man["assets"] = [by[k] for k in order if k in by]
    man["conventions"] = CONVENTIONS
    with open(path, "w") as f:
        json.dump(man, f, indent=1)


CONVENTIONS = {
    "units": "metres; glTF +Y up; origin at trunk base / footprint centre at ground level",
    "leaves": "alphaMode MASK (cutoff 0.5), doubleSided; render with alphaToCoverage if MSAA is on",
    "wind_attribute": "_wind (vec4 per vertex; three.js geometry attribute '_wind'): x=height/treeHeight, y=horizontal distance from trunk axis/crown radius, z=per-card random phase (0 on wood), w=1 leaf card / 0 wood",
    "card_normals": "leaf-card vertex normals are bent towards the crown-centre radial direction; the card normal map is tangent-space (OpenGL/glTF convention)",
    "impostor": "8 frames left to right in one horizontal atlas; frame k looks at the tree from azimuth 45*k degrees: camera direction (sin a, 0, cos a) in three.js object space, i.e. frame 0 from +Z, frame 2 from +X; orthographic, 8 deg above the horizon; frame covers worldWidth x worldHeight metres (view-plane units), trunk axis at the horizontal centre, the origin (trunk base) projects pivotY*frameHeight above the frame bottom",
    "impostor_color": "unlit albedo (sRGB), straight (unpremultiplied) alpha; RGB bled into transparent texels",
    "impostor_normal": "object-space normals in three.js axes (+X right of frame 0, +Y up, +Z toward the frame-0 camera), encoded n*0.5+0.5; alpha = coverage. Rotate by the instance yaw before lighting",
}


# --------------------------------------------------------------------------------------------- main


CONTACT = r"""
import sys, os, json
from PIL import Image, ImageDraw
work, out, ids = sys.argv[1], sys.argv[2], sys.argv[3:]
man = {a["id"]: a for a in json.load(open(os.path.join(out, "manifest.json")))["assets"]}
cols, tw, th = 3, 640, 360
rows = (len(ids) + cols - 1) // cols
sheet = Image.new("RGB", (cols * tw, rows * th), (20, 20, 20))
d = ImageDraw.Draw(sheet)
for i, k in enumerate(ids):
    p = os.path.join(work, "previews", k + ".png")
    if not os.path.exists(p):
        continue
    x, y = (i % cols) * tw, (i // cols) * th
    sheet.paste(Image.open(p).convert("RGB").resize((tw, th)), (x, y))
    e = man.get(k, {})
    t = e.get("tris", {})
    label = f"{k}  {e.get('kind', '')}  h={e.get('height_m')}m  tris={t.get('lod0')}" + (f" / {t.get('lod1')}" if t.get("lod1") else "")
    d.rectangle((x, y, x + tw, y + 18), fill=(0, 0, 0))
    d.text((x + 6, y + 3), label, fill=(255, 255, 255))
sheet.save(os.path.join(work, "contact.jpg"), quality=88)
"""


def contact_sheet(ids):
    subprocess.run(["python3", "-c", CONTACT, WORK, OUT, *ids], check=True)
    log("contact sheet", os.path.join(WORK, "contact.jpg"))


def main(argv):
    ids = [a for a in argv if not a.startswith("--")]
    if "--contact" in argv:
        return contact_sheet(ids or list(TREES) + list(SHRUBS) + list(ROCKS))
    skip_imp = "--skip-impostor" in argv
    os.makedirs(WORK, exist_ok=True)
    entries = {}
    for i in ids or list(TREES) + list(SHRUBS) + list(ROCKS):
        if i in TREES:
            entries[i] = process_tree(i, TREES[i], skip_impostor=skip_imp)
        elif i in SHRUBS:
            entries[i] = process_shrub(i, SHRUBS[i])
        elif i in ROCKS:
            entries[i] = process_rock(i, ROCKS[i])
        else:
            raise KeyError(i)
        if "--no-manifest" not in argv:
            if skip_imp and i in TREES:
                old = os.path.join(OUT, "manifest.json")
                if os.path.exists(old):
                    prev = {a["id"]: a for a in json.load(open(old))["assets"]}
                    if i in prev and "impostor" in prev[i]:
                        entries[i]["impostor"] = prev[i]["impostor"]
            update_manifest({i: entries[i]})


# --------------------------------------------------------------------------------------------- shrubs / grass


def rgba_texture(asset_id, m, size=1024) -> str | None:
    """Merge the JPEG colour map and the separate alpha PNG into one RGBA PNG (colour bled under the cut-out)."""
    a_img = alpha_image(asset_id, m)
    tex = base_color_image(m)
    if a_img is None or tex is None:
        return None
    dst = os.path.join(WORK, asset_id, os.path.basename(tex.image.filepath).split(".")[0] + "_rgba.png")
    code = (
        "import sys;from PIL import Image;c=Image.open(sys.argv[1]).convert('RGB');a=Image.open(sys.argv[2]).convert('L');"
        "s=int(sys.argv[4]);c=c.resize((s,s),Image.LANCZOS);a=a.resize((s,s),Image.LANCZOS);c.putalpha(a);c.save(sys.argv[3])"
    )
    subprocess.run(["python3", "-c", code, bpy.path.abspath(tex.image.filepath), bpy.path.abspath(a_img.filepath), dst, str(size)], check=True)
    arr = load_rgba(dst)
    save_png(bleed(arr), dst)
    return dst


def export_material(asset_id, m, roughness=0.8):
    """Clean a Poly Haven material for export: base colour (+alpha) and normal map, constant roughness."""
    rgba = rgba_texture(asset_id, m)
    clean_wood_material(m)
    bsdf = bsdf_of(m)
    bsdf.inputs["Roughness"].default_value = roughness
    if rgba:
        tex = base_color_image(m)
        tex.image = bpy.data.images.load(rgba, check_existing=True)
        tex.image.alpha_mode = "STRAIGHT"
        m.node_tree.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        m.surface_render_method = "DITHERED"
    return rgba is not None


def fit_quads(d: MeshData, tri_mask, tri_isl):
    """Replace each selected island by one flat quad: affine UV->3D fit evaluated at the island's UV bounding box."""
    sel_isl = np.unique(tri_isl[tri_mask])
    order = np.argsort(tri_isl, kind="stable")
    starts = np.searchsorted(tri_isl[order], sel_isl)
    ends = np.searchsorted(tri_isl[order], sel_isl, side="right")
    co, uv, nrm, mi = [], [], [], []
    for s0, e0 in zip(starts, ends):
        ids = order[s0:e0]
        P = d.co[d.tri[ids]].reshape(-1, 3)
        U = d.uv[ids].reshape(-1, 2)
        A = np.c_[U, np.ones(len(U))]
        X, *_ = np.linalg.lstsq(A, P, rcond=None)
        lo, hi = U.min(0), U.max(0)
        q = np.array([[lo[0], lo[1]], [hi[0], lo[1]], [hi[0], hi[1]], [lo[0], hi[1]]])
        Q = np.c_[q, np.ones(4)] @ X
        n = np.cross(Q[1] - Q[0], Q[3] - Q[0])
        n /= max(np.linalg.norm(n), 1e-9)
        if d.nrm is not None and (d.nrm[ids].reshape(-1, 3).mean(0) @ n) < 0:
            n = -n
        co.append(Q)
        uv.append(q)
        nrm.append(np.repeat(n[None], 4, 0))
        mi.append(d.mi[ids[0]])
    k = len(co)
    co = np.array(co, np.float32).reshape(-1, 3)
    base = np.arange(k)[:, None] * 4
    tri = np.concatenate([base + np.array([[0, 1, 2]]), base + np.array([[0, 2, 3]])], 1).reshape(-1, 3)
    uvq = np.array(uv, np.float32)
    uvt = np.concatenate([uvq[:, [0, 1, 2]], uvq[:, [0, 2, 3]]], 1).reshape(-1, 3, 2)
    nq = np.array(nrm, np.float32)
    nt = np.concatenate([nq[:, [0, 1, 2]], nq[:, [0, 2, 3]]], 1).reshape(-1, 3, 3)
    return MeshData(co, tri.astype(np.int32), uvt, np.repeat(np.array(mi, np.int32), 2), d.materials, nt)


def simplify_glb(path, target):
    """meshoptimizer simplification (border-aware, keeps card outlines) until the triangle count fits."""
    n = count_tris(path)
    if n <= target:
        return n
    tmp = path + ".w.glb"
    sh(f"{GT} weld {path} {tmp}")
    for err in (0.005, 0.01, 0.02, 0.04, 0.08, 0.15):
        sh(f"{GT} simplify {tmp} {path} --ratio {target / n * 0.98:.4f} --error {err}")
        m = count_tris(path)
        if m <= target:
            break
    os.remove(tmp)
    return m


def process_shrub(asset_id, cfg):
    t0 = time.time()
    pxkit.reset()
    rng = np.random.default_rng(zlib.crc32(asset_id.encode()))
    os.makedirs(os.path.join(WORK, asset_id), exist_ok=True)
    objs = import_source(asset_id, cfg["node"])
    if cfg.get("patch"):  # several clumps -> one natural patch
        offs = [(0, 0), (0.07, 0.045), (-0.065, -0.04), (0.05, -0.08), (-0.04, 0.08)]
        for o, (ox, oy) in zip(objs, offs):
            co = np.array([v.co for v in o.data.vertices])
            c = (co.min(0) + co.max(0)) / 2
            o.data.transform(Matrix.Translation((ox - c[0], oy - c[1], 0)))
    src = objs[0] if len(objs) == 1 else pxkit.join(objs, asset_id)
    d = MeshData.from_object(src)
    lab = islands(len(d.co), d.tri)
    tri_isl = lab[d.tri[:, 0]]
    inv, diag, cen = island_stats(d, tri_isl)
    if cfg.get("regroup"):  # the source is a row of N small plants: split at the widest x gaps, gather into a tuft
        k = cfg["regroup"]
        xs = np.sort(cen[:, 0])
        cuts = np.sort(xs[np.argsort(-np.diff(xs))[: k - 1]])
        grp = np.searchsorted(cuts, cen[:, 0], side="right")
        offs = [(0.0, 0.0), (0.09, 0.05), (-0.08, 0.06), (0.01, -0.09), (-0.1, -0.05)]
        v_isl = np.zeros(len(d.co), np.int64)
        v_isl[d.tri.ravel()] = np.repeat(inv, 3)
        for gi in range(k):
            vs = np.where(grp[v_isl] == gi)[0]
            if not len(vs):
                continue
            gc = d.co[vs].mean(0)
            d.co[vs] += np.array([offs[gi][0] - gc[0], offs[gi][1] - gc[1], 0], np.float32)
        cen = np.array([d.co[d.tri[inv == i]].reshape(-1, 3).mean(0) for i in range(len(diag))]) if len(diag) < 3000 else cen
    alpha_mats = np.array([alpha_image(asset_id, m) is not None for m in d.materials])
    if any("leaves" in m.name for m in d.materials):  # several materials share one cut-out atlas: thin leaves only
        alpha_mats &= np.array(["leaves" in m.name for m in d.materials])
    keep_tri = np.ones(d.ntri, bool)
    if cfg.get("min_island"):
        keep_tri &= diag[inv] >= cfg["min_island"]
    ntris_isl = np.bincount(inv)
    leafy_isl = np.zeros(len(diag), bool)
    leafy_isl[inv[alpha_mats[d.mi]]] = True
    structural = ntris_isl > np.percentile(ntris_isl, 95)  # stems / big fronds always survive
    keep = cfg.get("keep", 1.0)
    grow = 1.0
    if keep < 1.0:
        survive = (rng.uniform(size=len(diag)) < keep) | structural | ~leafy_isl
        keep_tri &= survive[inv]
        grow = keep ** -0.4
        # scale surviving leaf islands about their centre to keep the crown density
        vi = np.unique(d.tri[keep_tri & leafy_isl[inv]].ravel())
        v_isl = np.zeros(len(d.co), np.int64)
        v_isl[d.tri.ravel()] = np.repeat(inv, 3)
        sc = np.where(structural[v_isl[vi]], 1.0, grow)[:, None]
        d.co[vi] = cen[v_isl[vi]] + (d.co[vi] - cen[v_isl[vi]]) * sc
    parts = []
    if cfg.get("quads"):
        small_leaf = alpha_mats[d.mi] & (ntris_isl[inv] <= 8) & keep_tri
        leaf_names = [m.name for m in d.materials]
        leafmat = np.array(["leaves" in n for n in leaf_names])
        small_leaf &= leafmat[d.mi]
        parts.append(fit_quads(d, small_leaf, inv))
        keep_tri &= ~small_leaf
    if cfg.get("wood_target"):  # non-leaf materials: weld + collapse-decimate in Blender (closed tubes survive it)
        leafmat = np.array(["leaves" in m.name for m in d.materials])
        wood_t = keep_tri & ~leafmat[d.mi]
        keep_tri &= ~wood_t
        wo = build_object(f"{asset_id}_wood", d.subset(wood_t), custom_normals=False)
        weld(wo)
        decimate(wo, cfg["wood_target"])
        parts.append(MeshData.from_object(wo))
        bpy.data.objects.remove(wo)
    parts.insert(0, d.subset(keep_tri))
    dd = concat(parts) if len(parts) > 1 else parts[0]
    co = dd.co
    low = co[co[:, 2] < co[:, 2].min() + 0.15 * (co[:, 2].max() - co[:, 2].min())]
    c = np.array([np.median(low[:, 0]), np.median(low[:, 1]), 0], np.float32)
    dd.co = co - c
    H = float(dd.co[:, 2].max())
    rr = np.linalg.norm(dd.co[:, :2], axis=1)
    crown_r = float(np.percentile(rr, 99))
    lowv = dd.co[:, 2] < 0.15 * H
    foot_r = float(np.percentile(rr[lowv], 90)) if lowv.any() else crown_r * 0.5
    # wind: height, radial, per-island phase, leaf flag
    lab2 = islands(len(dd.co), dd.tri)
    ph = (lab2 * 0.6180339887) % 1.0
    vleaf = np.zeros(len(dd.co))
    am = np.array([alpha_image(asset_id, m) is not None for m in dd.materials])
    vleaf[dd.tri[am[dd.mi]].ravel()] = 1
    wind = np.stack([np.clip(dd.co[:, 2] / H, 0, 1), np.clip(rr / max(crown_r, 1e-3), 0, 1), ph, vleaf], 1)
    src.hide_render = True
    o = build_object(asset_id, dd, {"_wind": wind})
    alpha_names = [m.name for m in dd.materials if export_material(asset_id, m)]
    p = os.path.join(OUT, f"{asset_id}.glb")
    export_glb(p, [o])
    patch_materials(p, alpha_names=alpha_names)
    n = simplify_glb(p, cfg["target"])
    # preview the simplified (still uncompressed) result
    o.hide_render = True
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=p)
    simp = [ob for ob in bpy.data.objects if ob not in before and ob.type == "MESH"][0]
    preview_single(os.path.join(WORK, "previews", f"{asset_id}.png"), simp, H, crown_r)
    compress(p, 512)
    n = count_tris(p)
    log(asset_id, f"src {d.ntri} -> {dd.ntri} -> {n} tris, H {H:.2f}", f"{time.time() - t0:.0f}s")
    return dict(kind=cfg["kind"], files={"lod0": f"{asset_id}.glb", "lod1": None, "impostor_color": None, "impostor_normal": None},
                height_m=round(H, 2), crown_radius_m=round(crown_r, 2), footprint_radius_m=round(max(foot_r, 0.05), 2),
                tris={"lod0": n, "lod1": None}, impostor=None)


def preview_single(path, o, H, R, samples=32):
    o.location.x = 0
    size = max(H, 2 * R)
    scn = bpy.context.scene
    scn.cycles.max_bounces = 6
    scn.cycles.transparent_max_bounces = 32
    scn.render.use_persistent_data = False
    scn.render.film_transparent = False
    scn.render.image_settings.color_mode = "RGB"
    for ob in bpy.data.objects:
        if ob.type == "MESH":
            ob.hide_render = ob is not o
    ground = bpy.data.objects.get("VEG_ground")
    if not ground:
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=400)
        ground = pxkit.mesh_object("VEG_ground", bm, "lawn")
    ground.hide_render = False
    dist = size / (2 * math.tan(math.radians(11))) * 1.3
    tz = H * 0.45
    pxkit.preview(path, (dist * 0.45, -dist * 0.88, tz + dist * 0.15), (0, 0, tz), hdri=HDRI, lens=50, res=(640, 360), samples=samples)
    ground.hide_render = True


# --------------------------------------------------------------------------------------------- rocks


def bake_normals(high: bpy.types.Object, low: bpy.types.Object, size: int, path: str, extrusion: float):
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    scn.cycles.device = "CPU"
    scn.cycles.samples = 4
    scn.render.threads_mode = "FIXED"
    scn.render.threads = THREADS
    img = bpy.data.images.new(os.path.basename(path), size, size, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    nodes = []
    for m in low.data.materials:
        n = m.node_tree.nodes.new("ShaderNodeTexImage")
        n.image = img
        m.node_tree.nodes.active = n
        nodes.append((m, n))
    for ob in bpy.data.objects:
        ob.select_set(False)
    high.hide_render = False
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    b = scn.render.bake
    b.use_selected_to_active = True
    b.use_cage = False
    b.cage_extrusion = extrusion
    b.max_ray_distance = extrusion * 4
    b.margin = 8
    b.normal_space = "TANGENT"
    b.target = "IMAGE_TEXTURES"
    bpy.ops.object.bake(type="NORMAL")
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    for m, n in nodes:
        m.node_tree.nodes.remove(n)
    return img


def process_rock(asset_id, cfg):
    t0 = time.time()
    pxkit.reset()
    os.makedirs(os.path.join(WORK, asset_id), exist_ok=True)
    objs = import_source(asset_id, None)
    total = sum(len(o.data.polygons) for o in objs)
    allco = np.concatenate([np.array([v.co for v in o.data.vertices]) for o in objs])
    lows = []
    # each rock: origin at its own footprint centre on the ground, kept at its authored layout position
    for o in objs:
        co = np.array([v.co for v in o.data.vertices])
        c = Vector(((co[:, 0].min() + co[:, 0].max()) / 2, (co[:, 1].min() + co[:, 1].max()) / 2, 0))
        o.data.transform(Matrix.Translation(-c))
        o.location = c
    if len(objs) > 1:  # centre the whole set
        gc = sum((o.location for o in objs), Vector()) / len(objs)
        gc.z = 0
        for o in objs:
            o.location -= gc
    bpy.context.view_layer.update()
    for o in objs:
        share = len(o.data.polygons) / total
        low = o.copy()
        low.data = o.data.copy()
        bpy.context.scene.collection.objects.link(low)
        nm_ = o.name.replace("_LOD0", "").replace(asset_id + "_", "") if len(objs) > 1 else asset_id
        o.name = nm_ + "_high"
        low.name = nm_
        low.data.name = nm_
        lm = o.data.materials[0].copy()
        low.data.materials[0] = lm
        weld(low)
        decimate(low, int(cfg["target"] * share))
        ext = max(o.dimensions)
        nrm_png = os.path.join(WORK, asset_id, f"{low.name}_nrm.png")
        lows.append((o, low, nrm_png, ext))
    # bake all rocks into one map when they share a UV atlas (one material), else one map per rock
    shared = len({o.data.materials[0].name for o, *_ in lows}) == 1 and len(lows) > 1
    if shared:
        # join temporarily-identical copies for baking, keep separate objects for export
        hj = pxkit.join([o for o, *_ in lows], "high_all")
        for _, low, _, _ in lows:
            low.data.materials[0] = lows[0][1].data.materials[0]
        tmp = []
        for _, low, _, _ in lows:
            c = low.copy()
            c.data = low.data.copy()
            bpy.context.scene.collection.objects.link(c)
            tmp.append(c)
        lj = pxkit.join(tmp, "low_all")
        img = bake_normals(hj, lj, 1024, lows[0][2], max(e for *_, e in lows) * 0.02)
        bpy.data.objects.remove(lj)
        hj.hide_render = True
        imgs = [img] * len(lows)
    else:
        imgs = []
        for o, low, png, ext in lows:
            imgs.append(bake_normals(o, low, 1024, png, ext * 0.02))
            o.hide_render = True
    done = set()
    for (o, low, png, ext), img in zip(lows, imgs):
        m = low.data.materials[0]
        if m.name in done:
            continue
        done.add(m.name)
        nt = m.node_tree
        nm = next(n for n in nt.nodes if n.type == "NORMAL_MAP")
        tex = upstream_image(nm.inputs["Color"])
        tex.image = img
        bsdf = bsdf_of(m)
        bsdf.inputs["IOR"].default_value = 1.5
        bsdf.inputs["Specular IOR Level"].default_value = 0.5
    low_objs = [l for _, l, _, _ in lows]
    for ob in bpy.data.objects:
        if ob.type == "MESH" and ob not in low_objs:
            ob.hide_render = True
    co = np.concatenate([np.array([l.matrix_world @ v.co for v in l.data.vertices]) for l in low_objs])
    H = float(co[:, 2].max())
    R = float(np.linalg.norm(co[:, :2], axis=1).max())
    pv = os.path.join(WORK, "previews", f"{asset_id}.png")
    if len(low_objs) > 1:
        tmpj = []
        for l in low_objs:
            t = l.copy()
            t.data = l.data.copy()
            bpy.context.scene.collection.objects.link(t)
            tmpj.append(t)
        pj = pxkit.join(tmpj, "preview_join")
        preview_single(pv, pj, H, R)
        bpy.data.objects.remove(pj)
    else:
        preview_single(pv, low_objs[0], H, R)
    p = os.path.join(OUT, f"{asset_id}.glb")
    log(asset_id, "nodes", [(l.name, tuple(round(x, 3) for x in l.location)) for l in low_objs])
    export_glb(p, low_objs)
    patch_materials(p, double_sided=False)
    compress(p, 1024)
    n = count_tris(p)
    foot = float(np.linalg.norm(co[co[:, 2] < 0.2 * H][:, :2], axis=1).max())
    log(asset_id, f"{total} -> {n} tris", f"{time.time() - t0:.0f}s")
    e = dict(kind="rock", files={"lod0": f"{asset_id}.glb", "lod1": None, "impostor_color": None, "impostor_normal": None},
             height_m=round(H, 2), crown_radius_m=round(R, 2), footprint_radius_m=round(foot, 2), tris={"lod0": n, "lod1": None}, impostor=None)
    if len(low_objs) > 1:
        e["nodes"] = [l.name for l in low_objs]
    return e


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    main(argv)
