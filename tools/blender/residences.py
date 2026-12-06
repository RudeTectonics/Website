"""
PARALLAX hillside houses H1-H6 (east hills). Run with the Blender `bpy` Python module:

    GLTF_TRANSFORM=.../gltf-transform python tools/blender/residences.py [H1,H3] [--render] [--samples 28] [--noexport]

Site convention (shared with the app):
- Blender Z-up, metres. Each house is authored on a 30 deg slope that falls toward Blender -Y (the view /
  downhill side, three.js +Z). Natural terrain: z = y * tan(30 deg), so it passes through the origin.
- Local origin = the main living-floor level (z = 0) at the centre of the footprint.
- Uphill (+Y) edge: an auto court / driveway stub at road level R = T(y_edge), i.e. on the natural terrain.
- Downhill piers / plinth walls run to 18.5 m below the lowest floor so they always meet the app's terrain.
- `terrainCuts` in the manifest are rectangles (three.js x/z) where the terrain must be clamped to <= y
  (excavated terraces, light wells, sunken courts); retaining walls are modelled around them.
- Materials are pxkit roles (PX_<role>); UV0 is world-metre box projection; AO is baked into COLOR_0.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402  (must precede bmesh / mathutils)
import bmesh  # noqa: E402
from mathutils import Vector  # noqa: E402

import pxkit as px  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(REPO, "app", "public", "models", "residential")
PREV = os.environ.get("PX_HOUSE_PREVIEW", os.path.join(os.environ.get("TMPDIR", "/tmp"), "houses"))
HDRI = os.path.join(REPO, "app", "public", "env", "venice_sunset_1k.hdr")
TAN = math.tan(math.radians(30.0))
FAR_BUDGET = 1950
NEAR_BUDGET = 40000


def T(y: float) -> float:
    """Natural terrain height at uphill coordinate y."""
    return y * TAN


# ============================================================================ builder


class House:
    def __init__(self, hid: str, name: str, lowest_floor: float):
        self.id = hid
        self.name = name
        self.objs: list[bpy.types.Object] = []
        self.glass: list[bpy.types.Object] = []
        self.far: list[tuple] = []
        self.pads: list[tuple] = []
        self.lowest_floor = lowest_floor
        self.foot = lowest_floor - 18.5
        self.entry = (0.0, 0.0, 0.0)
        self.road_y = 14.0
        self.notes = ""
        self.cams: list[tuple] = []
        self.planters: list[tuple] = []
        self._n = 0

    # ------------------------------------------------------------------ primitives
    def _obj(self, bm: bmesh.types.BMesh, role: str, ao: float) -> bpy.types.Object:
        self._n += 1
        o = px.mesh_object(f"{self.id}_{self._n:04d}_{role}", bm, role)
        o["ao"] = float(ao or 0.0)
        (self.glass if role == "glass_clear" else self.objs).append(o)
        return o

    def box(self, x0, x1, y0, y1, z0, z1, role, bev=0.02, ao=1.5, far=None, interior=False):
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        z0, z1 = sorted((z0, z1))
        if bev > 0:
            # millimetre outset, varied per box, so faces of abutting boxes never coincide (z-fighting in
            # the rasteriser, black self-occlusion in Cycles); abutting boxes overlap instead of gapping
            e = 0.0006 * (1 + (self._n * 7919) % 13)
            x0, x1, y0, y1, z0, z1 = x0 - e, x1 + e, y0 - e, y1 + e, z0 - e, z1 + e
        sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
        if min(sx, sy, sz) < 1e-4:
            return None
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=Vector((sx, sy, sz)), verts=bm.verts)
        if bev > 0:
            b = min(bev, min(sx, sy, sz) * 0.3)
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=1, profile=0.5, affect="EDGES")
        bmesh.ops.translate(bm, vec=Vector(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)), verts=bm.verts)
        if role in ("glass_clear", "water", "light_warm", "lawn", "planting_soil"):
            ao = 0 if role in ("glass_clear", "light_warm") else ao
        o = self._obj(bm, role, ao)
        if far is None:
            far = (not interior) and role != "light_warm" and max(sx, sy, sz) >= 2.5 and min(sx, sy, sz) >= 0.015
        if far:
            self.far.append(("box", (x0, x1, y0, y1, max(z0, self.foot), z1), role))
        return o

    def prism(self, axis: str, a0: float, a1: float, pts, role, bev=0.02, ao=1.5, far=True):
        """Polygon `pts` in the plane normal to `axis` ('x': (y,z) pts; 'y': (x,z) pts) extruded from a0 to a1."""
        bm = bmesh.new()
        if axis == "x":
            vs = [bm.verts.new((a0, p, q)) for p, q in pts]
            d = Vector((a1 - a0, 0, 0))
        else:
            vs = [bm.verts.new((p, a0, q)) for p, q in pts]
            d = Vector((0, a1 - a0, 0))
        f = bm.faces.new(vs)
        ext = bmesh.ops.extrude_face_region(bm, geom=[f])
        top = [e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, vec=d, verts=top)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        if bev > 0:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bev, segments=1, profile=0.5, affect="EDGES")
        o = self._obj(bm, role, ao)
        if far:
            self.far.append(("prism", (axis, a0, a1, [tuple(p) for p in pts]), role))
        return o

    # ------------------------------------------------------------------ elements
    def deck(self, x0, x1, y0, y1, z, role="travertine", thick=0.45, hole=None, slab="concrete_cast"):
        """Structural slab with a stone top (top at z). `hole` = (hx0,hx1,hy0,hy1) left open (pool)."""
        rects = [(x0, x1, y0, y1)]
        if hole:
            hx0, hx1, hy0, hy1 = hole
            rects = [
                (x0, x1, y0, hy0),
                (x0, x1, hy1, y1),
                (x0, hx0, max(y0, hy0), min(y1, hy1)),
                (hx1, x1, max(y0, hy0), min(y1, hy1)),
            ]
        for a, b, c, d in rects:
            if b - a > 0.01 and d - c > 0.01:
                self.box(a, b, c, d, z - thick, z - 0.03, slab, bev=0.02, ao=2.5)
                self.box(a + 0.01, b - 0.01, c + 0.01, d - 0.01, z - 0.03, z, role, bev=0.008)

    def glaze(self, x0, x1, y0, y1, z0, z1, mull=3.2, frame=True, role="glass_clear"):
        """Glass wall in the plane x=const (x0==x1) or y=const (y0==y1); thin metal head/sill and mullions."""
        t = 0.012
        if abs(y1 - y0) < 1e-6:  # runs along x
            y = y0
            self.box(x0, x1, y - t, y + t, z0, z1, role, bev=0, far=True)
            if frame:
                self.box(x0, x1, y - 0.05, y + 0.05, z1 - 0.07, z1, "metal_dark", bev=0.005, ao=0)
                self.box(x0, x1, y - 0.05, y + 0.05, z0, z0 + 0.04, "metal_dark", bev=0.005, ao=0)
                n = max(1, round((x1 - x0) / mull))
                for i in range(1, n):
                    x = x0 + (x1 - x0) * i / n
                    self.box(x - 0.025, x + 0.025, y - 0.06, y + 0.06, z0, z1, "metal_dark", bev=0.005, ao=0)
        else:  # runs along y
            x = x0
            self.box(x - t, x + t, y0, y1, z0, z1, role, bev=0, far=True)
            if frame:
                self.box(x - 0.05, x + 0.05, y0, y1, z1 - 0.07, z1, "metal_dark", bev=0.005, ao=0)
                self.box(x - 0.05, x + 0.05, y0, y1, z0, z0 + 0.04, "metal_dark", bev=0.005, ao=0)
                n = max(1, round((y1 - y0) / mull))
                for i in range(1, n):
                    y = y0 + (y1 - y0) * i / n
                    self.box(x - 0.06, x + 0.06, y - 0.025, y + 0.025, z0, z1, "metal_dark", bev=0.005, ao=0)

    def rail(self, x0, x1, y0, y1, z, h=1.05):
        """Frameless glass balustrade in a bronze shoe, on a line x=const or y=const."""
        if abs(y1 - y0) < 1e-6:
            self.box(x0, x1, y0 - 0.01, y0 + 0.01, z, z + h, "glass_clear", bev=0, far=False)
            self.box(x0, x1, y0 - 0.04, y0 + 0.04, z - 0.02, z + 0.09, "metal_bronze", bev=0.006, ao=0)
        else:
            self.box(x0 - 0.01, x0 + 0.01, y0, y1, z, z + h, "glass_clear", bev=0, far=False)
            self.box(x0 - 0.04, x0 + 0.04, y0, y1, z - 0.02, z + 0.09, "metal_bronze", bev=0.006, ao=0)

    def room(self, x0, x1, y0, y1, zf, zc, floor="timber", ceil="plaster_white", strips=3, along="x"):
        """Interior behind glass: floor finish, ceiling with dropped panel, cove light and linear downlights."""
        self.box(x0, x1, y0, y1, zf, zf + 0.02, floor, bev=0, interior=True, ao=3.0)
        self.box(x0, x1, y0, y1, zc - 0.02, zc, ceil, bev=0, interior=True, ao=3.0)
        m = 0.45
        px0, px1, py0, py1 = x0 + m, x1 - m, y0 + m, y1 - m
        if px1 - px0 > 1 and py1 - py0 > 1:
            self.box(px0, px1, py0, py1, zc - 0.16, zc - 0.02, ceil, bev=0.01, interior=True, ao=3.0)
            # cove: glowing band on the panel edges, washing the slot above
            c = 0.03
            for a, b, cc, d in ((px0, px1, py0 - c, py0), (px0, px1, py1, py1 + c), (px0 - c, px0, py0, py1), (px1, px1 + c, py0, py1)):
                self.box(a, b, cc, d, zc - 0.07, zc - 0.03, "light_warm", bev=0, interior=True)
            # linear downlights
            for i in range(strips):
                if along == "x":
                    yy = py0 + (py1 - py0) * (i + 0.5) / strips
                    self.box(px0 + 0.8, px1 - 0.8, yy - 0.03, yy + 0.03, zc - 0.175, zc - 0.16, "light_warm", bev=0, interior=True)
                else:
                    xx = px0 + (px1 - px0) * (i + 0.5) / strips
                    self.box(xx - 0.03, xx + 0.03, py0 + 0.8, py1 - 0.8, zc - 0.175, zc - 0.16, "light_warm", bev=0, interior=True)

    # furniture (all face the view, -Y)
    def sofa(self, cx, cy, z, w=3.4, chaise=True):
        I = dict(interior=True, bev=0.03, ao=0.8)
        self.box(cx - w / 2, cx + w / 2, cy - 0.5, cy + 0.5, z, z + 0.42, "plaster_white", **I)
        self.box(cx - w / 2, cx + w / 2, cy + 0.32, cy + 0.52, z, z + 0.78, "plaster_white", **I)
        if chaise:
            self.box(cx + w / 2, cx + w / 2 + 1.0, cy - 1.6, cy + 0.52, z, z + 0.42, "plaster_white", **I)
        self.box(cx - 0.7, cx + 0.7, cy - 2.2, cy - 1.0, z, z + 0.34, "granite_dark", **I)
        self.box(cx - w / 2 - 0.4, cx + w / 2 + 1.3, cy - 2.8, cy + 0.9, z, z + 0.015, "travertine", bev=0, interior=True)

    def dining(self, cx, cy, z, w=2.8):
        I = dict(interior=True, ao=0.8)
        self.box(cx - w / 2, cx + w / 2, cy - 0.5, cy + 0.5, z + 0.70, z + 0.76, "timber", bev=0.01, **I)
        for sx in (-1, 1):
            xx = cx + sx * (w / 2 - 0.35)
            self.box(xx - 0.04, xx + 0.04, cy - 0.38, cy + 0.38, z, z + 0.70, "timber", bev=0.005, **I)
        for sx in (-0.9, -0.3, 0.3, 0.9):
            for sy in (-1, 1):
                self.box(cx + sx * w / 2.4 - 0.23, cx + sx * w / 2.4 + 0.23, cy + sy * 0.78 - 0.22, cy + sy * 0.78 + 0.22, z, z + 0.46, "metal_bronze", bev=0.01, **I)

    def island(self, cx, cy, z, w=3.6):
        self.box(cx - w / 2, cx + w / 2, cy - 0.55, cy + 0.55, z, z + 0.92, "travertine", bev=0.012, interior=True, ao=0.8)
        self.box(cx - w / 2 + 0.3, cx + w / 2 - 0.3, cy - 0.04, cy + 0.04, z + 1.9, z + 1.94, "light_warm", bev=0, interior=True)

    def fireplace(self, cx, cy, z, h, w=3.2, axis="x"):
        """Dark granite core wall with a glowing fire slot facing -Y (axis 'x') or -X/+X (axis 'y')."""
        if axis == "x":
            self.box(cx - w / 2, cx + w / 2, cy - 0.25, cy + 0.25, z, z + h, "granite_dark", bev=0.015, interior=True, ao=1.0)
            self.box(cx - 0.8, cx + 0.8, cy - 0.27, cy - 0.2, z + 0.45, z + 0.75, "light_warm", bev=0, interior=True)
            self.box(cx - w / 2 - 0.2, cx + w / 2 + 0.2, cy - 0.9, cy - 0.25, z, z + 0.3, "granite_dark", bev=0.01, interior=True, ao=1.0)
        else:
            self.box(cx - 0.25, cx + 0.25, cy - w / 2, cy + w / 2, z, z + h, "granite_dark", bev=0.015, interior=True, ao=1.0)
            for s in (-1, 1):
                self.box(cx + s * 0.27 - 0.035, cx + s * 0.27 + 0.035, cy - 0.8, cy + 0.8, z + 0.45, z + 0.75, "light_warm", bev=0, interior=True)

    def bed(self, cx, cy, z):
        I = dict(interior=True, ao=0.8)
        self.box(cx - 1.0, cx + 1.0, cy - 1.1, cy + 1.1, z, z + 0.48, "plaster_white", bev=0.04, **I)
        self.box(cx - 1.4, cx + 1.4, cy + 1.1, cy + 1.25, z, z + 1.1, "timber", bev=0.01, **I)
        for s in (-1, 1):
            self.box(cx + s * 1.5 - 0.3, cx + s * 1.5 + 0.3, cy + 0.6, cy + 1.1, z, z + 0.45, "timber", bev=0.01, **I)
            self.box(cx + s * 1.5 - 0.08, cx + s * 1.5 + 0.08, cy + 0.8, cy + 0.96, z + 0.45, z + 0.75, "light_warm", bev=0, **I)

    def daybed(self, cx, cy, z, rot=False):
        a, b = (0.4, 0.95) if not rot else (0.95, 0.4)
        self.box(cx - a, cx + a, cy - b, cy + b, z, z + 0.2, "timber", bev=0.01, ao=0.8, far=False)
        self.box(cx - a + 0.04, cx + a - 0.04, cy - b + 0.04, cy + b - 0.04, z + 0.2, z + 0.34, "plaster_white", bev=0.03, ao=0.8, far=False)

    def pool(self, x0, x1, y0, y1, zw, vanish="-y", depth=1.5, coping="travertine", catch=0.8):
        """Infinity pool, water surface at zw. The vanishing edge (side `vanish`) spills into a catch basin."""
        w = 0.3
        self.box(x0 - w, x1 + w, y0 - w, y1 + w, zw - depth - 0.3, zw - depth, "concrete_cast", bev=0.02)
        sides = {
            "-y": (x0 - w, x1 + w, y0 - w, y0),
            "+y": (x0 - w, x1 + w, y1, y1 + w),
            "-x": (x0 - w, x0, y0, y1),
            "+x": (x1, x1 + w, y0, y1),
        }
        for k, (a, b, c, d) in sides.items():
            if k == vanish:
                self.box(a, b, c, d, zw - depth, zw - 0.012, "concrete_cast", bev=0.006)
            else:
                self.box(a, b, c, d, zw - depth, zw - 0.02, "concrete_cast", bev=0.01)
                # coping overhanging the water by 3 cm, flush with the deck (zw + 0.05)
                a2, b2, c2, d2 = a, b, c, d
                if k == "-x":
                    b2 += 0.03
                elif k == "+x":
                    a2 -= 0.03
                elif k == "-y":
                    d2 += 0.03
                else:
                    c2 -= 0.03
                self.box(a2, b2, c2, d2, zw - 0.02, zw + 0.05, coping, bev=0.012)
        # water surface (also sheets over the vanishing edge)
        wx0, wx1, wy0, wy1 = x0, x1, y0, y1
        if vanish == "-y":
            wy0 = y0 - w - 0.01
        elif vanish == "+y":
            wy1 = y1 + w + 0.01
        elif vanish == "-x":
            wx0 = x0 - w - 0.01
        else:
            wx1 = x1 + w + 0.01
        self.box(wx0, wx1, wy0, wy1, zw - 0.04, zw, "water", bev=0, ao=1.5, far=True)
        # spill sheet + catch basin
        cz = zw - 0.55
        if vanish == "-y":
            yy = y0 - w
            self.box(x0 - w, x1 + w, yy - 0.025, yy - 0.01, cz, zw - 0.01, "water", bev=0, ao=0)
            self.box(x0 - w - 0.25, x1 + w + 0.25, yy - catch - 0.25, yy, cz - 0.6, cz - 0.05, "concrete_cast", bev=0.02)
            self.box(x0 - w, x1 + w, yy - catch, yy - 0.03, cz - 0.08, cz, "water", bev=0, ao=0, far=False)
            self.box(x0 - w - 0.25, x1 + w + 0.25, yy - catch - 0.25, yy - catch, cz - 0.05, cz + 0.12, coping, bev=0.012)
            for s, xx in ((-1, x0 - w - 0.25), (1, x1 + w)):
                self.box(xx, xx + 0.25, yy - catch, yy, cz - 0.05, cz + 0.12, coping, bev=0.012)
        elif vanish in ("-x", "+x"):
            xx = x0 - w if vanish == "-x" else x1 + w
            sg = -1 if vanish == "-x" else 1
            self.box(xx + sg * 0.01, xx + sg * 0.025, y0 - w, y1 + w, cz, zw - 0.01, "water", bev=0, ao=0)
            xo = xx + sg * (catch + 0.25)
            self.box(xx, xo, y0 - w - 0.25, y1 + w + 0.25, cz - 0.6, cz - 0.05, "concrete_cast", bev=0.02)
            self.box(xx + sg * 0.03, xx + sg * catch, y0 - w, y1 + w, cz - 0.08, cz, "water", bev=0, ao=0, far=False)
            self.box(xx + sg * catch, xo, y0 - w - 0.25, y1 + w + 0.25, cz - 0.05, cz + 0.12, coping, bev=0.012)
        # underwater light line along the back wall
        if vanish == "-y":
            self.box(x0 + 0.5, x1 - 0.5, y1 - 0.012, y1, zw - 0.45, zw - 0.39, "light_warm", bev=0, ao=0)

    def flight(self, a0, a1, s0, z_top, z_bot, axis="y", sign=-1, tread=0.3, role="travertine", light=None, solid_to=None):
        """Stair flight descending from z_top at s0 along `axis` (sign = direction). a0..a1 = width on the
        cross axis. Each step is a cast block; `light` = cross coordinate of a wall face for step lights."""
        n = max(2, round((z_top - z_bot) / 0.175))
        rise = (z_top - z_bot) / n
        for i in range(n - 1):
            top = z_top - (i + 1) * rise
            sa = s0 + sign * i * tread
            sb = s0 + sign * (i + 1) * tread
            if callable(solid_to):
                bot = top - rise - 0.12
            else:
                bot = solid_to if solid_to is not None else top - rise - 0.16
            if axis == "y":
                self.box(a0, a1, sa, sb, bot, top, role, bev=0.012, ao=1.5, far=False)
            else:
                self.box(sa, sb, a0, a1, bot, top, role, bev=0.012, ao=1.5, far=False)
            if light is not None and i % 3 == 1:
                sm = (sa + sb) / 2
                d = 0.02 if light <= a0 + 1e-6 else -0.02
                c0, c1 = sorted((light, light + d))
                if axis == "y":
                    self.box(c0, c1, sm - 0.12, sm + 0.12, top + 0.22, top + 0.28, "light_warm", bev=0, ao=0)
                else:
                    self.box(sm - 0.12, sm + 0.12, c0, c1, top + 0.22, top + 0.28, "light_warm", bev=0, ao=0)
        s1 = s0 + sign * (n - 1) * tread
        if callable(solid_to):
            # one cast support under the flight, down into the ground
            z_a, z_b = z_top - rise - 0.1, z_bot - 0.1
            pts = [(s0, z_a), (s1, z_b), (s1, solid_to(s1)), (s0, solid_to(s0))]
            self.prism("x" if axis == "y" else "y", a0 + 0.01, a1 - 0.01, pts, role, bev=0.01, ao=2.5)
        return s1

    def pad(self, x0, x1, y0, y1, level, walls="lrb", role="concrete_cast", th=0.4, top=0.35):
        """Excavated terrace: clamp terrain to `level` in the rectangle; retaining walls hold the hill."""
        self.pads.append((x0, x1, y0, y1, level - 0.45))
        if T(y1) <= level + 0.05:
            return
        zb = level - 0.6
        ya = max(y0, level / TAN)
        yb = y1 + (th if "b" in walls else 0.0)
        if "b" in walls:
            self.box(x0 - (th if "l" in walls else 0), x1 + (th if "r" in walls else 0), y1, y1 + th, zb, T(y1 + th) + top, role, bev=0.02)
        pts = [(ya, zb), (yb, zb), (yb, T(yb) + top), (ya, level + top)]
        if "l" in walls:
            self.prism("x", x0 - th, x0, pts, role)
        if "r" in walls:
            self.prism("x", x1, x1 + th, pts, role)

    def lifts(self, x0, x1, y0, y1, z0, z1, role="concrete_cast", lift=1.2, base=0.0, bev=0.018):
        """Board-formed concrete cast in lifts on a global grid (base + k*lift): the bevels of the stacked
        boxes read as horizontal pour joints."""
        zs = [z0] + [base + k * lift for k in range(-40, 40) if z0 + 0.15 < base + k * lift < z1 - 0.15] + [z1]
        for a, b in zip(zs, zs[1:]):
            self.box(x0, x1, y0, y1, a, b, role, bev=bev, far=False)
        if max(x1 - x0, y1 - y0, z1 - z0) >= 2.5:
            self.far.append(("box", (x0, x1, y0, y1, max(z0, self.foot), z1), role))

    def wall(self, axis, a0, a1, t0, t1, z0, z1, role="concrete_cast", openings=(), lift=None, base=0.0, bev=0.02):
        """Wall running along `axis` ('x' or 'y') from a0 to a1, thickness t0..t1 on the other axis, with
        rectangular openings (s0, s1, zb, zt). `lift` casts it in board-formed lifts."""
        cuts = sorted({a0, a1, *[o[0] for o in openings], *[o[1] for o in openings]})
        for s0, s1 in zip(cuts, cuts[1:]):
            mid = (s0 + s1) / 2
            op = next((o for o in openings if o[0] <= mid <= o[1]), None)
            spans = [(z0, z1)] if not op else [(z0, op[2]), (op[3], z1)]
            for za, zb in spans:
                if zb - za < 1e-3:
                    continue
                c = (s0, s1, t0, t1) if axis == "x" else (t0, t1, s0, s1)
                if lift:
                    self.lifts(*c, za, zb, role, lift=lift, base=base, bev=bev)
                else:
                    self.box(*c, za, zb, role, bev=bev)

    def basin(self, x0, x1, y0, y1, zw, coping="travertine", w=0.3):
        """Still reflecting pool with a flush stone coping (top at zw + 0.03)."""
        self.box(x0 - w, x1 + w, y0 - w, y1 + w, zw - 0.5, zw - 0.35, "concrete_cast", bev=0.01, far=False)
        self.box(x0, x1, y0, y1, zw - 0.06, zw, "water", bev=0, ao=1.5)
        for a, b, c, d in ((x0 - w, x1 + w, y0 - w, y0), (x0 - w, x1 + w, y1, y1 + w), (x0 - w, x0, y0, y1), (x1, x1 + w, y0, y1)):
            self.box(a, b, c, d, zw - 0.5, zw + 0.03, coping, bev=0.012, far=False)

    def pier(self, x0, x1, y0, y1, ztop, role="concrete_cast", bev=0.02):
        return self.box(x0, x1, y0, y1, self.foot, ztop, role, bev=bev, ao=3.0)

    def lawn(self, x0, x1, y0, y1, z):
        self.box(x0, x1, y0, y1, z - 0.12, z, "lawn", bev=0.0, ao=1.5)

    def planter(self, x0, x1, y0, y1, z0, z1, role="concrete_cast", w=0.22):
        self.box(x0, x1, y0, y0 + w, z0, z1, role, bev=0.015)
        self.box(x0, x1, y1 - w, y1, z0, z1, role, bev=0.015)
        self.box(x0, x0 + w, y0 + w, y1 - w, z0, z1, role, bev=0.015)
        self.box(x1 - w, x1, y0 + w, y1 - w, z0, z1, role, bev=0.015)
        self.box(x0 + w, x1 - w, y0 + w, y1 - w, z0, z1 - 0.12, "planting_soil", bev=0, ao=1.5)
        self.planters.append((x0 + w, x1 - w, y0 + w, y1 - w, z1 - 0.12))

    def uplight(self, x, y, z):
        self.box(x - 0.07, x + 0.07, y - 0.07, y + 0.07, z, z + 0.05, "light_warm", bev=0, ao=0)

    def court(self, x0, x1, y0, R, role="concrete_paving"):
        """Auto court / driveway stub at road level R running to the uphill edge self.road_y."""
        y1 = self.road_y
        self.box(x0, x1, y0, y1, R - 0.35, R, role, bev=0.015)
        # support where the hill is lower than the court
        self.box(x0, x1, y0, y0 + 0.4, min(T(y0), R) - 1.5, R - 0.35, "concrete_cast", bev=0.02)
        ys = max(y0, (R - 0.35) / TAN)
        if ys > y0 + 0.4:
            pts = [(y0 + 0.4, T(y0) - 1.5), (ys, T(ys) - 1.5), (ys, R - 0.35), (y0 + 0.4, R - 0.35)]
            self.prism("x", x0, x0 + 0.35, pts, "concrete_cast")
            self.prism("x", x1 - 0.35, x1, pts, "concrete_cast")

    def canopy(self, x0, x1, y0, y1, z, wall_x=None, role="concrete_cast", R=0.0):
        """Thin cantilevered carport canopy, carried by a single blade wall at wall_x."""
        self.box(x0, x1, y0, y1, z, z + 0.26, role, bev=0.02)
        for i in range(3):
            yy = y0 + (y1 - y0) * (i + 1) / 4
            self.box(x0 + 0.6, x1 - 0.6, yy - 0.025, yy + 0.025, z - 0.012, z, "light_warm", bev=0, ao=0)
        if wall_x is not None:
            self.box(wall_x - 0.18, wall_x + 0.18, y0, y1, R, z, role, bev=0.02)

    # ------------------------------------------------------------------ bookkeeping
    def set_entry(self, x, y, z):
        self.entry = (x, y, z)


# ============================================================================ houses


def build_H1(h: House):
    """Cantilever: lower glass living volume dug into the hill; upper concrete bar cantilevering 12 m."""
    h.road_y = 14.0
    R = T(h.road_y)
    # -- excavation for the living level, with a planted light well on the west
    h.pad(-14.0, 10.0, -2.0, 7.9, 0.0, walls="lr")
    h.pad(-14.0, 10.0, 7.9, 9.5, 4.0, walls="lr")
    # -- stone podium (guest level at -3.8) recessed 3.6 m behind the terrace edge; pool cantilevers over it
    PF = -8.9  # podium front
    h.box(-13.5, 9.5, PF - 0.6, PF, h.foot, -3.8, "stone_natural", ao=3.0)
    h.box(-13.5, 9.5, PF - 0.6, PF, -3.8, -3.75, "metal_dark", bev=0, ao=0)
    h.glaze(-13.0, 9.0, PF - 0.35, PF - 0.35, -3.75, -0.5, mull=2.8)
    h.room(-13.0, 9.0, PF - 0.33, PF + 5.0, -3.75, -0.5, floor="travertine", strips=2)
    h.box(-13.0, 9.0, PF + 5.0, PF + 5.4, -3.75, -0.5, "timber", bev=0.01, interior=True)
    for x in (-9.0, -2.0, 5.0):
        h.bed(x, PF + 2.5, -3.73)
    h.box(-13.5, 9.5, PF - 0.6, PF + 6.0, -4.2, -3.75, "concrete_cast")
    for xs in (-13.5, 8.9):
        h.pier(xs, xs + 0.6, PF - 0.6, 1.2, -0.5, role="stone_natural")
    # -- terrace + infinity pool at living level (pool partly under the cantilever)
    pool = (-13.0, -1.0, -12.2, -9.2)
    h.deck(-14.0, 10.0, -12.5, -5.0, 0.0, hole=(-13.3, -0.7, -12.5, -8.9))
    h.pool(*pool, -0.05, vanish="-y", depth=1.25)
    h.rail(-0.7, 10.0, -12.45, -12.45, 0.0)
    h.rail(10.0, 10.0, -12.45, -5.0, 0.0)
    h.daybed(3.0, -9.5, 0.0)
    h.daybed(5.0, -9.5, 0.0)
    h.box(3.6, 4.4, -10.0, -9.2, 0.0, 0.35, "granite_dark", bev=0.01, far=False)
    # -- lower volume A: glass living pavilion
    A = (-13.0, 9.0, -5.0, 7.5)
    h.box(-13.4, 9.4, -5.05, 7.9, -0.45, 0.0, "concrete_cast")
    h.box(-13.4, 9.4, 7.5, 7.9, 0.0, 3.6, "concrete_cast")
    h.box(9.0, 9.4, -5.05, 7.5, 0.0, 3.6, "concrete_cast")
    h.box(-13.4, 9.4, -7.6, 7.9, 3.6, 4.05, "concrete_cast")  # roof with 2.6 m overhang
    h.glaze(-13.0, 9.0, -5.0, -5.0, 0.0, 3.6, mull=3.6)
    h.glaze(-13.0, -13.0, -5.0, 7.5, 0.0, 3.6, mull=3.2)
    h.room(-13.0, 9.0, -4.98, 7.5, 0.0, 3.6, floor="timber", strips=4)
    h.sofa(-8.0, -1.0, 0.02)
    h.fireplace(-8.0, 4.2, 0.02, 3.58, w=4.0)
    h.dining(1.5, -1.2, 0.02)
    h.island(2.0, 4.0, 0.02)
    h.box(5.6, 9.0, 6.6, 7.5, 0.02, 3.58, "timber", bev=0.01, interior=True)  # timber joinery wall
    h.planter(-14.4, -13.45, -2.0, 7.9, -0.45, -0.1)
    # green roof over A (outside the upper bar)
    h.lawn(-13.2, -6.1, -7.3, 7.7, 4.17)
    h.lawn(4.1, 9.2, -7.3, 7.7, 4.17)
    h.lawn(-14.0, 10.0, 7.9, 9.5, 4.17)
    # -- upper bar B, cantilevering 12 m beyond A's glass line
    h.box(-6.0, 4.0, -17.0, 9.0, 3.55, 4.05, "concrete_cast")
    h.box(-6.0, 4.0, -17.0, 9.0, 7.2, 7.65, "concrete_cast")
    h.box(3.65, 4.0, -17.0, 9.0, 4.05, 7.2, "concrete_cast")
    h.box(-6.0, 4.0, 8.65, 9.0, 4.05, 7.2, "concrete_cast")
    # west wall with a 10 m ribbon window in a deep reveal
    h.box(-6.0, -5.65, -17.0, 9.0, 4.05, 5.0, "concrete_cast")
    h.box(-6.0, -5.65, -17.0, 9.0, 6.9, 7.2, "concrete_cast")
    h.box(-6.0, -5.65, -17.0, -16.2, 5.0, 6.9, "concrete_cast")
    h.box(-6.0, -5.65, -6.0, 9.0, 5.0, 6.9, "concrete_cast")
    h.glaze(-5.78, -5.78, -16.2, -6.0, 5.0, 6.9, mull=3.4)
    # view end: full-height glass recessed 0.7 m in the concrete frame
    h.glaze(-5.65, 3.65, -16.3, -16.3, 4.05, 7.2, mull=4.65)
    # timber-lined reveal of the view frame
    h.box(-5.65, 3.65, -17.0, -16.3, 7.12, 7.2, "timber", bev=0.005, far=False)
    h.box(-5.65, -5.57, -17.0, -16.3, 4.05, 7.2, "timber", bev=0.005, far=False)
    h.box(3.57, 3.65, -17.0, -16.3, 4.05, 7.2, "timber", bev=0.005, far=False)
    h.box(-5.65, 3.65, -17.0, -16.3, 4.05, 4.09, "timber", bev=0.005, far=False)
    h.room(-5.65, 3.65, -16.28, 8.65, 4.05, 7.2, floor="timber", strips=2, along="y")
    h.bed(-1.0, -12.0, 4.07)
    h.sofa(-1.0, -4.0, 4.07, w=2.6, chaise=False)
    h.box(-5.6, -5.0, -3.0, 6.0, 4.07, 7.18, "timber", bev=0.01, interior=True)
    h.lawn(-5.7, 3.7, -16.7, 8.7, 7.77)
    # soffit lights under the cantilever
    for x in (-4.5, -1.0, 2.5):
        h.box(x - 0.03, x + 0.03, -16.5, -6.0, 3.535, 3.55, "light_warm", bev=0, ao=0)
    # -- auto court at road level, entry pavilion with stair down, cantilevered carport
    h.court(-14.4, 10.4, 9.5, R)
    h.box(-14.4, 10.4, 9.5, 9.9, 3.6, R - 0.4, "concrete_cast")
    h.box(-5.5, -0.5, 9.9, 12.6, 3.6, R, "concrete_cast", ao=3.0)  # stair shaft (buried)
    h.glaze(-5.5, -0.5, 12.6, 12.6, R, R + 2.8)
    h.glaze(-5.5, -5.5, 9.9, 12.6, R, R + 2.8)
    h.glaze(-0.5, -0.5, 9.9, 12.6, R, R + 2.8)
    h.box(-5.5, -0.5, 9.9, 10.2, R, R + 2.8, "concrete_cast")
    h.room(-5.5, -0.5, 10.2, 12.6, R, R + 2.8, floor="travertine", strips=1)
    h.box(-4.8, -1.2, 10.3, 11.0, R, R + 2.78, "timber", bev=0.01, interior=True)
    h.box(-6.3, 0.3, 9.6, 13.4, R + 2.8, R + 3.05, "concrete_cast")
    h.canopy(1.0, 10.2, 10.1, 13.8, R + 2.7, wall_x=10.0, R=R)
    h.set_entry(-3.0, 13.0, R)
    h.cams = [
        ("a", (-30.0, -40.0, 4.0), (-2.0, -4.0, 1.5), 32),
        ("b", (1.2, -7.4, 1.6), (-14.0, -15.5, 0.4), 20),
    ]
    h.notes = "Upper bar cantilevers 12 m past the glass living pavilion; infinity pool partly beneath it."


def build_H2(h: House):
    """Stone Terraces: three stone-walled pavilions stepping down the slope; each roof is the terrace
    (green apron + travertine) of the tier above; a stone stair cascade runs down the east flank."""
    h.road_y = 14.0
    R = T(h.road_y)
    S = "stone_natural"
    D = 8.5
    tiers = [(-1, -14.0, 13.0), (0, -14.0, 13.0), (1, -10.0, 13.0)]
    for idx, (k, x0, x1) in enumerate(tiers):
        z = 4.0 * k
        yf = -13.0 + 7.0 * (k + 1)
        yb = yf + D
        zc = z + 3.45
        h.pad(x0, x1, yf, yb + 0.4, z, walls="")
        h.box(x0 - 0.6, x1 + 0.6, yf - 0.05, yb + 0.4, z - 0.45, z, "concrete_cast")
        y_fin = -17.2 if k == -1 else yf - 1.4
        zlow = h.foot if k == -1 else z - 4.45
        for xa, xb in ((x0 - 0.6, x0), (x1, x1 + 0.6)):
            h.box(xa, xb, y_fin, yb + 0.4, zlow, z + 4.0, S, bev=0.025, ao=2.0)
        h.box(x0, x1, yb, yb + 0.4, z - 0.45, z + 3.6, S, bev=0.02)
        # roof: thick slab over the room, thin 0.28 m overhang with timber soffit
        h.box(x0 - 0.6, x1 + 0.6, yf - 0.3, yb + 0.4, zc + 0.03, z + 4.0, "concrete_cast")
        h.box(x0 - 0.6, x1 + 0.6, yf - 2.6, yf - 0.3, z + 3.72, z + 4.0, "concrete_cast", bev=0.015)
        h.box(x0 - 0.58, x1 + 0.58, yf - 2.58, yf - 0.3, z + 3.69, z + 3.72, "timber", bev=0.004)
        for i in range(3):
            yy = yf - 0.6 - i * 0.7
            h.box(x0 + 0.5, x1 - 0.5, yy - 0.025, yy + 0.025, z + 3.68, z + 3.69, "light_warm", bev=0, ao=0)
        h.glaze(x0, x1, yf, yf, z, zc, mull=3.4)
        h.room(x0, x1, yf, yb, z, zc, floor="travertine", ceil="timber", strips=3)
        cx = (x0 + x1) / 2
        if k == 0:
            h.sofa(x0 + 7.5, yf + 3.4, z + 0.02)
            h.fireplace(x0 + 2.0, yf + 4.0, z + 0.02, 3.4, w=3.0, axis="y")
            h.dining(cx + 4.5, yf + 3.0, z + 0.02)
            h.island(cx + 4.5, yf + 6.4, z + 0.02)
        elif k == 1:
            h.bed(cx + 2.0, yf + 4.0, z + 0.02)
            h.sofa(cx - 6.0, yf + 3.0, z + 0.02, w=2.6, chaise=False)
        else:
            h.sofa(cx - 3.0, yf + 3.5, z + 0.02, w=4.0)
            h.box(cx - 4.5, cx - 1.5, yb - 0.6, yb - 0.1, z + 0.6, z + 2.2, "granite_dark", bev=0.01, interior=True)
            h.bed(cx + 6.0, yf + 4.5, z + 0.02)
        h.box(x1 - 3.0, x1, yb - 0.7, yb, z + 0.02, zc - 0.02, "timber", bev=0.01, interior=True)
        # roof / terrace above
        if idx + 1 < len(tiers):
            nx0, nx1 = tiers[idx + 1][1], tiers[idx + 1][2]
            ytop = yf + 7.0
            h.box(x0 - 0.58, x1 + 0.58, yf - 0.3, ytop, z + 4.0, z + 4.03, "travertine", bev=0.006)
            h.lawn(x0 - 0.58, x1 + 0.58, yf - 2.58, yf - 0.4, z + 4.14)
            h.rail(x0 - 0.5, x1 + 0.5, yf - 0.35, yf - 0.35, z + 4.03)
            if nx0 > x0:
                h.lawn(x0 - 0.58, nx0 - 0.7, yf - 0.4, yb + 0.4, z + 4.14)
                h.planter(nx0 - 4.4, nx0 - 1.2, yf + 1.0, yf + 4.2, z + 4.0, z + 4.7, S)
            for xx in (x0 + 2.0, x1 - 2.0):
                h.daybed(xx, yf + 1.6, z + 4.03, rot=True)
        else:
            h.lawn(x0 - 0.58, x1 + 0.58, yf - 2.58, yb + 0.38, z + 4.14)
    # -- lowest terrace with infinity pool on a stone podium
    zl = -4.0
    pool = (-13.0, -1.0, -16.6, -14.0)
    h.deck(-14.6, 15.6, -17.2, -13.0, zl, hole=(-13.3, -0.7, -17.2, -13.7))
    h.pool(*pool, zl - 0.05, vanish="-y", depth=1.25)
    h.box(-14.6, 15.6, -17.2, -16.6, h.foot, zl - 1.65, S, ao=3.0)
    h.box(-14.6, -13.55, -17.2, -16.6, zl - 1.65, zl - 0.45, S)
    h.box(-0.45, 15.6, -17.2, -16.6, zl - 1.65, zl - 0.45, S)
    h.rail(-0.45, 15.5, -17.15, -17.15, zl)
    h.daybed(4.0, -15.0, zl, rot=True)
    h.daybed(7.0, -15.0, zl, rot=True)
    # -- stone stair cascade on the east flank: court -> tier 1 -> tier 0 -> pool terrace
    sx0, sx1 = 13.6, 15.2
    ground = lambda s: T(s) - 0.8  # noqa: E731
    e1 = h.flight(sx0, sx1, 10.3, R, 4.0, sign=-1, role=S, light=sx1, solid_to=ground)
    h.box(sx0, sx1, 0.3, e1, ground(1.0), 4.0, S, bev=0.015)
    e2 = h.flight(sx0, sx1, 0.3, 4.0, 0.0, sign=-1, role=S, light=sx1, solid_to=ground)
    h.box(sx0, sx1, -9.4, e2, ground(-8.0), 0.0, S, bev=0.015)
    e3 = h.flight(sx0, sx1, -9.4, 0.0, zl, sign=-1, role=S, light=sx1, solid_to=ground)
    h.box(sx0, sx1, -17.2, e3, h.foot, zl, S, bev=0.015)
    prof = [(10.3, R + 1.0), (e1, 5.0), (0.3, 5.0), (e2, 1.0), (-9.4, 1.0), (e3, zl + 1.0), (-17.2, zl + 1.0),
            (-17.2, T(-17.2) - 2.0), (10.3, T(10.3) - 2.0)]
    h.prism("x", sx1, sx1 + 0.4, prof[::-1], S, bev=0.02, ao=2.5)
    # -- auto court at road level
    h.court(4.0, 16.0, 10.3, R)
    h.box(4.0, 13.6, 9.9, 10.3, 3.6, R, S, bev=0.02)
    h.planter(4.3, 10.0, 12.2, 13.7, R, R + 0.6, S)
    h.canopy(4.4, 11.6, 10.4, 12.0, R + 2.7, wall_x=None)
    for xx in (4.6, 11.4):
        h.box(xx - 0.08, xx + 0.08, 10.5, 10.66, R, R + 2.7, "metal_dark", bev=0.005, ao=0)
    h.set_entry(14.4, 10.6, R)
    h.cams = [
        ("a", (-28.0, -42.0, 2.0), (0.0, -5.0, 0.0), 30),
        ("b", (11.0, -10.5, 1.65), (-8.0, -13.0, 0.8), 20),
    ]
    h.notes = "Three stone pavilions step 4 m per tier with the slope; roofs are the green/travertine terraces above."


def build_H3(h: House):
    """Glass Pavilion: a thin roof floats over a glass box on a deep concrete plinth that bridges from the
    hill out over the slope on two blade walls; a long infinity pool runs along the edge."""
    h.road_y = 14.0
    R = T(h.road_y)
    X0, X1, YF, YB = -16.0, 16.0, -11.2, 8.0
    h.pad(X0, X1, -1.0, YB, 0.0, walls="lrb", role="stone_natural")
    pool = (-14.5, 10.5, -10.6, -8.0)
    h.deck(X0, X1, YF, YB, 0.0, thick=1.65, hole=(-14.8, 10.8, YF, -7.7))
    h.pool(*pool, -0.05, vanish="-y", depth=1.25)
    h.rail(10.8, X1, YF + 0.05, YF + 0.05, 0.0)
    h.rail(X0, -14.8, YF + 0.05, YF + 0.05, 0.0)
    # blade walls carrying the plinth over the slope, recessed 1.5 m
    for xa in (-12.6, 11.4):
        h.pier(xa, xa + 0.8, YF + 1.5, 1.5, -1.65)
    # glass box
    gx0, gx1, gy0, gy1, H = -10.0, 8.0, -6.0, 3.0, 3.4
    h.glaze(gx0, gx1, gy0, gy0, 0.0, H, mull=4.5)
    h.glaze(gx0, gx1, gy1, gy1, 0.0, H, mull=4.5)
    h.glaze(gx0, gx0, gy0, gy1, 0.0, H, mull=4.5)
    h.glaze(gx1, gx1, gy0, gy1, 0.0, H, mull=4.5)
    h.room(gx0, gx1, gy0, gy1, 0.0, H, floor="travertine", strips=3)
    h.box(-6.0, -3.2, -0.6, 2.6, 0.02, H - 0.02, "timber", bev=0.01, interior=True)
    h.box(3.0, 5.6, -0.2, 2.6, 0.02, H - 0.02, "timber", bev=0.01, interior=True)
    h.sofa(-6.0, -3.6, 0.02, w=3.0)
    h.dining(0.6, -3.4, 0.02, w=2.6)
    h.island(0.4, 1.0, 0.02, w=3.0)
    h.fireplace(6.5, -3.2, 0.02, 1.2, w=2.2, axis="y")
    # floating roof
    rx0, rx1, ry0, ry1 = -14.0, 12.0, -9.8, 6.4
    h.box(rx0, rx1, ry0, ry1, H, H + 0.3, "concrete_cast", bev=0.02)
    h.box(rx0 - 0.02, rx1 + 0.02, ry0 - 0.02, ry1 + 0.02, H + 0.12, H + 0.3, "metal_dark", bev=0.006, ao=0, far=False)
    for yy in (-8.9, -7.6, 4.6, 5.6):
        h.box(rx0 + 0.6, rx1 - 0.6, yy - 0.025, yy + 0.025, H - 0.012, H, "light_warm", bev=0, ao=0)
    for xx in (-12.8, 10.8):
        h.box(xx - 0.025, xx + 0.025, -7.0, 4.0, H - 0.012, H, "light_warm", bev=0, ao=0)
    for xx in (-13.0, -4.5, 3.5, 11.0):
        for yy in (-9.0, 5.6):
            h.box(xx - 0.08, xx + 0.08, yy - 0.08, yy + 0.08, 0.0, H, "metal_dark", bev=0.01, ao=0)
    h.box(rx0 + 0.3, rx1 - 0.3, ry0 + 0.3, ry1 - 0.3, H + 0.3, H + 0.36, "concrete_paving", bev=0.01, far=False)
    # terrace furniture
    h.daybed(-12.0, -6.4, 0.0, rot=True)
    h.daybed(-12.0, -4.2, 0.0, rot=True)
    h.box(9.5, 12.0, -6.0, -3.0, 0.0, 0.74, "timber", bev=0.01, far=False)
    # sunken rear garden in the cut
    h.lawn(-15.95, 15.95, 3.6, 6.9, 0.12)
    h.planter(-15.95, 15.95, 6.9, 7.95, 0.0, 0.7, "stone_natural")
    for xx in (-10.0, -4.0, 2.0, 8.0, 14.0):
        h.uplight(xx, 6.7, 0.12)
    # entry tower (stair + lift) rising to the court, with a vertical light slot
    tx0, tx1, ty0, ty1 = -16.0, -12.4, 4.6, 9.6
    h.wall("x", tx0, tx1, ty0, ty0 + 0.4, -1.65, R + 3.0, openings=[(-14.6, -13.8, 0.0, R + 2.6)], lift=1.5, base=-1.65)
    h.lifts(tx0, tx0 + 0.4, ty0 + 0.4, ty1, -1.65, R + 3.0, lift=1.5, base=-1.65)
    h.lifts(tx1 - 0.4, tx1, ty0 + 0.4, ty1, -1.65, R + 3.0, lift=1.5, base=-1.65)
    h.box(tx0 + 0.4, tx1 - 0.4, ty1 - 0.4, ty1, -1.65, R, "concrete_cast")
    h.box(tx0, tx1, ty0, ty1, R + 3.0, R + 3.3, "concrete_cast", bev=0.02)
    h.glaze(-14.6, -13.8, ty0 + 0.2, ty0 + 0.2, 0.0, R + 2.6, mull=99)
    h.box(tx0 + 0.4, tx1 - 0.4, ty0 + 0.4, ty1 - 0.4, R + 2.9, R + 2.95, "light_warm", bev=0, ao=0, far=False)
    h.glaze(tx0 + 0.4, tx1 - 0.4, ty1, ty1, R, R + 2.6, mull=99)
    h.court(-16.4, 2.0, 9.6, R)
    h.box(-16.4, 2.0, 8.4, 9.6, 3.0, R - 0.35, "stone_natural", bev=0.02)
    h.planter(-11.8, 1.6, 9.8, 11.0, R, R + 0.55, "stone_natural")
    h.set_entry(-14.2, 9.8, R)
    h.cams = [
        ("a", (-30.0, -42.0, 4.0), (-1.0, -3.0, 0.0), 30),
        ("b", (14.0, -6.5, 1.65), (-8.0, -10.5, 0.6), 20),
    ]
    h.notes = "Floating 0.3 m roof on slender columns over a fully glazed box; plinth bridges onto two blade walls."


def build_H4(h: House):
    """Monolith: a board-formed concrete box cast in 1.2 m lifts, lifted off the slope on a recessed dark
    plinth, with a single 12 x 6.4 m opening framed 2.6 m deep and lined in timber; roof terrace entered
    by a bridge from the road."""
    h.road_y = 14.0
    R = T(h.road_y)
    X0, X1, YF, YB, Z0 = -9.0, 9.0, -13.0, 6.0, -4.6
    ZT = R + 1.0  # parapet top
    L = dict(lift=1.2, base=Z0, bev=0.02)
    ox0, ox1, oz1 = -6.0, 6.0, 6.4
    # front frame mass (2.6 m deep), cast around the opening
    h.wall("x", X0, X1, YF, YF + 2.6, Z0, ZT, openings=[(ox0, ox1, 0.0, oz1)], **L)
    h.wall("y", YF + 2.6, YB, X0, X0 + 0.5, Z0, ZT, **L)
    h.wall("y", YF + 2.6, YB, X1 - 0.5, X1, Z0, ZT, **L)
    h.wall("x", X0 + 0.5, X1 - 0.5, YB - 0.5, YB, Z0, ZT, openings=[(-1.5, 1.5, R, ZT + 1)], **L)
    h.box(X0 + 0.5, X1 - 0.5, YF + 2.6, YB - 0.5, Z0, Z0 + 0.4, "concrete_cast")
    h.box(X0 + 0.5, X1 - 0.5, YF + 2.6, YB - 0.5, -0.45, 0.0, "concrete_cast")
    h.box(X0 + 0.5, X1 - 0.5, YF + 2.6, YB - 0.5, 7.4, R - 0.03, "concrete_cast")
    # timber-lined reveal
    T_ = dict(bev=0.005, far=False)
    h.box(ox0, ox1, YF - 0.01, YF + 2.6, 0.0, 0.05, "timber", **T_)
    h.box(ox0, ox1, YF - 0.01, YF + 2.6, oz1 - 0.05, oz1, "timber", **T_)
    h.box(ox0, ox0 + 0.05, YF - 0.01, YF + 2.6, 0.0, oz1, "timber", **T_)
    h.box(ox1 - 0.05, ox1, YF - 0.01, YF + 2.6, 0.0, oz1, "timber", **T_)
    for xx in (ox0 + 0.06, ox1 - 0.06):
        h.box(xx - 0.01, xx + 0.01, YF + 0.3, YF + 2.3, oz1 - 0.2, oz1 - 0.06, "light_warm", bev=0, ao=0)
    h.box(ox0 + 0.6, ox1 - 0.6, YF + 1.2, YF + 1.25, oz1 - 0.06, oz1 - 0.05, "light_warm", bev=0, ao=0)
    h.glaze(ox0, ox1, YF + 2.6, YF + 2.6, 0.05, oz1 - 0.05, mull=4.0)
    h.rail(ox0 + 0.05, ox1 - 0.05, YF + 0.25, YF + 0.25, 0.05)
    # double-height timber-lined living room with a library mezzanine
    ix0, ix1, iy0, iy1 = X0 + 0.5, X1 - 0.5, YF + 2.6, YB - 0.5
    h.room(ix0, ix1, iy0, iy1, 0.0, 7.4, floor="timber", ceil="timber", strips=3)
    for a, b, c, d in ((ix0, ix0 + 0.06, iy0, iy1), (ix1 - 0.06, ix1, iy0, iy1), (ix0, ix1, iy1 - 0.06, iy1)):
        h.box(a, b, c, d, 0.02, 7.38, "timber", bev=0, interior=True)
    for a, b, c, d in ((ix0, ox0, iy0, iy0 + 0.06), (ox1, ix1, iy0, iy0 + 0.06)):
        h.box(a, b, c, d, 0.02, 7.38, "timber", bev=0, interior=True)
    h.box(ox0, ox1, iy0, iy0 + 0.06, oz1, 7.38, "timber", bev=0, interior=True)
    my = 0.5
    h.box(ix0, ix1, my, iy1, 3.6, 4.0, "concrete_cast", bev=0.01, interior=True)
    h.box(ix0, ix1, my - 0.02, my, 3.6, 4.0, "timber", bev=0, interior=True)
    h.rail(ix0, ix1, my + 0.1, my + 0.1, 4.0)
    for xx in (-6.0, -2.0, 2.0, 6.0):
        h.box(xx - 0.025, xx + 0.025, my + 0.4, iy1 - 0.4, 3.585, 3.6, "light_warm", bev=0, interior=True)
    h.box(ix0 + 0.1, ix1 - 0.1, iy1 - 0.5, iy1 - 0.06, 4.0, 7.3, "timber", bev=0.01, interior=True)  # library wall
    h.sofa(-1.5, -4.5, 0.02, w=3.6)
    h.fireplace(ix0 + 0.3, -3.5, 0.02, 3.58, w=3.4, axis="y")
    h.dining(3.0, -1.0, 0.02, w=2.6)
    h.island(1.0, 3.0, 0.02, w=4.0)
    # recessed dark plinth: the box hovers 3 m off the slope at its front
    h.pier(-7.0, 7.0, YF + 3.0, YF + 3.6, Z0, role="granite_dark")
    for xa in (-7.0, 6.4):
        h.pier(xa, xa + 0.6, YF + 3.0, 0.0, Z0, role="granite_dark")
    h.pad(X0, X1, -8.0, YB, Z0, walls="")
    # roof terrace: travertine, still reflecting pool, stair head, bridge to the road
    h.box(X0 + 0.5, X1 - 0.5, YF + 0.05, YB - 0.5, R - 0.03, R, "travertine", bev=0.006)
    h.box(ox0, ox1, YF + 0.05, YF + 2.6, R - 1.0, R - 0.03, "concrete_cast", bev=0.0, far=False)
    h.basin(-7.6, 7.6, -11.6, -6.4, R + 0.0)
    h.box(2.5, 8.4, 0.6, 5.4, R, R + 2.7, "concrete_cast", bev=0.02)
    h.box(2.9, 8.0, 0.55, 0.6, R + 0.0, R + 2.4, "glass_clear", bev=0)
    h.box(2.9, 8.0, 0.4, 0.55, R + 2.38, R + 2.42, "light_warm", bev=0, ao=0)
    h.box(-1.5, 1.5, YB, 10.3, R - 0.45, R, "concrete_cast", bev=0.02)
    for xx in (-1.5, 1.5):
        h.rail(xx, xx, YB, 10.3, R)
    h.court(-8.0, 10.0, 10.3, R)
    h.planter(-7.6, -2.2, 12.2, 13.7, R, R + 0.6, "concrete_cast")
    # east pool terrace at living level
    h.deck(9.0, 16.4, -12.6, 1.0, 0.0, hole=(9.7, 15.9, -12.6, -1.7))
    h.pool(10.0, 15.6, -12.0, -2.0, -0.05, vanish="-y", depth=1.25)
    h.pier(15.8, 16.4, -12.3, 1.4, -0.45, role="stone_natural")
    h.box(9.0, 16.4, -12.3, -11.7, h.foot, -1.65, "stone_natural", ao=3.0)
    h.rail(16.3, 16.3, -1.7, 1.0, 0.0)
    h.pad(9.0, 16.4, -1.0, 1.0, 0.0, walls="rb", role="stone_natural")
    h.set_entry(0.0, 10.3, R)
    h.cams = [
        ("a", (-26.0, -42.0, 4.0), (2.0, -4.0, 1.0), 30),
        ("b", (2.0, -2.5, 1.6), (-1.0, -30.0, 1.2), 20),
    ]
    h.notes = "Board-formed box (1.2 m lifts) with one 12 x 6.4 m opening, 2.6 m deep, timber-lined; roof reached by bridge."


def build_H5(h: House):
    """Long House: a 40 m bar on the contour, thin timber-soffited roof between stone end walls, a 26 m lap
    pool parallel to it on a stone base, a stair along the rear retaining wall up to the road."""
    h.road_y = 10.0
    R = T(h.road_y)
    S = "stone_natural"
    X0, X1, YF, YB, H = -19.0, 19.0, -4.0, 4.4, 3.3
    h.pad(X0 - 0.6, X1 + 0.6, -1.0, 8.0, 0.0, walls="lrb", role=S)
    h.box(X0 - 0.6, X1 + 0.6, YF - 0.05, YB + 0.4, -0.45, 0.0, "concrete_cast")
    # roof: 0.32 m slab, 3.2 m overhang, timber soffit
    h.box(X0 - 1.0, X1 + 1.0, YF - 3.2, YB + 1.0, H, H + 0.32, "concrete_cast", bev=0.015)
    h.box(X0 - 0.98, X1 + 0.98, YF - 3.18, YB + 0.98, H - 0.03, H, "timber", bev=0.004)
    for yy in (YF - 2.4, YF - 1.2, YB + 0.5):
        h.box(X0 + 0.2, X1 - 0.2, yy - 0.025, yy + 0.025, H - 0.042, H - 0.03, "light_warm", bev=0, ao=0)
    h.lawn(X0 - 0.7, X1 + 0.7, YF - 2.9, YB + 0.7, H + 0.44)
    # stone end walls projecting as fins
    for xa, xb in ((X0 - 0.6, X0), (X1, X1 + 0.6)):
        h.box(xa, xb, YF - 3.2, YB + 0.4, -0.45, H - 0.03, S, bev=0.025)
    h.glaze(X0, X1, YF, YF, 0.0, H - 0.03, mull=3.17)
    h.glaze(X0, 6.0, YB, YB, 0.0, H - 0.03, mull=3.1)
    h.box(6.0, X1, YB, YB + 0.4, 0.0, H - 0.03, S, bev=0.02)
    h.room(X0, X1, YF, YB, 0.0, H - 0.03, floor="timber", ceil="timber", strips=2)
    h.sofa(-13.5, -1.2, 0.02)
    h.fireplace(-8.5, 0.5, 0.02, H - 0.05, w=3.0, axis="y")
    h.dining(-3.0, -1.0, 0.02)
    h.island(2.0, 2.2, 0.02)
    for xa in (6.0, 11.5):
        h.box(xa, xa + 1.4, -0.6, YB, 0.02, H - 0.05, "timber", bev=0.01, interior=True)
    h.bed(15.3, -0.4, 0.02)
    h.bed(9.3, -1.2, 0.02)
    # terrace with 26 m lap pool and its stone base (guest level at -3.6 behind slot windows)
    pool = (-17.0, 8.0, -9.4, -7.0)
    h.deck(X0 - 0.6, X1 + 0.6, -10.75, YF - 0.05, 0.0, hole=(-17.55, 8.55, -10.75, -6.7))
    h.pool(*pool, -0.05, vanish="-y", depth=1.25)
    h.rail(8.55, X1 + 0.6, -10.7, -10.7, 0.0)
    h.rail(X0 - 0.6, -17.55, -10.7, -10.7, 0.0)
    h.daybed(11.0, -8.0, 0.0)
    h.daybed(13.0, -8.0, 0.0)
    h.daybed(15.0, -8.0, 0.0)
    bz = -1.7
    h.wall("x", X0 - 0.6, X1 + 0.6, -10.6, -10.0, h.foot, bz, role=S,
           openings=[(-16.0, -10.0, -3.4, -2.2), (-6.0, 0.0, -3.4, -2.2), (4.0, 10.0, -3.4, -2.2), (13.0, 17.0, -3.4, -2.2)])
    for a, b in ((-16.0, -10.0), (-6.0, 0.0), (4.0, 10.0), (13.0, 17.0)):
        h.box(a, b, -10.32, -10.28, -3.4, -2.2, "glass_interior", bev=0)
    h.box(X0 - 0.6, -17.55, -10.6, -10.0, bz, -0.45, S)
    h.box(8.55, X1 + 0.6, -10.6, -10.0, bz, -0.45, S)
    for xa in (X0 - 0.6, X1):
        h.pier(xa, xa + 0.6, -10.6, 1.5, -0.45, role=S)
    # rear garden in the cut; stair rising along the retaining wall to the road court
    h.lawn(X0, 6.0, YB + 0.5, 6.3, 0.1)
    h.planter(X0, 6.0, 6.3, 7.98, 0.0, 0.6, S)
    for xx in (-15.0, -9.0, -3.0, 3.0):
        h.uplight(xx, 6.1, 0.1)
    top = h.flight(6.4, 8.0, 16.6, R, 0.0, axis="x", sign=-1, role=S, light=8.0, solid_to=-0.45)
    h.box(16.6, X1 + 0.6, 6.4, 8.0, -0.45, R, S, bev=0.02)
    h.court(10.0, X1 + 0.6, 8.0, R)
    h.box(10.0, X1 + 0.6, 8.0, 8.4, 0.0, R - 0.35, S, bev=0.02)
    h.canopy(11.0, X1 + 0.4, 8.2, 9.9, R + 2.7, wall_x=None)
    for xx in (11.3, 19.3):
        h.box(xx - 0.08, xx + 0.08, 9.6, 9.76, R, R + 2.7, "metal_dark", bev=0.005, ao=0)
    h.set_entry(18.0, 8.4, R)
    h.cams = [
        ("a", (-30.0, -44.0, 3.0), (0.0, -3.0, 0.0), 28),
        ("b", (17.5, -6.0, 1.65), (-4.0, -11.0, 0.3), 20),
    ]
    h.notes = "40 m bar on the contour; parallel 25 m lap pool spills over the stone base; stair along rear wall to road."


def build_H6(h: House):
    """Courtyard: U plan (bedroom wing, family wing, living wing) around a travertine courtyard with a tree
    planter; the glass living room cantilevers 10 m beyond its stone podium."""
    h.road_y = 14.0
    R = T(h.road_y)
    S = "stone_natural"
    H = 3.5
    h.pad(-16.4, 16.4, -6.0, 11.4, 0.0, walls="lr", role=S)
    # podium (stone) under the courtyard and west wing
    h.box(-16.4, 6.0, -9.6, -9.0, h.foot, -0.45, S, ao=3.0)
    h.pier(-16.4, -15.8, -9.6, 1.2, -0.45, role=S)
    h.box(6.0, 16.4, -6.6, -6.0, h.foot, -0.45, S, ao=3.0)
    h.pier(15.8, 16.4, -6.6, 1.2, -0.45, role=S)
    h.pier(5.4, 6.0, -9.6, -6.0, -0.45, role=S)
    # courtyard
    h.deck(-8.0, 6.0, -9.6, 5.0, 0.0)
    h.planter(-3.6, 0.6, -2.2, 2.0, 0.0, 0.5, S)
    for xx, yy in ((-3.0, -1.6), (0.0, -1.6), (-3.0, 1.4), (0.0, 1.4)):
        h.uplight(xx, yy, 0.38)
    h.basin(-6.8, -5.4, -7.0, 3.6, 0.0)
    h.rail(-7.9, 5.4, -9.5, -9.5, 0.0)
    h.daybed(2.6, -6.6, 0.0)
    h.daybed(4.4, -6.6, 0.0)
    # west wing (bedrooms)
    wx0, wx1, wy0, wy1 = -16.0, -8.0, -9.0, 5.0
    h.box(wx0 - 0.4, wx1, wy0, 11.4, -0.45, 0.0, "concrete_cast")
    h.box(wx0 - 0.4, wx0, wy0, 11.0, 0.0, H, S, bev=0.025)
    h.glaze(wx0, wx1, wy0, wy0, 0.0, H, mull=4.0)
    h.glaze(wx1, wx1, wy0, wy1, 0.0, H, mull=3.5)
    h.room(wx0, wx1, wy0, wy1, 0.0, H, floor="timber", ceil="timber", strips=2, along="y")
    h.bed(-12.0, -5.0, 0.02)
    h.box(wx0, wx1, -1.0, -0.8, 0.02, H - 0.02, "timber", bev=0.005, interior=True)
    h.bed(-12.0, 2.0, 0.02)
    h.box(wx0 - 0.4, wx1 + 0.8, wy0 - 1.2, wy1, H, H + 0.42, "concrete_cast")
    h.lawn(wx0 - 0.2, wx1 + 0.6, wy0 - 1.0, 4.2, H + 0.54)
    # back wing (family / kitchen) below, bedroom bar above; the retaining wall behind carries the court
    bx0, bx1, by0, by1 = -16.0, 16.0, 5.0, 11.0
    h.box(bx0, bx1, by0, by1 + 0.4, -0.45, 0.0, "concrete_cast")
    h.glaze(wx1, 6.0, by0, by0, 0.0, H, mull=3.5)
    h.room(-8.0, 6.0, by0, by1, 0.0, H, floor="timber", ceil="timber", strips=2)
    h.island(-1.0, 8.6, 0.02, w=4.0)
    h.dining(-1.0, 6.4, 0.02)
    h.box(-7.8, 5.8, by1 - 0.5, by1, 0.02, H - 0.02, "timber", bev=0.01, interior=True)
    h.box(bx0 - 0.4, bx1 + 0.4, by1, by1 + 0.4, -0.45, R - 0.35, S, bev=0.02, ao=2.0)
    h.box(bx0 - 0.4, 6.0, 4.2, by1, H, H + 0.42, "concrete_cast")
    U0, U1, uy0 = H + 0.45, H + 0.45 + 3.2, 6.5
    h.box(bx0, 6.0, 4.2, uy0, H + 0.42, H + 0.45, "travertine", bev=0.006)
    h.rail(wx1 + 0.8, 6.0, 4.3, 4.3, H + 0.45)
    h.box(bx0 - 0.4, bx0, uy0, by1, H + 0.42, U1, S, bev=0.025)
    h.box(6.0, 6.4, uy0, by1, H + 0.42, U1, "concrete_cast")
    h.glaze(bx0, 6.0, uy0, uy0, U0, U1, mull=3.7)
    h.room(bx0, 6.0, uy0, by1, U0, U1, floor="timber", ceil="timber", strips=2)
    h.bed(-11.0, 8.9, U0 + 0.02)
    h.sofa(-4.5, 8.8, U0 + 0.02, w=2.8, chaise=False)
    h.box(bx0 - 0.4, 6.4, uy0 - 1.0, by1 + 0.4, U1, U1 + 0.45, "concrete_cast")
    for yy in (uy0 - 0.7, uy0 - 0.35):
        h.box(bx0, 6.0, yy - 0.025, yy + 0.025, U1 - 0.012, U1, "light_warm", bev=0, ao=0)
    h.lawn(bx0 - 0.2, 6.2, uy0 - 0.8, by1 + 0.2, U1 + 0.57)
    # east wing: living room, glazed, cantilevering 10 m past the podium
    ex0, ex1, ey0, ey1 = 6.0, 16.0, -16.0, 5.0
    h.box(ex0, ex1 + 0.4, ey0, ey1, -0.6, 0.0, "concrete_cast")
    h.box(ex0 - 0.6, ex1 + 0.4, ey0, by1, H, H + 0.5, "concrete_cast")
    h.wall("y", ey0, by1, ex1, ex1 + 0.4, 0.0, H, openings=[(ey0 + 1.0, -7.0, 1.0, 2.6)])
    h.glaze(ex1 + 0.2, ex1 + 0.2, ey0 + 1.0, -7.0, 1.0, 2.6, mull=3.0)
    h.glaze(ex0, ex1, ey0, ey0, 0.0, H, mull=5.0)
    h.glaze(ex0, ex0, ey0, ey1, 0.0, H, mull=3.5)
    h.room(ex0, ex1, ey0, ey1, 0.0, H, floor="travertine", ceil="plaster_white", strips=3, along="y")
    h.sofa(10.0, -11.5, 0.02)
    h.fireplace(14.6, -6.0, 0.02, H - 0.04, w=3.2, axis="y")
    h.dining(11.0, -2.0, 0.02)
    h.lawn(ex0 - 0.5, ex1 + 0.3, ey0 + 0.1, ey1, H + 0.62)
    for xx in (8.0, 11.0, 14.0):
        h.box(xx - 0.03, xx + 0.03, ey0 + 0.5, -7.0, -0.615, -0.6, "light_warm", bev=0, ao=0)
    # gate pavilion at the road court (stair down into the family wing)
    h.court(-16.8, 16.8, by1 + 0.4, R)
    h.box(-3.0, 3.0, 9.0, by1 + 0.4, 0.0, R, "concrete_cast", ao=3.0)
    h.wall("x", -3.4, 3.4, 12.0, 12.4, R, R + 3.0, role=S, openings=[(-0.8, 0.8, R, R + 2.5)])
    h.box(-3.4, 3.4, 11.4, 12.4, R + 3.0, R + 3.3, "concrete_cast", bev=0.02)
    h.box(-0.8, 0.8, 12.18, 12.22, R, R + 2.5, "timber", bev=0.004)
    h.box(-0.78, 0.78, 12.4, 12.42, R + 2.46, R + 2.5, "light_warm", bev=0, ao=0)
    h.planter(5.0, 15.0, 12.5, 13.8, R, R + 0.55, S)
    h.set_entry(0.0, 12.6, R)
    h.cams = [
        ("a", (-28.0, -42.0, 4.0), (2.0, -4.0, 1.0), 30),
        ("b", (-6.0, 3.0, 1.65), (8.0, -14.0, 1.5), 20),
    ]
    h.notes = "U plan around a courtyard with a tree planter and reflecting basin; living wing cantilevers 10 m."


# ============================================================================ pipeline


def tri_count(o: bpy.types.Object) -> int:
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def fill_ao(o: bpy.types.Object, v: float = 1.0):
    me = o.data
    if "AO" not in me.color_attributes:
        me.color_attributes.new("AO", "BYTE_COLOR", "POINT")
    at = me.color_attributes["AO"]
    for d in at.data:
        d.color = (v, v, v, 1.0)
    me.color_attributes.active_color = at
    me.color_attributes.render_color_index = me.color_attributes.active_color_index


def finish_near(h: House, scale: float = 1.0) -> bpy.types.Object:
    for o in h.objs:
        if o["ao"] > 0:
            px.subdivide_long_edges(o, o["ao"] * scale)
    if os.environ.get("PX_DEBUG"):
        top = sorted(h.objs + h.glass, key=lambda o: -tri_count(o))[:14]
        for o in top:
            mn, mx = bounds(o)
            print(f"   {tri_count(o):6d} {o.name:28s} {tuple(round(v, 1) for v in mn)} {tuple(round(v, 1) for v in mx)}", flush=True)
    main = px.join(h.objs, f"{h.id}")
    gl = px.join(h.glass, f"{h.id}_glass") if h.glass else None
    px.uv_world_box(main)
    if gl:
        px.uv_world_box(gl)
        gl.hide_render = True
    px.bake_ao([main], samples=48, distance=5.0, max_edge=None)
    if gl:
        gl.hide_render = False
        fill_ao(gl)
        main = px.join([main, gl], h.id)
    return main


def build_far(h: House) -> bpy.types.Object:
    items = sorted(h.far, key=lambda it: -_far_area(it))
    hb = House(h.id + "_far", h.name, h.lowest_floor)
    tris = 0
    for kind, g, role in items:
        role = "glass_interior" if role == "glass_clear" else role
        if role in ("metal_dark", "metal_bronze"):
            continue
        cost = 12 if kind == "box" else 2 * (len(g[3]) - 2) + 2 * len(g[3])
        if tris + cost > FAR_BUDGET:
            continue
        tris += cost
        if kind == "box":
            hb.box(*g, role, bev=0, ao=0, far=False)
        else:
            hb.prism(*g, role, bev=0, ao=0, far=False)
    objs = hb.objs + hb.glass
    o = px.join(objs, f"{h.id}_far")
    px.uv_world_box(o)
    px.bake_ao([o], samples=32, distance=5.0, max_edge=None)
    return o


def _far_area(it) -> float:
    kind, g, role = it
    if kind == "box":
        x0, x1, y0, y1, z0, z1 = g
        d = sorted((x1 - x0, y1 - y0, z1 - z0))
        a = d[1] * d[2]
    else:
        axis, a0, a1, pts = g
        ys = [p[0] for p in pts]
        zs = [p[1] for p in pts]
        a = max((max(ys) - min(ys)) * (max(zs) - min(zs)) * 0.6, abs(a1 - a0) * (max(zs) - min(zs)))
    if role in ("glass_clear", "water"):
        a *= 1.5
    return a


def bounds(o: bpy.types.Object):
    vs = [o.matrix_world @ v.co for v in o.data.vertices]
    mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    return mn, mx


# ----------------------------------------------------------------------------- preview


def preview_materials():
    g = px.mat("glass_clear")
    b = g.node_tree.nodes.get("Principled BSDF")
    b.inputs["Alpha"].default_value = 0.16
    b.inputs["Roughness"].default_value = 0.02
    w = px.mat("water")
    b = w.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.35, 0.75, 0.8, 1)
    b.inputs["Roughness"].default_value = 0.02
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["IOR"].default_value = 1.33
    lw = px.mat("light_warm")
    b = lw.node_tree.nodes.get("Principled BSDF")
    b.inputs["Emission Strength"].default_value = float(os.environ.get("PX_EMIT", "22"))
    # preview-only: darker, more physical albedos so the dusk read is honest (the app owns the real look)
    for role, col in (("concrete_cast", (0.34, 0.34, 0.33)), ("concrete_paving", (0.25, 0.25, 0.245)), ("plaster_white", (0.62, 0.61, 0.58)),
                      ("travertine", (0.52, 0.45, 0.35)), ("stone_natural", (0.20, 0.155, 0.11)), ("timber", (0.30, 0.16, 0.07))):
        px.mat(role).node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (*col, 1)


def _axis(lo, hi, near=45.0, fine=1.5, coarse=12.0):
    v, out = lo, []
    while v < hi:
        out.append(round(v, 3))
        v += fine if abs(v) < near else coarse
    out.append(hi)
    return set(out)


def terrain(h: House, valley=-46.0):
    xs = _axis(-400.0, 400.0)
    ys = _axis(-500.0, 140.0)
    for x0, x1, y0, y1, lv in h.pads:
        for v, s in ((x0, xs), (x1, xs), (y0, ys), (y1, ys)):
            s.update((round(v - 0.02, 3), round(v, 3), round(v + 0.02, 3)))
    xs, ys = sorted(xs), sorted(ys)

    def z(x, y):
        zz = max(T(y), valley)  # the city floor below the hills (preview only)
        for x0, x1, y0, y1, lv in h.pads:
            if x0 - 1e-4 <= x <= x1 + 1e-4 and y0 - 1e-4 <= y <= y1 + 1e-4:
                zz = min(zz, lv)
        return zz

    verts = [(x, y, z(x, y)) for y in ys for x in xs]
    nx = len(xs)
    faces = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i) for j in range(len(ys) - 1) for i in range(nx - 1)]
    me = bpy.data.meshes.new("terrain")
    me.from_pydata(verts, [], faces)
    m = bpy.data.materials.get("preview_ground") or bpy.data.materials.new("preview_ground")
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (0.075, 0.07, 0.045, 1)
    bs.inputs["Roughness"].default_value = 0.95
    me.materials.append(m)
    return px.link(bpy.data.objects.new("terrain", me))


def scatter(h: House, mn, mx, seed=7):
    """Preview-only scrub and trees on the hillside and in planters (the app plants its own)."""
    import random

    rnd = random.Random(seed)
    shrub = bpy.data.materials.get("preview_shrub") or bpy.data.materials.new("preview_shrub")
    shrub.use_nodes = True
    shrub.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.035, 0.05, 0.022, 1)
    shrub.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.9
    bark = px.mat("timber")
    bm = bmesh.new()
    tm = bmesh.new()

    def blob(x, y, z, r, sz=0.75):
        g = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
        bmesh.ops.scale(bm, vec=Vector((r * rnd.uniform(0.8, 1.2), r * rnd.uniform(0.8, 1.2), r * sz)), verts=g["verts"])
        bmesh.ops.translate(bm, vec=Vector((x, y, z)), verts=g["verts"])

    def tree(x, y, z, hgt, r):
        g = bmesh.ops.create_cone(tm, cap_ends=True, segments=6, radius1=0.12, radius2=0.08, depth=hgt * 0.6)
        bmesh.ops.translate(tm, vec=Vector((x, y, z + hgt * 0.3)), verts=g["verts"])
        for _ in range(3):
            blob(x + rnd.uniform(-r, r) * 0.4, y + rnd.uniform(-r, r) * 0.4, z + hgt * rnd.uniform(0.6, 0.85), r * rnd.uniform(0.6, 0.9), 0.8)

    pads = [(a - 0.6, b + 0.6, c - 0.6, d + 0.6) for a, b, c, d, _ in h.pads]
    n = 0
    while n < 900:
        x, y = rnd.uniform(-110, 110), rnd.uniform(-75, 90)
        if mn.x - 2.5 < x < mx.x + 2.5 and mn.y - 2.5 < y < mx.y + 1.0:
            continue
        if abs(y - h.road_y - 3.5) < 3.5:  # keep the road corridor clear
            continue
        z = T(y)
        if rnd.random() < 0.12:
            tree(x, y, z, rnd.uniform(5, 9), rnd.uniform(1.6, 2.6))
        else:
            blob(x, y, z + 0.2, rnd.uniform(0.5, 1.6))
        n += 1
    for x0, x1, y0, y1, z in h.planters:
        if (x1 - x0) * (y1 - y0) > 3.0 and min(x1 - x0, y1 - y0) > 1.0:
            tree((x0 + x1) / 2, (y0 + y1) / 2, z, 6.5, 2.4)
        else:
            for i in range(max(1, int(max(x1 - x0, y1 - y0) / 1.2))):
                t = (i + 0.5) / max(1, int(max(x1 - x0, y1 - y0) / 1.2))
                xx = x0 + (x1 - x0) * (t if x1 - x0 > y1 - y0 else 0.5)
                yy = y0 + (y1 - y0) * (t if y1 - y0 >= x1 - x0 else 0.5)
                blob(xx, yy, z + 0.25, 0.55)
    out = []
    for b, m, name in ((bm, shrub, "pv_shrubs"), (tm, bark, "pv_trunks")):
        me = bpy.data.meshes.new(name)
        b.to_mesh(me)
        b.free()
        me.materials.append(m)
        for p in me.polygons:
            p.use_smooth = True
        out.append(px.link(bpy.data.objects.new(name, me)))
    return out


def setup_world(rot_deg=180.0, strength=1.0):
    scn = bpy.context.scene
    world = bpy.data.worlds.get("PreviewWorld") or bpy.data.worlds.new("PreviewWorld")
    scn.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(HDRI, check_existing=True)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(rot_deg))
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    # camera rays see a clean dusk gradient instead of the Venice backplate; lighting stays the HDRI
    sky = nt.nodes.new("ShaderNodeBackground")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.95, 0.52, 0.30, 1)
    cr.elements[1].position = 0.35
    cr.elements[1].color = (0.10, 0.14, 0.32, 1)
    e = cr.elements.new(0.08)
    e.color = (0.55, 0.42, 0.48, 1)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], sky.inputs["Color"])
    sky.inputs["Strength"].default_value = 0.9
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg.outputs["Background"], mix.inputs[1])
    nt.links.new(sky.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


def sun(az_deg=-35.0, elev_deg=7.0, strength=2.2):
    """Low warm sunset key, coming from the downhill (city / -Y) side."""
    o = bpy.data.objects.get("sun")
    if not o:
        ld = bpy.data.lights.new("sun", "SUN")
        o = px.link(bpy.data.objects.new("sun", ld))
    o.data.energy = strength
    o.data.color = (1.0, 0.62, 0.38)
    o.data.angle = math.radians(1.5)
    az, el = math.radians(az_deg), math.radians(elev_deg)
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))  # towards the sun
    o.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    return o


def shoot(path, loc, target, lens, samples):
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    scn.cycles.device = "CPU"
    scn.cycles.samples = samples
    scn.cycles.use_denoising = True
    scn.cycles.max_bounces = 6
    scn.cycles.transparent_max_bounces = 12
    scn.render.resolution_x, scn.render.resolution_y = 960, 540
    scn.render.resolution_percentage = 100
    scn.view_settings.exposure = float(os.environ.get("PX_EXPOSURE", "-0.4"))
    scn.view_settings.view_transform = "AgX"
    scn.view_settings.look = "AgX - Medium High Contrast" if "AgX - Medium High Contrast" in [i.identifier for i in scn.view_settings.bl_rna.properties["look"].enum_items] else "None"
    cam = bpy.data.objects.get("cam") or px.link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    cam.data.lens = lens
    cam.data.clip_end = 5000
    cam.location = Vector(loc)
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scn.camera = cam
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)


# ----------------------------------------------------------------------------- main

BUILDERS = {
    "H1": ("Cantilever", build_H1, -3.8),
    "H2": ("Stone Terraces", build_H2, -4.0),
    "H3": ("Glass Pavilion", build_H3, 0.0),
    "H4": ("Monolith", build_H4, -4.2),
    "H5": ("Long House", build_H5, -3.6),
    "H6": ("Courtyard", build_H6, 0.0),
}


def run(hid: str, render: bool, samples: int, export: bool) -> dict:
    t0 = time.time()
    name, fn, lowest = BUILDERS[hid]
    for scale in (1.0, 1.2, 1.4, 1.7, 2.0):
        px.reset()
        h = House(hid, name, lowest)
        fn(h)
        near = finish_near(h, scale)
        ntris = tri_count(near)
        if ntris <= NEAR_BUDGET - 500:
            break
        print(f"[{hid}] {ntris} tris at AO edge scale {scale}; coarsening", flush=True)
    mn, mx = bounds(near)
    rec = {}
    near_path = os.path.join(OUT, f"{hid}.glb")
    far_path = os.path.join(OUT, f"{hid}_far.glb")
    if export:
        px.export_glb(near_path, [near])
        px.optimize_glb(near_path)
    print(f"[{hid}] near tris {ntris}  bounds {tuple(round(v, 1) for v in mn)} .. {tuple(round(v, 1) for v in mx)}  {time.time() - t0:.0f}s", flush=True)
    if render:
        os.makedirs(PREV, exist_ok=True)
        preview_materials()
        ter = terrain(h)
        veg = scatter(h, mn, mx)
        setup_world(rot_deg=float(os.environ.get("PX_HDRI_ROT", "100")), strength=float(os.environ.get("PX_HDRI_STR", "0.8")))
        sun(float(os.environ.get("PX_SUN_AZ", "-70")), float(os.environ.get("PX_SUN_EL", "6")), float(os.environ.get("PX_SUN_STR", "1.8")))
        cams = list(h.cams)
        if os.environ.get("PX_CAM"):
            v = [float(t) for t in os.environ["PX_CAM"].split(",")]
            cams = [("x", tuple(v[0:3]), tuple(v[3:6]), v[6])]
        if os.environ.get("PX_SIDE"):
            cams.append(("side", (-75.0, -30.0, -2.0), (0.0, -2.0, -1.0), 35))
            cams.append(("top", (25.0, 40.0, 30.0), (0.0, -2.0, 0.0), 28))
        for tag, loc, tgt, lens in cams:
            shoot(os.path.join(PREV, f"{hid}_{tag}.png"), loc, tgt, lens, samples)
            print(f"[{hid}] rendered {tag} {time.time() - t0:.0f}s", flush=True)
        bpy.data.objects.remove(ter)
        for o in veg:
            bpy.data.objects.remove(o)
    # far
    bpy.data.objects.remove(near)
    far = build_far(h)
    ftris = tri_count(far)
    if export:
        px.export_glb(far_path, [far])
        px.optimize_glb(far_path)
    ex, ey, ez = h.entry
    rec = {
        "id": hid,
        "name": name,
        "footprint_m": [round(min(mx.x, 20) - max(mn.x, -20), 1), round(min(mx.y, h.road_y) - max(mn.y, -20), 1)],
        "livingLevel": 0,
        "lowestFloor_m": h.lowest_floor,
        "lowestExtent_m": round(mn.z, 2),
        "downhillExtent_m": round(-mn.y, 2),
        "uphillExtent_m": round(mx.y, 2),
        "roadLevel_m": round(T(h.road_y), 2),
        "entry": {"x": round(ex, 2), "y": round(ez, 2), "z": round(-ey, 2)},
        "tris": {"near": ntris, "far": ftris},
        "bounds": {"min": [round(mn.x, 2), round(mn.z, 2), round(-mx.y, 2)], "max": [round(mx.x, 2), round(mx.z, 2), round(-mn.y, 2)]},
        "terrainCuts": [{"x0": round(a, 2), "x1": round(b, 2), "z0": round(-d, 2), "z1": round(-c, 2), "y": round(lv, 2)} for a, b, c, d, lv in h.pads],
        "files": {"near": f"{hid}.glb", "far": f"{hid}_far.glb"},
        "notes": h.notes,
    }
    if export:
        rec["bytes"] = {"near": os.path.getsize(near_path), "far": os.path.getsize(far_path)}
    print(f"[{hid}] far tris {ftris}  done {time.time() - t0:.0f}s", flush=True)
    return rec


def main(argv):
    samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 28
    pos = [a for i, a in enumerate(argv) if not a.startswith("--") and not (i > 0 and argv[i - 1] == "--samples")]
    ids = pos[0].split(",") if pos else list(BUILDERS)
    render = "--render" in argv
    export = "--noexport" not in argv
    man_path = os.path.join(OUT, "manifest.json")
    manifest = []
    if os.path.exists(man_path):
        with open(man_path) as f:
            manifest = json.load(f)
    by = {m["id"]: m for m in manifest}
    for hid in ids:
        rec = run(hid, render, samples, export)
        if export:
            by[hid] = rec
    if export:
        os.makedirs(OUT, exist_ok=True)
        out = [by[k] for k in sorted(by)]
        meta_note = (
            "Hillside houses. Blender authoring: slope falls to -Y (three.js +Z), terrain y = z_blender*tan30 through the origin. "
            "Coordinates below are three.js (x, y up, z = downhill)."
        )
        for r in out:
            r.setdefault("convention", meta_note)
        with open(man_path, "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
