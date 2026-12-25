import os
import ctypes as C, numpy as np, sys, json, math, time
from dolls import *

RAW = ROOT / "raw"
LOD = ROOT / "lod"
AO = ROOT / "visibility"
AO.mkdir(exist_ok=True)
lib = C.CDLL(os.environ["SAMPLER_DLL"])
ptr = C.c_void_p
I = C.c_int
av = lib.eval_ao
av.restype = None
av.argtypes = [ptr, ptr, I, ptr, I, I, I, ptr]
rv = lib.eval_view
rv.restype = None
rv.argtypes = [ptr, I, ptr, I, I, ptr, ptr, I]


def ambient(v, n, f, side=704, samples=96):
    v = np.ascontiguousarray(v, "f4")
    n = np.ascontiguousarray(n, "f4")
    f = np.ascontiguousarray(f, "i4")
    assert f.max() < len(v) and f.min() >= 0
    ao = np.zeros(len(v), np.float32)
    av(v.ctypes.data, n.ctypes.data, len(v), f.ctypes.data, len(f), side, samples, ao.ctypes.data)
    assert np.isfinite(ao).all() and ao.min() >= -0.00001 and ao.max() < 1.00001
    return ao


def raster(v, f, res=600, az=0, el=6, frame=None, cull=True):
    a = math.radians(az)
    b = math.radians(el)
    forward = np.array(
        [math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)], np.float32
    )
    right = np.array([math.cos(a), math.sin(a), 0], np.float32)
    up = np.cross(forward, right)
    rot = np.stack([right, -up, forward], axis=1)
    pp = np.ascontiguousarray(v, np.float32) @ rot
    if frame is None:
        lo = pp[:, :2].min(0)
        hi = pp[:, :2].max(0)
        center = (lo + hi) * 0.5
        frame = (center, float((hi - lo).max()) * 1.07)
    pp[:, :2] = (pp[:, :2] - frame[0]) * (res / frame[1]) + (res - 1) * 0.5
    f = np.ascontiguousarray(f, "i4")
    assert f.max() < len(v) and f.min() >= 0
    dep = np.zeros((res, res), "f4")
    info = np.empty((res, res, 3), "f4")
    rv(
        pp.ctypes.data,
        len(f),
        f.ctypes.data,
        res,
        res,
        dep.ctypes.data,
        info.ctypes.data,
        int(cull),
    )
    index = info.view("i4")[:, :, 0]
    mask = index >= 0
    ij = index[mask]
    abc = info[mask].copy()
    abc[:, 0] = 1.0 - abc[:, 1] - abc[:, 2]
    return dict(mask=mask, tri=ij, abc=abc, vid=f[ij], frame=frame, depth=dep, rot=rot)


def interp(x, view):
    vv = x[view["vid"]]
    if vv.ndim == 2:
        return (view["abc"] * vv).sum(1)
    return np.einsum("ij,ijk->ik", view["abc"], vv)


def load_np(path):
    with np.load(path) as a:
        return dict(a)


def vis(d):
    key = d["key"]
    m = load_np(LOD / (key + "_0.npz"))
    t = time.monotonic()
    h = ambient(m["v"], m["n"], m["f"])
    # Smooth only irradiance within connected faces, never vertex positions.
    f = m["f"].astype(int)
    total = np.bincount(f.ravel(), minlength=len(h))
    for _ in range(2):
        h = 0.58 * h + 0.42 * np.bincount(
            f.ravel(), weights=h[f].mean(1).repeat(3), minlength=len(h)
        ) / np.maximum(1, total)
    np.save(AO / (key + ".npy"), h.astype("f4"))
    print(
        "VIS",
        key,
        np.round(np.percentile(h, [10, 50, 90]), 2),
        round(time.monotonic() - t, 1),
        flush=True,
    )


if __name__ == "__main__":
    for d in choose(sys.argv[1:]):
        vis(d)
