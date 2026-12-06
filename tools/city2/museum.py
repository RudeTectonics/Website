"""
The museum (bpy + numpy): a habitable sculpture that terminates the arrival axis.

- Two wings: lofted white shells whose section changes along their length (height falls from 46 m at the atrium to
  16 m at the ends; a cantilevered brow shelters a glazed gallery level; the back sweeps down to the ground).
- The atrium: a glass lens (a truncated ellipsoid) carried by a fan of white ribs. Beyond the glass portals the ribs
  turn down to springing points at either side of each portal, so the centre of each portal stays open: on the
  summer solstice the visitor at the entrance sees the setting sun through the front portal, the atrium and the
  back portal (the line of sight is ~9.5 m above the floor at the front portal, ~12.6 m at the back; no rib,
  transom or canopy crosses it).
- The ceremonial entrance: a stepped stone terrace (plaza.py) and a cantilevered canopy blade at 16 m.
- Interior: polished floor, galleries behind the glazing, a mezzanine (double-height gallery), gallery lighting,
  artwork walls, a reserved installation space in the atrium.
- Artwork: placed from the registry museum_artworks.json (image, title, date, medium, dimensions, description,
  narrative, details, placement). Adding or removing an entry needs no change to this file. Until the architect's
  artwork arrives, the entries are generated placeholder canvases, each labelled "ARTWORK PLACEHOLDER".

Local frame: x = plan s, y = plan a - 264 (the museum centre), z up from the terrace top.
"""
from __future__ import annotations

import json
import math
import os

import bpy
import numpy as np

import geom as G
import mats2 as M2
import plan as P
from towers import Acc, offset_outline

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY = os.path.join(HERE, "museum_artworks.json")
FLOOR_Z = 0.9                       # the terrace top (plaza.py): five 0.18 m steps
SX, SY, SZ, YT = 34.0, 52.0, 50.0, 34.0   # atrium ellipsoid semi-axes and the portal planes (|y| = YT)
GLAZE = 8.5                         # glazed gallery level under the brow


def bez(p0, p1, p2, n):
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t ** 2 * p2


def wing_params(u):
    h = 46.0 - 30.0 * u ** 1.4
    yf = -32.0 + 6.0 * u              # front base (glazing line)
    ybrow = yf - (10.0 - 6.0 * u)     # cantilevered brow
    yc = 8.0 - 4.0 * u                # roof crest
    yb = 44.0 - 10.0 * u              # back foot
    return h, yf, ybrow, yc, yb


def wing_section(u):
    """Closed (y, z) loop of the wing section at parameter u (0 at the atrium, 1 at the far end); fixed count 44.
    Returns the loop and the index range of the glazing segment."""
    h, yf, ybrow, yc, yb = wing_params(u)
    g = GLAZE
    pts = []
    pts += list(np.stack([np.linspace(yb, yf, 6, endpoint=False), np.zeros(6)], 1))            # floor line
    glaze0 = len(pts)
    pts += list(np.stack([np.full(4, yf), np.linspace(0, g, 4, endpoint=False)], 1))           # glazing
    glaze1 = len(pts)
    pts += list(bez(np.array([yf, g]), np.array([yf - 2.0, g + 0.2]), np.array([ybrow, g + 1.2]), 6))   # brow soffit
    pts += [np.array([ybrow, g + 1.2]), np.array([ybrow - 0.3, g + 2.0])]                     # brow lip
    pts += list(bez(np.array([ybrow - 0.3, g + 2.6]), np.array([ybrow + (yc - ybrow) * 0.12, h * 1.04]),
                    np.array([yc, h]), 14))                                                   # roof
    pts += list(bez(np.array([yc, h]), np.array([yb + 3.0, h * 0.86]), np.array([yb, 0.0]), 12))   # back
    return np.array(pts), (glaze0, glaze1)


def build_wing(side, mats, coll):
    xs = np.linspace(30.0, 96.0, 29)
    secs = []
    for x in xs:
        u = (x - 30.0) / 66.0
        loop, (g0, g1) = wing_section(u)
        secs.append(np.c_[np.full(len(loop), side * x), loop[:, 0], loop[:, 1]])
    # sections ordered so the loft's caps face outward on both sides
    ob = G.loft(f"museum_wing_{'L' if side < 0 else 'R'}", secs, mats["shell"], coll, cap_top=True, cap_bottom=True, smooth=True)
    me = ob.data
    me.materials.append(mats["glass"])
    K = len(secs[0])
    idx = np.zeros(len(me.polygons), np.int32)
    for i in range(len(secs) - 1):
        for j in range(g0, g1):
            idx[i * K + j] = 1
    me.polygons.foreach_set("material_index", idx)
    # flat shading on the glazing so it stays a clean plane
    sm = np.ones(len(me.polygons), bool)
    sm[idx == 1] = False
    me.polygons.foreach_set("use_smooth", sm)
    return ob


def wing_fins(side, mats, coll):
    """White fins across the wing shell, every 4 m, echoing the atrium ribs (one structural family)."""
    obs = []
    prof = np.array([(-0.6, -0.16), (0.6, -0.16), (0.6, 0.16), (-0.6, 0.16)])
    for x in np.arange(34.0, 95.0, 4.0):
        u = (x - 30.0) / 66.0
        loop, (g0, g1) = wing_section(u)
        c = loop.mean(0)
        seg = loop[g1:]
        tg = np.gradient(seg, axis=0)
        tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
        nrm = np.stack([tg[:, 1], -tg[:, 0]], 1)
        if ((seg - c) * nrm).sum() < 0:
            nrm = -nrm
        p2 = seg + nrm * 0.75
        pts = np.c_[np.full(len(p2), side * x), p2[:, 0], p2[:, 1]]
        pts = pts[(pts[:, 2] > 0.4)]
        if len(pts) > 3:
            obs.append(G.sweep(f"wing_fin_{side}_{int(x)}", pts, prof, mats["white"], coll, smooth=True))
    return obs


def vault_point(theta, y):
    k = math.sqrt(max(1 - (y / SY) ** 2, 0))
    return np.array([SX * k * math.cos(theta), y, SZ * k * math.sin(theta)])


def sightline(sky):
    """Where the line of sight from the entrance camera to the sun crosses the front and back portal planes:
    returns {e: (x_local, z_local)} for e = -1 (front) and +1 (back)."""
    el = math.radians(sky.get("sun_lamp_elevation", 2.0))
    daz = math.radians(sky.get("sun_azimuth", G.AXIS_AZ) - G.AXIS_AZ)
    out = {}
    for e in (-1, 1):
        a = P.MUSEUM["center"][0] + e * YT
        out[e] = (a * math.tan(daz), 1.65 + a * math.tan(el) - FLOOR_Z)
    return out


def build_atrium(mats, coll, sky=None):
    obs = []
    sl = sightline(sky or {})
    ys = np.linspace(-YT, YT, 41)
    th = np.linspace(0, math.pi, 49)
    V = np.array([vault_point(t, y) for y in ys for t in th])
    nT = len(th)
    F = [[i * nT + j, i * nT + j + 1, (i + 1) * nT + j + 1, (i + 1) * nT + j] for i in range(len(ys) - 1) for j in range(nT - 1)]
    obs.append(G.fast_mesh("atrium_glass", V, np.array(F), mats["glass"], coll))
    # ribs: 12 (none on the crown line), along the vault, then down to springing points beside each portal
    prof = np.array([(-0.35, -0.9), (0.35, -0.9), (0.35, 0.9), (-0.35, 0.9)])
    k_end = math.sqrt(1 - (YT / SY) ** 2)
    for i, t in enumerate(np.linspace(0.1, 0.9, 12) * math.pi):
        mid = np.array([vault_point(t, y) for y in np.linspace(-YT, YT, 40)]) * np.array([1.012, 1, 1.012])
        sgn = 1 if math.cos(t) >= 0 else -1
        pts = mid
        obs.append(G.sweep(f"atrium_rib_{i}", pts, prof, mats["white"], coll, smooth=True))
    # portal arches (thick white frames) and the portal glass walls with vertical mullions; transoms off the sightline
    for e in (-1, 1):
        xs_, zs_ = sl[e]
        transoms = [z for z in (6.0, 10.5, 15.0, 19.5, 24.0, 28.5, 33.0) if abs(z - zs_) > 2.6]
        arch = np.array([vault_point(t, e * YT) for t in np.linspace(0, math.pi, 49)])
        obs.append(G.sweep(f"portal_arch_{e}", arch * np.array([1.02, 1, 1.02]), np.array([(-0.8, -1.2), (0.8, -1.2), (0.8, 1.2), (-0.8, 1.2)]),
                           mats["white"], coll))
        rx, rz = SX * k_end, SZ * k_end
        th2 = np.linspace(0, math.pi, 64)
        outline = np.stack([rx * np.cos(th2), rz * np.sin(th2)], 1)
        Vg = np.c_[outline[:, 0], np.full(len(outline), e * YT), outline[:, 1]]
        obs.append(G.fast_mesh(f"portal_glass_{e}", Vg, [list(range(len(Vg)))], mats["glass"], coll))
        mul = Acc()
        for x in np.arange(-rx + 1.5, rx, 3.0):
            if abs(x - xs_) < 2.2:
                continue
            ztop = rz * math.sqrt(max(1 - (x / rx) ** 2, 0))
            mul.prism(np.array([(x - 0.06, e * YT - 0.15), (x + 0.06, e * YT - 0.15), (x + 0.06, e * YT + 0.15), (x - 0.06, e * YT + 0.15)]),
                      0.0, ztop)
        for zt in transoms:
            xh = rx * math.sqrt(max(1 - (zt / rz) ** 2, 0))
            mul.prism(np.array([(-xh, e * YT - 0.12), (xh, e * YT - 0.12), (xh, e * YT + 0.12), (-xh, e * YT + 0.12)]), zt - 0.08, zt + 0.08)
        obs.append(mul.build(f"portal_mullions_{e}", mats["mullion"], coll))
    # the canopy blade over the entrance, tapering, cantilevered from the front portal; kept below the sun's line
    cb = Acc()
    o = np.array([(-16.0, -YT), (16.0, -YT), (12.0, -YT - 18.0), (-12.0, -YT - 18.0)])
    a_lo = P.MUSEUM["center"][0] - YT - 18.0
    z_lo = 1.65 + a_lo * math.tan(math.radians((sky or {}).get("sun_lamp_elevation", 2.0))) - FLOOR_Z
    zc = 16.0 if z_lo > 19.5 or z_lo < 12.0 else max(z_lo - 4.5, 9.5)
    cb.prism(o, zc - 1.0, zc)
    obs.append(cb.build("entrance_canopy", mats["white"], coll))
    return obs


def build_interior(mats, coll, A):
    obs = []
    fl = Acc()
    fl.prism(np.array([(-96.0, -34.0), (96.0, -34.0), (96.0, 44.0), (-96.0, 44.0)]), -0.3, 0.02)
    obs.append(fl.build("museum_floor", mats["floor"], coll))
    walls, mez, lights, rails = Acc(), Acc(), Acc(), Acc()
    for side in (-1, 1):
        # gallery wall behind the glazing (artwork faces the plaza), and a second one on the mezzanine
        walls.prism(np.array([(side * 34.0, -22.4), (side * 86.0, -22.4), (side * 86.0, -22.0), (side * 34.0, -22.0)]), 0.0, 7.6)
        for xx in (40.0, 60.0, 80.0):                                           # cross walls make rooms
            walls.prism(np.array([(side * xx - 0.2, -22.0), (side * xx + 0.2, -22.0), (side * xx + 0.2, -4.0), (side * xx - 0.2, -4.0)]), 0.0, 8.8)
        # mezzanine slab (double-height space along the glazing)
        mez.prism(np.array([(side * 32.0, -16.0), (side * 90.0, -16.0), (side * 90.0, 30.0), (side * 32.0, 30.0)]), 8.8, 9.3)
        walls.prism(np.array([(side * 32.0, -6.4), (side * 84.0, -6.4), (side * 84.0, -6.0), (side * 32.0, -6.0)]), 9.3, 15.5)
        rails.prism(np.array([(side * 32.0, -16.05), (side * 90.0, -16.05), (side * 90.0, -15.95), (side * 32.0, -15.95)]), 9.3, 10.4)
        # light strips: under the brow / mezzanine edge and over the galleries
        for yy in (-29.0, -25.0, -19.0, -11.0):
            lights.prism(np.array([(side * 32.0, yy - 0.15), (side * 90.0, yy - 0.15), (side * 90.0, yy + 0.15), (side * 32.0, yy + 0.15)]),
                         8.6 if yy < -16 else 8.7, 8.75)
    obs.append(walls.build("gallery_walls", mats["plaster"], coll))
    obs.append(mez.build("mezzanine", mats["slab"], coll))
    obs.append(rails.build("mezzanine_rail", mats["glass"], coll))
    obs.append(lights.build("gallery_lights", mats["light"], coll))
    # the reserved installation space in the atrium (off the sightline): a low plinth, marked in the docs
    pl = Acc()
    pl.prism(G.rounded_rect(10.0, 10.0, 1.0) + np.array([-12.0, 8.0]), 0.0, 0.4)
    obs.append(pl.build("installation_plinth_RESERVED", mats["stone"], coll))
    return obs


def wall_slots():
    """Artwork walls and their slots (centre x, face y, normal sign) in local coordinates."""
    slots = {}
    for side, nm in ((-1, "L"), (1, "R")):
        slots[f"W{nm}1"] = dict(level=0, y=-22.45, ny=-1, xs=[side * x for x in (37.0, 46.0, 53.0, 66.0, 73.0, 82.0)], zc=3.2)
        slots[f"W{nm}2"] = dict(level=1, y=-6.45, ny=-1, xs=[side * x for x in (38.0, 48.0, 58.0, 68.0, 78.0)], zc=12.2)
    return slots


def placeholder_images(out_dir, n=12, seed=4):
    """Generated colour-field canvases, each labelled as a placeholder (no existing artwork is imitated)."""
    from PIL import Image, ImageDraw, ImageFont
    os.makedirs(out_dir, exist_ok=True)
    rng = np.random.default_rng(seed)
    paths = []
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    palettes = [((178, 72, 44), (226, 182, 120), (40, 44, 58)), ((36, 70, 98), (190, 200, 196), (214, 150, 66)),
                ((92, 104, 70), (220, 210, 180), (120, 50, 40)), ((20, 22, 28), (160, 40, 30), (230, 220, 200)),
                ((205, 190, 160), (70, 90, 120), (170, 110, 70)), ((60, 40, 70), (200, 120, 90), (240, 220, 170))]
    for i in range(n):
        w, h = (900, 1200) if i % 3 == 0 else (1200, 900) if i % 3 == 1 else (1100, 1100)
        pal = palettes[i % len(palettes)]
        im = Image.new("RGB", (w, h), pal[1])
        d = ImageDraw.Draw(im)
        y = 0
        while y < h:
            bh = int(rng.uniform(0.15, 0.45) * h)
            col = pal[int(rng.integers(0, 3))]
            jitter = tuple(int(np.clip(c + rng.normal(0, 12), 0, 255)) for c in col)
            y0r, y1r = y + int(h * 0.04), min(y + bh, int(h * 0.92))
            if y1r > y0r:
                d.rectangle([int(w * 0.06), y0r, int(w * 0.94), y1r], fill=jitter)
            y += bh
        d.rectangle([0, h - 44, w, h], fill=(240, 238, 232))
        d.text((16, h - 36), f"ARTWORK PLACEHOLDER {i + 1:02d}", fill=(60, 60, 60), font=font)
        p = os.path.join(out_dir, f"placeholder_{i + 1:02d}.jpg")
        im.save(p, quality=88)
        paths.append(p)
    return paths


def ensure_registry(art_dir):
    """Create the artwork registry with placeholder entries if it does not exist."""
    if os.path.exists(REGISTRY):
        return json.load(open(REGISTRY))
    placeholder_images(art_dir)
    slots = wall_slots()
    entries = []
    k = 0
    for wid, w in slots.items():
        for si in range(len(w["xs"])):
            if k >= 12:
                break
            dims = [[90, 120], [120, 90], [110, 110]][k % 3]
            entries.append(dict(
                id=f"placeholder-{k + 1:02d}", placeholder=True,
                image=f"art/placeholder_{k + 1:02d}.jpg",
                title=f"Artwork placeholder {k + 1:02d}", date="", medium="", dimensions_cm=dims,
                description="Placeholder canvas: replace with the architect's artwork (image, title, date, medium, dimensions).",
                narrative="", details=[], placement=dict(wall=wid, slot=si)))
            k += 1
    reg = dict(
        schema=dict(
            id="unique string", placeholder="true until the real artwork is supplied",
            image="path relative to the build directory (or absolute)", title="string", date="string",
            medium="string", dimensions_cm="[width, height] in centimetres (sets the frame size in the model)",
            description="short text", narrative="longer text for the gallery panel", details="list of detail images",
            placement="{wall: one of the wall ids, slot: index along that wall}"),
        walls={k: dict(level=v["level"], slots=len(v["xs"])) for k, v in wall_slots().items()},
        artworks=entries)
    json.dump(reg, open(REGISTRY, "w"), indent=1)
    return reg


def place_artworks(reg, build_dir, mats, coll):
    slots = wall_slots()
    frame_mat = mats["frame"]
    obs = []
    for e in reg["artworks"]:
        w = slots.get(e["placement"]["wall"])
        if w is None or e["placement"]["slot"] >= len(w["xs"]):
            print("[museum] artwork without a valid slot:", e["id"])
            continue
        img = e["image"] if os.path.isabs(e["image"]) else os.path.join(build_dir, e["image"])
        if not os.path.exists(img):
            placeholder_images(os.path.join(build_dir, "art"))
        wc, hc = [d / 100.0 for d in e["dimensions_cm"]]
        scale = 2.2 if w["level"] == 0 else 1.6       # large-format works on the ground-floor wall facing the plaza
        wc, hc = wc * scale, hc * scale
        x, y, zc = w["xs"][e["placement"]["slot"]], w["y"], w["zc"]
        m = M2.image_mat("art_" + e["id"], img, rough=0.55, emission=0.25)
        V = np.array([(x - wc / 2, y - 0.06, zc - hc / 2), (x + wc / 2, y - 0.06, zc - hc / 2),
                      (x + wc / 2, y - 0.06, zc + hc / 2), (x - wc / 2, y - 0.06, zc + hc / 2)])
        uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
        if x < 0:
            uv = [(1, 0), (0, 0), (0, 1), (1, 1)]
            V = V[[1, 0, 3, 2]]
            uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
        ob = G.fast_mesh("art_" + e["id"], V, [[0, 1, 2, 3]], m, coll, uvs=np.array(uv, float))
        fr = Acc()
        t = 0.05
        for (a0, a1, b0, b1) in ((x - wc / 2 - t, x + wc / 2 + t, zc + hc / 2, zc + hc / 2 + t),
                                 (x - wc / 2 - t, x + wc / 2 + t, zc - hc / 2 - t, zc - hc / 2),
                                 (x - wc / 2 - t, x - wc / 2, zc - hc / 2, zc + hc / 2),
                                 (x + wc / 2, x + wc / 2 + t, zc - hc / 2, zc + hc / 2)):
            fr.v.append(np.array([(a0, y - 0.08, b0), (a1, y - 0.08, b0), (a1, y - 0.08, b1), (a0, y - 0.08, b1),
                                  (a0, y, b0), (a1, y, b0), (a1, y, b1), (a0, y, b1)]))
            base = fr.n
            for f in ([0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]):
                fr.f.append(np.array(f) + base)
                fr.uv.extend([(0, 0)] * 4)
            fr.n += 8
        obs += [ob, fr.build("frame_" + e["id"], frame_mat, coll)]
    return obs


def build(ctx):
    A = ctx["A"]
    coll = G.collection("museum")
    MM = ctx.get("pmats")
    if MM is None:
        import master_scene as ms
        MM = ms.Mats(A).build()
    mats = dict(shell=M2.shell("museum_shell", color=(0.84, 0.83, 0.8), rough=0.28, coat=0.3, joint_u=2.4, joint_v=1.2),
                white=M2.shell("museum_ribs", color=(0.86, 0.85, 0.82), rough=0.3, coat=0.25),
                glass=MM["glass"], mullion=MM["mullion"],
                floor=M2.textured(A, "museum_floor", "smooth_concrete_floor", 3.0, tint=(0.9, 0.88, 0.85), rough_mul=0.5),
                plaster=M2.principled("gallery_plaster", (0.86, 0.85, 0.82), rough=0.85),
                slab=M2.principled("museum_slab", (0.82, 0.81, 0.78), rough=0.6),
                light=M2.emitter("gallery_light", (1.0, 0.86, 0.7), 12.0),
                stone=MM["basalt"], frame=M2.principled("frame_oak", (0.32, 0.22, 0.14), rough=0.5))
    obs = [build_wing(-1, mats, coll), build_wing(1, mats, coll)]
    obs += wing_fins(-1, mats, coll) + wing_fins(1, mats, coll)
    obs += build_atrium(mats, coll, ctx["info"].get("sky"))
    ctx["info"]["museum_sightline"] = {str(k): [round(v[0], 2), round(v[1], 2)] for k, v in sightline(ctx["info"].get("sky", {})).items()}
    obs += build_interior(mats, coll, A)
    build_dir = os.path.dirname(ctx["T"].rstrip("/"))
    reg = ensure_registry(os.path.join(build_dir, "art"))
    if not os.path.exists(os.path.join(build_dir, "art")):
        placeholder_images(os.path.join(build_dir, "art"))
    obs += place_artworks(reg, build_dir, mats, coll)
    obs = [o for o in obs if o is not None]
    for o in obs:
        o.pass_index = 2
    e = G.parent_all("museum_grp", obs, coll)
    G.place(e, P.MUSEUM["center"][0], P.MUSEUM["center"][1], FLOOR_Z, 0.0)
    ctx["info"]["museum"] = dict(objects=len(obs), artworks=len(reg["artworks"]),
                                 placeholders=sum(1 for a in reg["artworks"] if a.get("placeholder")))
    print("[museum]", ctx["info"]["museum"])
