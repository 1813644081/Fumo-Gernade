"""Orthographic studio views made from the decoded HD2 buffers and actual material properties."""

from readback import *
from model_sampling import raster, interp
from compare import srgb
from PIL import Image, ImageDraw, ImageFont
import math, sys

RENDER = ROOT / "review"
RENDER.mkdir(exist_ok=True)
from presentation_data import DELIVERY
from ship_view import angles

DEST = DELIVERY
DEST.mkdir(exist_ok=True)


def array_unit(a):
    a = np.asarray(a, np.float32)
    return a / np.linalg.norm(a)


def to_linear(rgb):
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def view_light(rgb, metal, rough, ao, normal, rot, material=None):
    n = normalized(normal) @ rot
    n[:, 1] *= -1.0
    lit = array_unit([-0.50, 0.46, 0.78])
    hair = array_unit([0.72, 0.48, -0.55])
    flood = array_unit([0.6, 0.10, 0.6])
    front = np.clip(n[:, 2:3], 0, 1)
    K = np.clip((n @ lit[:, None] + 0.20) / 1.20, 0, 1)
    K2 = np.clip((n @ flood[:, None] + 0.10) / 1.1, 0, 1)
    rim = np.clip(n @ hair[:, None], 0, 1)
    sky = np.clip(n[:, 1:2] * 0.50 + 0.50, 0, 1)
    env = 0.38 + 0.16 * sky
    diffuse = (
        env * np.array([0.91, 0.98, 1.08])
        + K * np.array([0.555, 0.530, 0.49])
        + K2 * np.array([0.126, 0.122, 0.131])
        + rim * 0.35
    )
    H = array_unit(lit + np.array([0.0, 0.0, 1.0]))
    shine = np.clip(n @ H[:, None], 0, 1) ** (10 + 40 * (1.0 - rough))
    fresnel = (1.0 - front) ** 3
    shade = rgb * diffuse * (0.92 + 0.08 * (1 - metal))
    # A soft fabric response on covered surfaces, with a separate small specular lobe for metal trims.
    shade += (0.009 + 0.04 * (1 - rough) ** 2 + 0.16 * metal) * shine * (0.20 + 0.8 * np.sqrt(rgb))
    shade += (0.030 + 0.024 * sky) * (fresnel + rim**2 * 0.65) * np.sqrt(rgb)
    shade *= np.clip(ao, 0, 1) ** 1.45
    return np.clip(shade, 0, 1)


def render(entries, d, sz=600, az=-8, el=7, lod=0, oversample=2, scene_width=None):
    ob = main_mesh(entries, d, lod)
    v, n, uv, f, matids, group = [ob[k] for k in ("v", "n", "uv", "f", "matids", "group")]
    size = sz * oversample
    a = math.radians(az)
    b = math.radians(el)
    ray = np.array([math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)], np.float32)
    right = np.array([math.cos(a), math.sin(a), 0], np.float32)
    proj = v @ np.stack([right, -np.cross(ray, right)], axis=1)
    lo = proj.min(0)
    hi = proj.max(0)
    span = float((hi - lo).max())
    if scene_width is not None:
        assert scene_width >= span - 0.0000001
    frame = ((lo + hi) * 0.5, (scene_width if scene_width is not None else span) * 1.048)
    pixels = np.zeros((size, size, 4), np.float32)
    depth = np.full((size, size), -1e8, np.float32)
    for j, mid in enumerate(matids):
        faces = f[group == j]
        if not len(faces):
            continue
        view = raster(v, faces, res=size, az=az, el=el, frame=frame, cull=True)
        mask = view["mask"]
        if not np.any(mask):
            continue
        visible = depth[mask] < view["depth"][mask]
        xy = interp(uv, view)
        normal = interp(n, view)
        parent, tx, param = surface(entries[mid, MAT][0])
        if parent == PARENT:
            imgs = {ALLMAPS[slot]: texture(entries[q, TEX]) for slot, q in tx.items()}
            rgb = to_linear(bilerp(imgs["color"], xy)[:, :3])
            pbr = bilerp(imgs["pbr"], xy)
            metal = pbr[:, 0:1]
            rough = pbr[:, 1:2]
            ao = pbr[:, 2:3]
            opacity = 1.0
        else:
            assert parent == TINT
            rgb = param[0xCB577B8F][None, :]
            metal = 0.0
            rough = param[0x4DEC56F9][0]
            ao = 1.0
            opacity = float(param[0xAB58E70D][0])
        lit = view_light(rgb, metal, rough, ao, normal, view["rot"])
        prev = pixels[mask]
        a0 = prev[:, 3:4]
        a1 = opacity * visible.astype("f4")[:, None]
        outalpha = a1 + a0 * (1 - a1)
        newcolor = (lit * a1 + prev[:, :3] * a0 * (1 - a1)) / np.maximum(0.001, outalpha)
        pixels[mask] = np.column_stack([newcolor, outalpha])
        depth[mask] = np.maximum(depth[mask], view["depth"][mask])
    if oversample > 1:
        pixels[:, :, :3] *= pixels[:, :, 3:4]
        pixels = pixels.reshape(sz, oversample, sz, oversample, 4).mean((1, 3))
        pixels[:, :, :3] /= np.maximum(1.0e-6, pixels[:, :, 3:4])
    pixels[:, :, :3] = srgb(pixels[:, :, :3])
    return np.rint(np.clip(pixels, 0, 1) * 255).astype("u1")


def flatten(rgba, bg=(49, 57, 69)):
    mat = rgba[:, :, 3:4].astype(float) / 255.0
    return np.rint(mat * rgba[:, :, :3] + (1 - mat) * np.asarray(bg)).astype("u1")


def singles(entries, dolls):
    for d in dolls:
        az, el = angles(d["code"])
        rgba = render(entries, d, sz=560, az=az, el=el, oversample=2)
        Image.fromarray(rgba).save(RENDER / (d["key"] + ".png"))
        print("VIEW", d["doll"], flush=True)


def montage():
    out = np.zeros((5 * 300, 5 * 300, 3), "u1")
    for i, d in enumerate(DOLLS.values()):
        im = Image.open(RENDER / (d["key"] + ".png")).resize((298, 298), Image.Resampling.LANCZOS)
        x = i % 5 * 300
        y = i // 5 * 300
        out[y : y + 298, x : x + 298] = flatten(np.asarray(im))
    Image.fromarray(out).save(RENDER / "overview.png")


if __name__ == "__main__":
    singles(read_content(blobs()), choose(sys.argv[1:]))
    if len(sys.argv) == 1:
        montage()
