"""Geometry-only comparison, cameras fixed by the unmodified source. Never uses stock geometry for the bounds."""

from model_sampling import *
from PIL import Image

QA = ROOT / "quality"
QA.mkdir(exist_ok=True)


def srgb(rgb):
    return np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.maximum(0, rgb) ** (1 / 2.4) - 0.055)


def linear(rgb):
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def read_data(k):
    return json.loads((RAW / (k + ".json")).read_text("utf8"))


def pict(a, view, data, raw=False, ao=None, lit=True):
    ids = a["mat"][view["tri"]] if raw else a["mat"][view["vid"][:, 0]]
    palette = np.array([m["base"][:3] for m in data["materials"]], np.float32)
    rgb = palette[ids]
    if "color" in a:
        gradient = interp(a["color"], view)
        has = gradient.max(1) > 0
        rgb[has] = gradient[has]
    if lit:
        n = interp(a["n"], view)
        n /= np.maximum(1e-8, np.linalg.norm(n, axis=1, keepdims=True))
        shade = (
            0.65
            + 0.38 * np.maximum(0, n @ np.array([-0.42, -0.62, 0.66], np.float32))
            + 0.08 * n[:, 2]
        )
        if ao is not None:
            shade *= 0.64 + 0.36 * interp(ao, view)
        rgb = rgb * shade[:, None]
    im = np.full((*view["mask"].shape, 3), np.uint8(118), np.uint8)
    im[view["mask"]] = np.rint(np.clip(srgb(rgb), 0, 1) * 255).astype("u1")
    return im


def compare(k, samples=640, make_pic=False, azs=(0, 58, 146, 248), levels=(0,)):
    raw = load_np(RAW / (k + ".npz"))
    data = read_data(k)
    out = []
    strip = []
    for az in azs:
        aa = raster(raw["v"], raw["f"], res=samples, az=az)
        a = aa["mask"]
        ref = pict(raw, aa, data, True, lit=False)
        if make_pic:
            strip.append(pict(raw, aa, data, True))
        for lev in levels:
            actual = load_np(LOD / (k + "_" + str(lev) + ".npz"))
            assert np.array_equal(actual["v"], raw["v"][actual["src"]])
            bb = raster(actual["v"], actual["f"], res=samples, az=az, frame=aa["frame"])
            b = bb["mask"]
            v = a | b
            diff = np.max(
                abs(ref.astype("i2") - pict(actual, bb, data, False, lit=False).astype("i2")),
                axis=2,
            )
            dm = dict(
                az=az,
                lod=lev,
                silhouette_iou=float((a & b).sum() / v.sum()),
                color_match=float((diff[v] < 24).mean()),
                reference_area=int(a.sum()),
                reduced_area=int(b.sum()),
            )
            out.append(dm)
            if make_pic:
                strip.append(
                    pict(
                        actual,
                        bb,
                        data,
                        False,
                        np.load(AO / (k + ".npy"))
                        if lev == 0 and (AO / (k + ".npy")).exists()
                        else None,
                    )
                )
    if make_pic:
        panel = np.vstack(
            [
                np.hstack(strip[i : i + 1 + len(levels)])
                for i in range(0, len(strip), len(levels) + 1)
            ]
        )
        Image.fromarray(panel).save(QA / (k + "_compare.png"))
    (QA / (k + ".json")).write_text(json.dumps(out, indent=1), "utf8")
    print(
        "MATCH",
        k,
        [
            (r["az"], r["lod"], round(r["silhouette_iou"], 4), round(r["color_match"], 4))
            for r in out
        ],
        flush=True,
    )


if __name__ == "__main__":
    for d in choose(sys.argv[1:]):
        compare(d["key"], 480, True, (0, 100), (0, 2))
