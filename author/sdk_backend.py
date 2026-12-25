from pathlib import Path
import sys, importlib, struct, json, hashlib
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from identity import *
from dolls import *
import os

STAGE = ROOT / "staging"
SOURCE = ROOT / "native"
OUT = ROOT / "build"
ASSETS = ROOT / "compiled"
PATCH = BUNDLE + ".patch_0"
UNIT = "e0a48d0be9a7453f"
MAT = "eac0b497876adedf"
TEX = "cd4238c6a0c69e32"
PKG = "ad9c6d9ed1e5e77a"


def get(name):
    return json.loads((ROOT / name).read_text("utf8"))


def put(name, d):
    (ROOT / name).write_text(json.dumps(d, indent=1, ensure_ascii=False), "utf8")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def init_sdk():
    import bpy

    sys.path.insert(0, str(Path(os.environ["HD2_SDK"]).resolve().parent))
    sdk = importlib.import_module("HD2SDK-CommunityEdition")

    class GameSettings(bpy.types.PropertyGroup):
        ImportMaterials: bpy.props.BoolProperty(default=False)
        SkipMeshImportErrors: bpy.props.BoolProperty(default=False)

    bpy.utils.register_class(GameSettings)
    bpy.types.Scene.Hd2ToolPanelSettings = bpy.props.PointerProperty(type=GameSettings)
    sdk.LoadShaderVariables(str(Path(sdk.AddonPath) / "hashlists/shadervariables.txt"))
    print("BLENDER", bpy.app.version_string, "SDK", sdk.bl_info.get("version"), flush=True)
    assert (
        sdk.UnitID == int(UNIT, 16) and sdk.MaterialID == int(MAT, 16) and sdk.TexID == int(TEX, 16)
    )
    return sdk


def texture_dds(pixels, mips=3):
    assert pixels.dtype == np.uint8 and pixels.shape[2] == 4
    height, width = pixels.shape[:2]
    assert height == width
    hdr = bytearray(148)
    struct.pack_into("<4s7I", hdr, 0, b"DDS ", 124, 0x2100F, height, width, width * 4, 0, mips)
    struct.pack_into("<II4s", hdr, 76, 32, 4, b"DX10")
    struct.pack_into("<I", hdr, 108, 0x401008)
    struct.pack_into("<5I", hdr, 128, 28, 3, 0, 1, 0)
    out = bytearray(hdr)
    for l in range(mips):
        out.extend(pixels.tobytes())
        h, w = pixels.shape[:2]
        pixels = np.rint(pixels.reshape(h // 2, 2, w // 2, 2, 4).mean((1, 3))).astype("u1")
    return bytes(out)


def texpayload(sdk, pixels):
    tex = sdk.StingrayTexture()
    tex.FromDDS(texture_dds(pixels))
    cpu, gpu, stream = [sdk.MemoryStream(IOMode="write") for i in range(3)]
    tex.Serialize(cpu, gpu, stream)
    assert len(cpu.Data) == 340 and not stream.Data
    assert tex.Format == "R8G8B8A8_UNORM"
    return bytes(cpu.Data), bytes(gpu.Data), b""


def matpayload(sdk, info, i):
    key = info["key"]
    ids = maps(key)
    template = BASE_M if i == -1 else TINT_M
    c = (SOURCE / (template + "." + MAT + ".main")).read_bytes()
    m = sdk.StingrayMaterial()
    m.Serialize(sdk.MemoryStream(c))
    assert m.ParentMaterialID == int(PARENT if i == -1 else TINT, 16)
    assert not m.undat2 and struct.unpack_from("<I", c, 0)[0] == 0x122
    fields = {v.ID: v for v in m.ShaderVariables}
    if i == -1:
        assert set(m.TexUnks) == set(ALLMAPS)
        m.TexIDs = [int(ids[ALLMAPS[k]], 16) for k in m.TexUnks]
        assert any(v.name == "UseAo" and v.values == [1.0] for v in fields.values())
    else:
        prop = info["properties"][i]
        assert m.TexUnks == [0xDAB4D0EE] and prop["alpha"] < 1
        m.TexIDs = [int(ids["normal"], 16)]
        # This build reorders the variables, so address them by ID instead of array position.
        override = {
            0xAB58E70D: [prop["alpha"]],
            0x4DEC56F9: [prop["rough"]],
            0x393CF79E: [0.45],
            0xCB577B8F: prop["color"],
            0x3C8B121F: prop["color"],
            0x5AC3E52F: [0.0],
            0x5A341FB6: [1.0],
        }
        for field, vs in override.items():
            v = fields[field]
            assert v.klass + 1 == len(vs)
            v.values = list(vs)
    stream = sdk.MemoryStream(IOMode="write")
    m.Serialize(stream)
    assert len(c) == len(stream.Data)
    return bytes(stream.Data), b"", b""


def stage(name, kind):
    return tuple(
        p.read_bytes() if p.exists() else b""
        for p in [STAGE / (name + "." + kind + "." + q) for q in ("main", "gpu", "stream")]
    )


def build(sdk):
    entries = {}
    for d in DOLLS.values():
        key = d["key"]
        info = get("compiled/" + key + ".json")
        with np.load(ASSETS / (key + "_tex.npz")) as atlas:
            for role, uid in maps(key).items():
                entries[uid, TEX] = texpayload(sdk, atlas[role])
        for i in [-1] + info["glass"]:
            entries[material(key, i), MAT] = matpayload(sdk, info, i)
    links = get("links.json")
    assert set(entries) == set(map(tuple, links["new_entries"]))
    for item in get("mounts.json"):
        k = item["unit"]
        entries[k, UNIT] = stage(k, UNIT)
    for k in links["packages"]:
        entries[k, PKG] = stage(k, PKG)
    assert len(entries) == 164
    toc = sdk.StreamToc()
    toc.magic = 0xF0000011
    ct = gt = 0
    inventory = {}
    for (key, kind), payload in sorted(entries.items(), key=lambda x: (x[0][1], x[0][0])):
        assert payload[0]
        e = sdk.TocEntry()
        e.FileID = int(key, 16)
        e.TypeID = int(kind, 16)
        e.SetData(*payload)
        e.Unknown1 = ct
        e.Unknown2 = gt
        e.Unknown3 = 16
        e.Unknown4 = 64
        toc.AddEntry(e, ReloadUI=False)
        ct += (len(payload[0]) + 255) // 256 * 256
        gt += (len(payload[1]) + 255) // 256 * 256
        inventory[key + "." + kind] = dict(
            lengths=list(map(len, payload)), hashes=list(map(sha, payload))
        )
    struct.pack_into("<QQ", toc.unk4Data, 16, ct, gt)
    (OUT / "sdk").mkdir(exist_ok=True, parents=True)
    toc.ToFile(str(OUT / "sdk" / PATCH))
    put("inventory.json", inventory)
    print("SERIALIZED", len(entries), ct, gt, flush=True)


if __name__ == "__main__":
    build(init_sdk())
