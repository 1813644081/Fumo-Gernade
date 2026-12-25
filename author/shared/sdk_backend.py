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
