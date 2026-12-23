"""
Denoise a float RGB image with Intel Open Image Denoise, through the library that ships inside the bpy wheel
(no extra install). Used by bake4.py for the baked light maps.

    from oidn_bpy import denoise
    out = denoise(rgb_float32_HxWx3, albedo=None, normal=None, hdr=True)
"""
import ctypes
import glob
import os

import numpy as np

_lib = None


def _load():
    global _lib
    if _lib is None:
        import bpy  # noqa: F401  (the wheel's libraries)
        # the wheel keeps its shared libraries in site-packages/bpy/lib; bpy.__file__ lies deeper (bpy/5.x/scripts/...)
        d = os.path.dirname(bpy.__file__)
        while d != os.path.dirname(d) and not os.path.isdir(os.path.join(d, "lib")):
            d = os.path.dirname(d)
        d = os.path.join(d, "lib")
        for dep in ("libtbb.so.12", "libtbbmalloc.so.2"):
            p = os.path.join(d, dep)
            if os.path.exists(p):
                ctypes.CDLL(p, mode=ctypes.RTLD_GLOBAL)
        cands = sorted(glob.glob(os.path.join(d, "libOpenImageDenoise.so*")))
        _lib = ctypes.CDLL(cands[0], mode=ctypes.RTLD_GLOBAL)
        L = _lib
        L.oidnNewDevice.restype = ctypes.c_void_p
        L.oidnNewDevice.argtypes = [ctypes.c_int]
        L.oidnCommitDevice.argtypes = [ctypes.c_void_p]
        L.oidnNewFilter.restype = ctypes.c_void_p
        L.oidnNewFilter.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        L.oidnSetSharedFilterImage.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int,
                                               ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t]
        L.oidnSetFilterBool.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_bool]
        L.oidnCommitFilter.argtypes = [ctypes.c_void_p]
        L.oidnExecuteFilter.argtypes = [ctypes.c_void_p]
        L.oidnGetDeviceError.restype = ctypes.c_int
        L.oidnGetDeviceError.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_char_p)]
        L.oidnReleaseFilter.argtypes = [ctypes.c_void_p]
        L.oidnReleaseDevice.argtypes = [ctypes.c_void_p]
    return _lib


FLOAT3 = 0x3 + 0x0  # OIDN_FORMAT_FLOAT3 = 3


def denoise(rgb, albedo=None, normal=None, hdr=True):
    L = _load()
    h, w, _ = rgb.shape
    src = np.ascontiguousarray(rgb, dtype=np.float32)
    out = np.zeros_like(src)
    dev = L.oidnNewDevice(1)               # the CPU device: the images are in host memory (a CUDA device cannot read them)
    L.oidnCommitDevice(dev)
    f = L.oidnNewFilter(dev, b"RT")
    keep = [src, out]
    L.oidnSetSharedFilterImage(f, b"color", src.ctypes.data, 3, w, h, 0, 0, 0)
    if albedo is not None:
        a = np.ascontiguousarray(albedo, dtype=np.float32); keep.append(a)
        L.oidnSetSharedFilterImage(f, b"albedo", a.ctypes.data, 3, w, h, 0, 0, 0)
    if normal is not None:
        n = np.ascontiguousarray(normal, dtype=np.float32); keep.append(n)
        L.oidnSetSharedFilterImage(f, b"normal", n.ctypes.data, 3, w, h, 0, 0, 0)
    L.oidnSetSharedFilterImage(f, b"output", out.ctypes.data, 3, w, h, 0, 0, 0)
    L.oidnSetFilterBool(f, b"hdr", bool(hdr))
    L.oidnCommitFilter(f)
    L.oidnExecuteFilter(f)
    msg = ctypes.c_char_p()
    err = L.oidnGetDeviceError(dev, ctypes.byref(msg))
    L.oidnReleaseFilter(f)
    L.oidnReleaseDevice(dev)
    if err:
        raise RuntimeError(f"oidn error {err}: {msg.value}")
    return out
