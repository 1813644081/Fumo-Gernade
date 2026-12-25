"""G-142 visual overrides. Keep gameplay-linked particle spawn and integration instructions byte-identical."""

from ids import *
from inspectfx import systems, matid, sp, jet, jet_lod, puff, up, expl, variables, textures
import numpy as np

PFX = (sp, jet, jet_lod, puff)
LAYER = {
    sp: ["head"] * 4 + ["bead"],
    jet: ["off", "head", "bead", "off", "off", "off", "off"],
    jet_lod: ["off", "head", "bead", "off", "off", "off", "off"],
    puff: ["original", "original", "off", "bead", "off", "bead"],
}


def iwrite(x, p, v):
    struct.pack_into("<I", x, p, v)


def fwrite(x, p, *v):
    struct.pack_into("<%df" % len(v), x, p, *v)


def vcurve(x, offset, scale):
    # Two equal scale curves keep the original emitter's deterministic seed and diameter distribution.
    assert u(x, offset) == 4 and u(x, offset + 16) == 20
    for p in [offset + 20, offset + 100]:
        fwrite(x, p, 0.0, 0.045, 0.82, 0.955, 1.0, *([10000.0] * 5))
        fwrite(
            x,
            p + 40,
            *[scale * r for r in (0.80, 1.0, 1.0, 0.91, 0.09, 0.09, 0.09, 0.09, 0.09, 0.09)],
        )
    assert u(x, offset + 184) == 3


def render(x):
    return x[u(x, 252) :]


def block(x, r):
    a = bytearray(x[: u(x, 252)])
    a.extend(r)
    iwrite(a, 256, len(a))
    assert x[:256] == a[:256] and x[260 : u(x, 252)] == a[260 : u(x, 252)]
    return bytes(a)


def globe(x, k, i, small):
    # Two stock, non-stretched mesh renderers. Use the native register layout matching each simulator.
    compact = k in (jet, jet_lod) and i == 2
    tk, ix = ("3924d3be49a88c19", 16) if compact else ("f4525e2e6b54b20a", 4)
    source = systems(read(tk))[ix]
    r = bytearray(render(source))
    a = 32 if compact else 48
    life, size, spin = a + 4, a + 8, a + 12
    assert len(r) == 996 and u(r) == 2 and struct.unpack_from("<4I", r, 232) == (40, 5, 248, 992)
    assert u(x, 4) >= a // 16 + 4
    assert list(struct.unpack_from("<%dI" % (a // 16 + 4), x, 12)) == [16] * (a // 16) + [4] * 4
    assert all(
        struct.pack("<II", op, rg) in x[264 : u(x, 240)]
        for op, rg in ((0, a), (1, life), (1, size), (1, spin))
    )
    assert struct.unpack_from("<5I", r, 252) == (4, size, a, life, 20)
    assert struct.unpack_from("<4I", r, 436) == (3, 5, a, life)
    assert struct.unpack_from("<8I", r, 964) == (6, spin, 28, 0, 17, a, life, 32)
    assert (
        matid(x)
        == {
            sp: ["8cff9d11bdf20744"] * 4 + ["10d4e221eb27bfeb"],
            jet: [None, "e296f6c711ac2104", "578dddf2165eac54"],
            jet_lod: [None, "e296f6c711ac2104", "578dddf2165eac54"],
            puff: [None, None, None, "b15815b38797fe7d", None, "57911b5f336d7791"],
        }[k][i]
    )
    model = ORBAUX if small else ORB
    shape = SPHERES[model][1]
    struct.pack_into("<QIIQ", r, 4, int(model, 16), int(shape, 16), 0, int(ORBMAT, 16))
    if not small:
        assert (k == sp and i < 4) or (k in (jet, jet_lod) and i == 1)
        # Slightly wider outline, nearly unchanged white-core diameter at gameplay scale.
        scale = 1.23 if k == sp else 0.89
    elif compact:
        scale = 0.145
    elif k == sp:
        scale = 1.12
    elif k == puff and i == 3:
        scale = 3.8
    elif k == puff and i == 5:
        scale = 0.8
    else:
        raise AssertionError((k, i))
    vcurve(r, 252, scale)
    return block(x, r)


def replace(k):
    b = read(k)
    old = systems(b)
    new = []
    empty = systems(read(jet_lod))[0]
    assert len(empty) == 264 and u(empty) == 0 and u(empty, 80) == 0xFFFFFFFF and u(empty, 248) == 0
    report = []
    assert len(old) == len(LAYER[k]) and u(b, 20) == 0
    for i, (x, kind) in enumerate(zip(old, LAYER[k])):
        if kind in ("head", "bead"):
            z = globe(x, k, i, kind == "bead")
        elif kind == "off":
            z = empty if u(x) else x
        elif kind == "original":
            z = x
        else:
            raise AssertionError()
        assert u(z, 256) == len(z)
        new.append(z)
        report.append(
            dict(
                index=i,
                usage=kind,
                old_bytes=len(x),
                bytes=len(z),
                sim_unchanged=x[:256] == z[:256] and x[260 : u(x, 252)] == z[260 : u(z, 252)],
                renderer=u(render(z)) if u(z, 248) else None,
            )
        )
    c = b[:80] + b"".join(new)
    assert systems(c) == new and len(c) % 4 == 0
    for bad in (
        ORBSPRITE,
        ORBSTEX,
        SPR_TMPL,
        "57911b5f336d7791",
        "8cff9d11bdf20744",
        "e296f6c711ac2104",
        "10d4e221eb27bfeb",
        "ba266588980b7126",
        SOURCE_MESH,
        "b15815b38797fe7d",
    ):
        assert pack(bad) not in c
    stage(k, FX, c)
    return report


def customize(src, out, replace_tex, replace_values):
    c = bytearray(read(src, MAT))
    assert q(c, 16) == 0 and u(c, 0) == 0x122
    t = textures(c)
    v = variables(c)
    for slot, ref in replace_tex.items():
        assert slot in t
        addr = 136 + 4 * len(t) + 8 * list(t).index(slot)
        assert hx(q(c, addr)) == t[slot]
        c[addr : addr + 8] = pack(ref)
    for n, vals in replace_values.items():
        z = v[n]
        f = vals if isinstance(vals, list) else [vals]
        assert len(f) == z["klass"] + 1
        fwrite(c, z["pos"], *f)
    stage(out, MAT, c)
    return dict(
        template=src,
        parent=hx(q(c, 24)),
        textures=textures(c),
        values={k: r["values"] for k, r in variables(c).items()},
    )


def run():
    report = {k: replace(k) for k in PFX}
    mats = {
        PLMAT: customize(
            CLOTH_TMPL,
            PLMAT,
            {"Mra": PLTEX["pbr"], "Albedo": PLTEX["color"], "caed6cd6": PLTEX["normal"]},
            {},
        ),
        ORBMAT: customize(
            LENS_TMPL,
            ORBMAT,
            {
                "BaseColorMetalMap": ORBTEX,
                "EmissiveFStop10IntensityMap": ORBLIGHT,
                "NormalXyAoRoughMap": ORBNAR,
            },
            {
                "TemporaryEmissiveRemapRange": EMISSION_RANGE,
                "EmissiveEnabledMask": 65535.0,
                "BitmaskToggleEnabled": 0.0,
                "UseWorldSpaceCoords": 0.0,
                "DirtGlobalAmount": 0.0,
                "WeatheringMasking": 0.0,
                "WeatheringCoverage": 0.0,
            },
        ),
    }
    put(REPORT / "visual_changes.json", dict(emitters=report, materials=mats, kept=[up, expl]))
    print({k: [z["usage"] for z in v] for k, v in report.items()})


if __name__ == "__main__":
    run()
