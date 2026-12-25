from ids import *
import numpy as np, io, subprocess
from PIL import Image
from sdk_backend import texture_dds

cache = W / "dds"
cache.mkdir(exist_ok=True)
src = cache / "raw"
src.mkdir(exist_ok=True)


def compress(label, uid, pix, mips, bc):
    dds = texture_dds(pix, mips)
    p = src / (label + ".dds")
    p.write_bytes(dds)
    if bc:
        cmd = [
            str(SDK / "deps/texconv.exe"),
            "-nologo",
            "-y",
            "-sepalpha",
            "-dx10",
            "-m",
            str(mips),
            "-f",
            "BC7_UNORM",
            "-aw",
            "16" if label == "color" else "1",
            "-o",
            str(cache),
            str(p),
        ]
        proc = subprocess.run(cmd, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode:
            raise RuntimeError([proc.returncode, proc.stdout[:700], proc.stderr[:700]])
        dds = (cache / p.name).read_bytes()
    (cache / (uid + ".dds")).write_bytes(dds)
    assert dds[:4] == b"DDS " and u(dds, 28) == mips and u(dds, 128) == (98 if bc else 28)
    w = u(dds, 12)
    assert u(dds, 16) == w == len(pix)
    assert len(dds) == 148 + (1 if bc else 4) * sum((w >> i) ** 2 for i in range(mips))
    a = np.array(Image.open(io.BytesIO(dds)).convert("RGBA"))
    err = np.abs(a.astype("i2") - pix)
    print(label, (w, mips), len(dds), np.round(err.mean((0, 1)), 3), err.max())
    assert err.mean() < 3 and err[:, :, :3].mean() < 4
    return dict(
        id=uid,
        name=label,
        side=w,
        mips=mips,
        dxgi=u(dds, 128),
        dds_sha256=sha(dds),
        length=len(dds),
        mae=err.mean((0, 1)).round(4).tolist(),
    )


if __name__ == "__main__":
    fabric = np.load(W / "compiled/plush_tex.npz")
    ball = np.load(W / "compiled/orb_tex.npz")
    jobs = [
        (key, uid, fabric[key], {"color": 7, "normal": 6, "pbr": 5}[key], True)
        for key, uid in PLTEX.items()
    ] + [
        (name, k, ball[name], n, False)
        for name, k, n in [("nar", ORBNAR, 3), ("surface", ORBTEX, 3), ("light", ORBLIGHT, 3)]
    ]
    put(REPORT / "textures.json", [compress(*rec) for rec in jobs])
