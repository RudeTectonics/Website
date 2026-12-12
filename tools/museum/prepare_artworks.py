"""
The owner's artworks for the Art gallery: each photograph is kept whole (no crop, no resize of the full image, no
retouching). Colour is converted from its embedded profile (the phone's Display P3) to sRGB, because WebGL ignores
colour profiles; without it the reds and yellows would shift on the walls. Metadata is dropped.

    python3 prepare_artworks.py OUT_DIR IMAGE...      (in hanging order)

Writes work_NN.jpg (full size, quality 92) and work_NN_s.jpg (1024 px on the long side, for the walls), and prints
each file's size and proportions for art/owner/works.json.
"""
import io
import json
import os
import sys

from PIL import Image, ImageCms, ImageOps

out, files = sys.argv[1], sys.argv[2:]
os.makedirs(out, exist_ok=True)
srgb = ImageCms.createProfile("sRGB")
rows = []
for i, f in enumerate(files, 1):
    im = ImageOps.exif_transpose(Image.open(f))
    icc = im.info.get("icc_profile")
    im = im.convert("RGB")
    if icc:
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        im = ImageCms.profileToProfile(im, src, srgb, renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC, outputMode="RGB")
    name = f"work_{i:02d}"
    im.save(os.path.join(out, name + ".jpg"), quality=92, optimize=True, progressive=True, subsampling=0)
    s = 1024 / max(im.size)
    im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS).save(
        os.path.join(out, name + "_s.jpg"), quality=88, optimize=True, progressive=True)
    rows.append({"id": name, "w": im.width, "h": im.height, "aspect": round(im.width / im.height, 4),
                 "kb": os.path.getsize(os.path.join(out, name + ".jpg")) // 1024})
print(json.dumps(rows, indent=1))
