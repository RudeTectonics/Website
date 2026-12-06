"""
Assemble the Phase 2 compact coastal city in Blender (bpy) and save it as a .blend for the renderer.

    python city.py --assets ASSETS --terrain TERRAIN_DIR --out OUT_DIR [--parts land,ocean,sky,city,museum,homes,veg]
                   [--hdri belfast_sunset_puresky] [--sun-el 2.2]

Everything is authored in plan coordinates (plan.py) and converted to world coordinates (x east, y north).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "master"))
import geom as G  # noqa: E402
import mats2 as M2  # noqa: E402
import plan as P  # noqa: E402
import master_scene as ms  # noqa: E402

IDX = dict(sky=0, ground=1, arch=2, veg=3, water=4, glass=5, people=6)


# --------------------------------------------------------------------------------------------- land

def grid_mesh(name, H, a, s, mat, coll, step=1, crop=None):
    """Height grid (rows a, cols s) -> mesh in world coordinates."""
    if crop:
        r0, r1, c0, c1 = crop
        H, a, s = H[r0:r1, c0:c1], a[r0:r1], s[c0:c1]
    H, a, s = H[::step, ::step], a[::step], s[::step]
    nr, nc = H.shape
    A, S = np.meshgrid(a, s, indexing="ij")
    V = G.P2W(A.ravel(), S.ravel(), H.ravel())
    idx = np.arange(nr * nc).reshape(nr, nc)
    # quads ordered so the normal points up in world space (plan a->s is a left-handed turn: check below)
    q = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1).reshape(-1, 4)
    ob = G.fast_mesh(name, V, q, mat, coll, smooth=True)
    me = ob.data
    n = np.empty(len(me.polygons) * 3, np.float32)
    me.polygons.foreach_get("normal", n)
    if n.reshape(-1, 3)[:, 2].mean() < 0:
        me.flip_normals()
    return ob


def build_land(A, tdir, coll):
    meta = json.load(open(os.path.join(tdir, "terrain_meta.json")))
    g = meta["grid"]
    H = np.load(os.path.join(tdir, "height.npy"))
    a = g["a0"] + np.arange(H.shape[0]) * g["res"]
    s = g["s0"] + np.arange(H.shape[1]) * g["res"]
    ext = (H.shape[0] * g["res"], H.shape[1] * g["res"])
    cov = os.path.join(tdir, "cover.png")
    mat = M2.terrain(A, sea=P.SEA, cover=(cov, ext, (g["a0"], g["s0"])) if os.path.exists(cov) else None)
    H = np.where(np.abs(H) < 0.05, H - 0.5, H)            # the city's own ground and streets sit on the plain
    ob = grid_mesh("terrain", H, a, s, mat, coll)
    ob.pass_index = IDX["ground"]
    # far ring: low-resolution land beyond the grid so the horizon is continuous (mountains continue along the coast)
    fa = np.arange(-14000, 32001, 90.0)
    fs = np.arange(-22000, 22001, 90.0)
    FA, FS = np.meshgrid(fa, fs, indexing="ij")
    coast = np.array([P.coast_s(min(max(v, g["a0"]), g["a1"] - 1)) for v in fa])[:, None]
    rng = np.random.default_rng(5)
    def fbm(cell):
        gh, gw = int(len(fa) / cell) + 4, int(len(fs) / cell) + 4
        from scipy import ndimage
        z = ndimage.zoom(rng.random((gh, gw)), (len(fa) / (gh - 3), len(fs) / (gw - 3)), order=3)
        return z[:len(fa), :len(fs)]
    n = 0.5 * fbm(40) + 0.3 * fbm(14) + 0.2 * fbm(5)
    d = FS - coast
    Hn = np.where(d > 0, (1 - np.exp(-d / 1400.0)) * (420 + 650 * n) + 8, P.SEA - 30)
    # continuity with the detailed grid: sample it (clamped to its edge) and blend toward the far noise with distance
    ra = np.clip((FA - g["a0"]) / g["res"], 0, H.shape[0] - 1.001)
    rs = np.clip((FS - g["s0"]) / g["res"], 0, H.shape[1] - 1.001)
    r0, c0 = ra.astype(int), rs.astype(int)
    fr, fc = ra - r0, rs - c0
    Hg = (H[r0, c0] * (1 - fr) * (1 - fc) + H[r0 + 1, c0] * fr * (1 - fc) + H[r0, c0 + 1] * (1 - fr) * fc
          + H[r0 + 1, c0 + 1] * fr * fc)
    out_a = np.maximum(np.maximum(g["a0"] - FA, FA - g["a1"]), 0)
    out_s = np.maximum(np.maximum(g["s0"] - FS, FS - g["s1"]), 0)
    w = np.exp(-np.hypot(out_a, out_s) / 2500.0)
    Hf = Hg * w + Hn * (1 - w)
    inside = (FA > g["a0"] + 100) & (FA < g["a1"] - 100) & (FS > g["s0"] + 100) & (FS < g["s1"] - 100)
    Hf = np.where(inside, Hg - 25.0, Hf)                   # just below the detailed terrain: no gaps, no walls
    far = grid_mesh("terrain_far", Hf.astype(np.float32), fa, fs, mat, coll)
    far.pass_index = IDX["ground"]
    return ob, far


def build_ocean(tdir, coll):
    meta = json.load(open(os.path.join(tdir, "terrain_meta.json")))
    g = meta["grid"]
    ext = (g["a0"] + (meta["shape"][0]) * g["res"] - g["a0"], meta["shape"][1] * g["res"])
    mat = M2.ocean(os.path.join(tdir, "water_depth.png"), extent=(ext[0], ext[1]), origin=(g["a0"], g["s0"]))
    R = 60000.0
    V = np.array([[-R, -R, P.SEA], [R, -R, P.SEA], [R, R, P.SEA], [-R, R, P.SEA]])
    ob = G.fast_mesh("ocean", V, np.array([[0, 1, 2, 3]]), mat, coll)
    ob.pass_index = IDX["water"]
    return ob


# --------------------------------------------------------------------------------------------- sky

def hdri_sun_centroid(im):
    """Direction of the sun in an equirectangular HDRI: the luminance-weighted centroid of the pixels within 10 % of
    the peak (a photographed sun is clipped to a plateau, so the single brightest pixel lies anywhere on it)."""
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    lum = px[..., 0] * 0.2126 + px[..., 1] * 0.7152 + px[..., 2] * 0.0722
    j, i = np.nonzero(lum >= 0.9 * lum.max())
    wt = lum[j, i]
    phi = ((i + 0.5) / w - 0.5) * 2 * math.pi
    th = ((j + 0.5) / h - 0.5) * math.pi
    v = np.stack([-np.cos(phi) * np.cos(th), np.sin(phi) * np.cos(th), np.sin(th)], 1)
    m = (v * wt[:, None]).sum(0)
    m /= np.linalg.norm(m)
    return Vector(m.tolist())


def build_sky(A, hdri="belfast_sunset_puresky", sun_el=None, strength=0.6, sun_energy=3.0, sun_disc=0.0):
    """sun_energy is scaled by the HDRI's own sun peak: a sun hidden in cloud gives a softer lamp."""
    """HDRI sky rotated so its sun sits on the arrival axis (azimuth 300), plus a matching sun lamp."""
    w = bpy.data.worlds.new("world")
    bpy.context.scene.world = w
    nt = ms.nodes(w)
    out = ms.N(nt, "ShaderNodeOutputWorld")
    bg = ms.N(nt, "ShaderNodeBackground")
    ms.L(nt, bg.outputs[0], out.inputs[0])
    path = None
    for cand in (os.path.join(A, "src", hdri + "_4k.hdr"), os.path.join(A, "hdri", hdri + "_4k.hdr"),
                 os.path.join(A, "hdri_c", hdri + ".hdr")):
        if os.path.exists(cand):
            path = cand
            break
    im = ms.img(path)
    d = hdri_sun_centroid(im)
    az_h = math.degrees(math.atan2(d.x, d.y)) % 360
    el_h = math.degrees(math.asin(max(min(d.z, 1), -1)))
    rot = math.radians(P_AXIS() - az_h)
    env = ms.N(nt, "ShaderNodeTexEnvironment")
    env.image = im
    tc = ms.N(nt, "ShaderNodeTexCoord")
    mp = ms.N(nt, "ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, rot)
    ms.L(nt, tc.outputs["Generated"], mp.inputs["Vector"])
    ms.L(nt, mp.outputs[0], env.inputs["Vector"])
    ms.L(nt, env.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    el = sun_el if sun_el is not None else max(el_h, 1.0)
    # the sun is placed where it really is on the summer solstice at that elevation (latitude 34.05 N)
    sun_az = P.solar_azimuth(el)
    rot = math.radians(sun_az - az_h)
    mp.inputs["Rotation"].default_value = (0, 0, rot)
    sl = bpy.data.lights.new("sun", "SUN")
    W, Hh = im.size
    pxs = np.empty(W * Hh * 4, np.float32)
    im.pixels.foreach_get(pxs)
    peak = float(pxs.reshape(-1, 4)[:, :3].mean(1).max())
    sl.energy = sun_energy * min(1.0, peak / 2000.0) ** 0.3
    sl.angle = math.radians(0.55)
    sl.color = (1.0, 0.64, 0.40)
    so = bpy.data.objects.new("sun", sl)
    bpy.context.scene.collection.objects.link(so)
    az = math.radians(sun_az)
    ds = Vector((math.sin(az) * math.cos(math.radians(el)), math.cos(az) * math.cos(math.radians(el)), math.sin(math.radians(el))))
    so.rotation_euler = (-ds).to_track_quat("-Z", "Y").to_euler()
    # the sun disc: the photographed sun is clipped and diffused in the HDRI, so a disc of the true angular size
    # (0.53 deg) is added in the world shader on the lamp's direction. Being part of the world it is infinitely far
    # away (a mesh at a finite distance shows parallax: 1 deg of error 500 m from the origin). Camera, glossy and
    # transmission rays see it; diffuse rays do not, so it adds no noise and no light (the lamp does the lighting).
    if sun_disc:
        tc2 = ms.N(nt, "ShaderNodeTexCoord")
        nrm = ms.N(nt, "ShaderNodeVectorMath", operation="NORMALIZE")
        ms.L(nt, tc2.outputs["Generated"], nrm.inputs[0])
        dot = ms.N(nt, "ShaderNodeVectorMath", operation="DOT_PRODUCT")
        ms.L(nt, nrm.outputs[0], dot.inputs[0])
        dot.inputs[1].default_value = tuple(ds.normalized())
        edge = ms.N(nt, "ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        edge.inputs["From Min"].default_value = math.cos(math.radians(0.29))
        edge.inputs["From Max"].default_value = math.cos(math.radians(0.24))
        ms.L(nt, dot.outputs["Value"], edge.inputs["Value"])
        lp = ms.N(nt, "ShaderNodeLightPath")
        vis = M2.math_node(nt, "MAXIMUM", M2.math_node(nt, "MAXIMUM", lp.outputs["Is Camera Ray"], lp.outputs["Is Glossy Ray"]),
                           lp.outputs["Is Transmission Ray"])
        em = ms.N(nt, "ShaderNodeEmission")
        em.inputs["Color"].default_value = (1.0, 0.56, 0.26, 1)
        ms.L(nt, M2.math_node(nt, "MULTIPLY", M2.math_node(nt, "MULTIPLY", edge.outputs[0], vis), float(sun_disc)),
             em.inputs["Strength"])
        add = ms.N(nt, "ShaderNodeAddShader")
        ms.L(nt, bg.outputs[0], add.inputs[0])
        ms.L(nt, em.outputs[0], add.inputs[1])
        ms.L(nt, add.outputs[0], out.inputs[0])
    info = dict(hdri=os.path.basename(path), sun_disc=sun_disc, hdri_sun_azimuth=az_h, hdri_sun_elevation=el_h, sun_lamp_elevation=el,
                sun_azimuth=sun_az, hdri_peak=peak, sun_energy=sl.energy,
                world_rotation_deg=math.degrees(rot), sun_dir=list(ds))
    print("[sky]", info)
    return info


def P_AXIS():
    return G.AXIS_AZ


# --------------------------------------------------------------------------------------------- cameras

def resolve(pt, hs):
    """A view point (a, s, z); s may be ("coast", offset) and z may be ("ground", offset)."""
    a, s, z = pt
    if isinstance(s, (tuple, list)):
        s = P.coast_s(a) + s[1]
    if isinstance(z, (tuple, list)):
        z = float(hs(a, s)) + z[1]
    return a, s, z


def make_camera(name, v, hs=None):
    cam = bpy.data.cameras.new(name)
    cam.lens = v["lens"]
    cam.sensor_width = 36.0
    cam.sensor_fit = "HORIZONTAL"
    cam.shift_y = v.get("shift_y", 0.0)
    cam.clip_start, cam.clip_end = 0.1, 90000.0
    if v.get("ortho"):
        cam.type = "ORTHO"
        cam.ortho_scale = v["ortho"]
    ob = bpy.data.objects.new(name, cam)
    bpy.context.scene.collection.objects.link(ob)
    e = Vector(G.P2W(*resolve(v["eye"], hs)).tolist())
    t = Vector(G.P2W(*resolve(v["target"], hs)).tolist())
    ob.location = e
    d = (t - e).normalized()
    if v.get("up_a"):
        ob.rotation_euler = (0, 0, G.plan_rot())
    else:
        ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob


def build_cameras(tdir, extra=None):
    import vegetation
    hs, _, _ = vegetation.height_sampler(tdir)
    obs = {}
    views = dict(P.VIEWS)
    views.update(extra or {})
    for k, v in views.items():
        obs[k] = make_camera("cam_" + k, v, hs)
    bpy.context.scene.camera = obs["hero"]
    return obs


# --------------------------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", required=True)
    ap.add_argument("--terrain", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--parts", default="land,ocean,sky,city,museum,homes,veg,plaza")
    ap.add_argument("--hdri", default="belfast_sunset_puresky")
    ap.add_argument("--sun-el", type=float, default=None)
    ap.add_argument("--sky-strength", type=float, default=0.6)
    ap.add_argument("--sun-disc", type=float, default=0.0, help="radiance of the visible sun disc (0 = none)")
    ap.add_argument("--name", default="city2")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    a = ap.parse_args(argv)
    parts = set(a.parts.split(","))
    os.makedirs(a.out, exist_ok=True)
    ms.reset()
    t0 = time.time()
    info = dict(parts=sorted(parts))
    land = G.collection("land")
    if "land" in parts:
        build_land(a.assets, a.terrain, land)
    if "ocean" in parts:
        build_ocean(a.terrain, land)
    if "sky" in parts:
        info["sky"] = build_sky(a.assets, a.hdri, a.sun_el, strength=a.sky_strength, sun_disc=a.sun_disc)
    ctx = dict(A=a.assets, T=a.terrain, info=info)
    if "plaza" in parts:
        import plaza
        plaza.build(ctx)
    if "museum" in parts:
        import museum
        museum.build(ctx)
    if "city" in parts:
        import towers
        towers.build(ctx)
    if "homes" in parts:
        import residences
        residences.build(ctx)
    if "veg" in parts:
        import vegetation
        vegetation.build(ctx)
    build_cameras(a.terrain, ctx.get("views"))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(a.out, a.name + ".blend"))
    info["build_seconds"] = round(time.time() - t0, 1)
    json.dump(info, open(os.path.join(a.out, a.name + ".json"), "w"), indent=1, default=str)
    print("[city] saved", os.path.join(a.out, a.name + ".blend"), info["build_seconds"], "s")


if __name__ == "__main__":
    main()
