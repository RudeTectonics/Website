"""
Render the camera-C stage stills of sequence C (Cycles, 2304x1296 = 1.2x overscan of the film frame).

    python render_tower.py -- <stage> [--samples N] [--pct P] [--out DIR]

stages:
    clay      white clay massing, warm low key from the left (the desk lamp's side), transparent background
    material  real materials under a neutral overcast light, transparent background ("material study")
    dusk_off  dusk render with the HDRI sky, interiors dark
    dusk_on   dusk render with lit interiors, street lamps and warm light lines
    masks     data pass (Raw view): R = height of the surface / 220 m, G = hero tower, B = 1 - exp(-depth/900);
              alpha = geometry coverage
    all       everything above

Outputs 16-bit PNG (AgX view transform, display-referred) into $PX_CINE_TMP/stages/.
"""
from __future__ import annotations

import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402

import cine_common as cc  # noqa: E402
import tower_scene as ts  # noqa: E402

# HDRI rotation: puts the low sun ~5 degrees beyond the left frame edge (warm side, like the desk lamp)
HDRI_ROT = -149.5  # sun azimuth = -36 - rot (deg, from +X); view azimuth is ~80 deg
DUSK_EXPOSURE = 0.0


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = dict(stage=a[0] if a else "all", samples=None, pct=100, out=os.path.join(cc.TMP, "stages"))
    i = 1
    while i < len(a):
        if a[i] == "--samples":
            out["samples"] = int(a[i + 1]); i += 2
        elif a[i] == "--pct":
            out["pct"] = int(a[i + 1]); i += 2
        elif a[i] == "--out":
            out["out"] = a[i + 1]; i += 2
        else:
            i += 1
    return out


def png_out(path, data=False):
    sc = bpy.context.scene
    ims = sc.render.image_settings
    if hasattr(ims, "media_type"):
        ims.media_type = "IMAGE"
    ims.file_format = "PNG"
    ims.color_mode = "RGBA"
    ims.color_depth = "16"
    if data:
        sc.view_settings.view_transform = "Raw"
    else:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Base Contrast" if "AgX - Base Contrast" in [l.name for l in bpy.types.ColorManagedViewSettings.bl_rna.properties["look"].enum_items] else "None"
    sc.render.filepath = path


def mask_materials():
    """Replace every material with an emission of (height/220, hero, depth term)."""
    for m in bpy.data.materials:
        n = ts.N(m)
        geo = n("ShaderNodeNewGeometry")
        sep = n("ShaderNodeSeparateXYZ")
        n.link(geo.outputs["Position"], sep.inputs[0])
        hz = n.math("DIVIDE", (sep, "Z"), 220.0)
        at = n("ShaderNodeAttribute", _attribute_type="OBJECT", _attribute_name="px_hero")
        cam = n("ShaderNodeCameraData")
        dz = n.math("SUBTRACT", 1.0, n.math("EXPONENT", n.math("DIVIDE", (cam, "View Z Depth"), -900.0)))
        comb = n("ShaderNodeCombineColor")
        n.link(hz, comb.inputs[0])
        n.link(at.outputs["Fac"], comb.inputs[1])
        n.link(dz, comb.inputs[2])
        e = n("ShaderNodeEmission", Strength=1.0)
        n.link(comb.outputs[0], e.inputs["Color"])
        o = n("ShaderNodeOutputMaterial")
        n.link(e, o.inputs["Surface"])


def render_stage(stage, o):
    t0 = time.time()
    ts.build(with_context=True)
    ts.camera_c()
    sc = bpy.context.scene
    sc.render.resolution_percentage = o["pct"]
    if stage == "clay":
        ts.make_materials("clay")
        ts.world_flat((0.62, 0.60, 0.57), 0.55)
        # warm key from the left, low, like the desk lamp; soft
        ts.sun(160.0, 24.0, 3.2, color=(1.0, 0.86, 0.70), angle_deg=6.0)
        ts.render_settings(samples=o["samples"] or 96, transparent=True)
        for name in ("water", "land", "quay", "lamps"):
            ob = bpy.data.objects.get(name)
            if ob:
                ob.hide_render = True
        for ob in list(bpy.data.objects):
            if ob.name.startswith(("low_", "mid_")):
                ob.hide_render = True
        png_out(os.path.join(o["out"], "clay.png"))
    elif stage == "material":
        ts.make_materials("material", interior=False)
        ts.world_hdri(104.5, 0.8)  # sun behind the camera, from the left: even light on the materials
        ts.render_settings(samples=o["samples"] or 128, transparent=True)
        for name in ("water", "land", "quay", "lamps"):
            ob = bpy.data.objects.get(name)
            if ob:
                ob.hide_render = True
        for ob in list(bpy.data.objects):
            if ob.name.startswith(("low_", "mid_")):
                ob.hide_render = True
        png_out(os.path.join(o["out"], "material.png"))
        sc.view_settings.exposure = -0.3
    elif stage in ("dusk_off", "dusk_on"):
        ts.make_materials("dusk", interior=(stage == "dusk_on"))
        ts.world_hdri(HDRI_ROT, 0.32)
        ts.render_settings(samples=o["samples"] or 160, transparent=False)
        png_out(os.path.join(o["out"], f"{stage}.png"))
        sc.view_settings.exposure = DUSK_EXPOSURE
    elif stage == "masks":
        ts.make_materials("clay")
        mask_materials()
        ts.world_flat((0, 0, 0), 0.0)
        ts.render_settings(samples=o["samples"] or 16, transparent=True)
        sc.cycles.use_denoising = False
        sc.cycles.use_adaptive_sampling = False
        sc.cycles.max_bounces = 0
        png_out(os.path.join(o["out"], "masks.png"), data=True)
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t0
    print(f"STAGE {stage} done in {dt:.1f}s -> {sc.render.filepath}")
    with open(os.path.join(o["out"], "render_times.txt"), "a") as f:
        f.write(f"{stage}\t{sc.render.resolution_x}x{sc.render.resolution_y}@{o['pct']}%\t{sc.cycles.samples} spp\t{dt:.1f}s\n")


if __name__ == "__main__":
    o = args()
    os.makedirs(o["out"], exist_ok=True)
    stages = ["masks", "clay", "material", "dusk_off", "dusk_on"] if o["stage"] == "all" else o["stage"].split(",")
    for s in stages:
        render_stage(s, o)
