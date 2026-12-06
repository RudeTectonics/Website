"""Convert Cycles EXR passes to .npy (float32, HxWxC, top row first). Run with Blender's Python.

    python exr2npy.py a.exr [b.exr ...]      -> a.npy, b.npy next to them
"""
import sys
import bpy  # noqa: F401
import numpy as np

for path in [p for p in sys.argv[1:] if p.endswith(".exr")]:
    im = bpy.data.images.load(path)
    w, h = im.size
    px = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)[::-1, :, :3].copy()  # Blender stores bottom row first
    np.save(path[:-4] + ".npy", px)
    print("[exr2npy]", path, px.shape)
