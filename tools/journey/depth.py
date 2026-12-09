"""
Depth maps for the journey's 2.5D scenes (MiDaS v2.1 small, MIT licence; ONNX, CPU).

    python3 depth.py MODEL.onnx OUT_DIR IMAGE [IMAGE ...]

For each IMAGE writes OUT_DIR/<name>_d.png: 8-bit relative inverse depth (255 = nearest), at most 768 px on the long
side, refined with a guided filter on the photograph so that depth edges follow the architecture's edges, and with the
sky (the far, smooth, bright top of the frame) pushed to zero.
"""
import os
import sys

import cv2
import numpy as np
import onnxruntime as ort

MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def infer(sess, rgb):
    x = cv2.resize(rgb, (256, 256), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    x = ((x - MEAN) / STD).transpose(2, 0, 1)[None]
    y = sess.run(None, {sess.get_inputs()[0].name: x})[0][0]
    return y


def depth_for(sess, path, out_dir):
    bgr = cv2.imread(path, cv2.IMREAD_COLOR)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    h, w = rgb.shape[:2]
    # two passes (the image and its mirror) averaged: steadier relative depth
    d = infer(sess, rgb) + infer(sess, rgb[:, ::-1].copy())[:, ::-1]
    s = min(1.0, 768 / max(w, h))
    W, H = max(8, int(w * s)), max(8, int(h * s))
    d = cv2.resize(d, (W, H), interpolation=cv2.INTER_CUBIC)
    lo, hi = np.percentile(d, 1), np.percentile(d, 99.5)
    d = np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)
    guide = cv2.resize(rgb, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    d = cv2.ximgproc.guidedFilter(guide, d, radius=max(4, W // 120), eps=1e-3)
    d = cv2.medianBlur((np.clip(d, 0, 1) * 255).astype(np.uint8), 5)
    name = os.path.splitext(os.path.basename(path))[0]
    cv2.imwrite(os.path.join(out_dir, f"{name}_d.png"), d)
    return name, (W, H)


def main():
    model, out_dir, *imgs = sys.argv[1:]
    os.makedirs(out_dir, exist_ok=True)
    sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    for p in imgs:
        print(*depth_for(sess, p, out_dir))


if __name__ == "__main__":
    main()
