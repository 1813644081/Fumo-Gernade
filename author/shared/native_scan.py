"""Extract only the native templates used by this project. All generated data stays in the ignored author directory."""

from pathlib import Path
import collections, json, hashlib, os, re, struct, sys
from archive_reader import Reader

ROOT = Path(__file__).resolve().parent
NATIVE = ROOT / "native"
BASE = ROOT
NATIVE.mkdir(exist_ok=True)
UNIT = "e0a48d0be9a7453f"
MAT = "eac0b497876adedf"
PKG = "ad9c6d9ed1e5e77a"
TEX = "cd4238c6a0c69e32"
FX = "a8193123526fad64"


def dump(name, obj):
    (ROOT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1), "utf8")


def get(name):
    return json.loads((ROOT / name).read_text("utf8"))


def hx(x):
    return f"{x:016x}"


def num(x):
    return int(x, 16)


def native(n, t=UNIT):
    base = n + "." + t + "."
    return tuple(
        p.read_bytes() if p.is_file() else b""
        for p in (NATIVE / (base + i) for i in ("main", "gpu", "stream"))
    )


def ref(data):
    assert len(data) == 16 + 16 * struct.unpack_from("<I", data, 8)[0]
    return [(hx(n), hx(t)) for t, n in struct.iter_unpack("<QQ", data[16:])]


def parse_patch(c, g, s):
    _, nt, nf = struct.unpack_from("<III", c)
    out = {}
    for i in range(nf):
        n, t, oc, os, og, _, _, nc, ns, ng, *_ = struct.unpack_from(
            "<7Q6I", c, 72 + 32 * nt + 80 * i
        )
        assert (n, t) not in out
        out[n, t] = (c[oc : oc + nc], g[og : og + ng], s[os : os + ns])
    return out


def prepare(game):
    from probe_rig import report

    spec = get("recipes/templates.json")
    manifest = game.parents[1] / "appmanifest_553850.acf"
    if manifest.is_file():
        build = re.search(r'"buildid"\s+"(\d+)"', manifest.read_text("utf8"))[1]
        if build != spec["build"]:
            raise ValueError("Unsupported Steam build " + build)
    sources = []
    for name, size in spec["bundles"].items():
        path = game / name
        st = path.stat()
        if st.st_size != size:
            raise ValueError("Check game build for " + name)
        sources.append(
            dict(path=name, selected=str(path), size=size, mtime_ns=st.st_mtime_ns, cache_key=name)
        )
    reader = Reader(sources)
    wanted = set(spec["resources"])
    packages = {}
    index = {}
    rigs = {}
    for archive, _, n, t, rows in reader.tables():
        key = n + "." + t
        index.setdefault(key, []).append(archive)
        if t == PKG and n not in packages:
            packages[n] = ref(reader.read(*rows[0]))
        if key not in wanted:
            continue
        files = tuple(reader.read(*rows[i]) if rows[i][2] else b"" for i in (0, 2, 1))
        checks = [hashlib.sha256(b).hexdigest() for b in files]
        if checks != spec["resources"][key]:
            raise ValueError("Unexpected template " + key)
        for ext, b in zip(("main", "gpu", "stream"), files):
            if b:
                (NATIVE / (key + "." + ext)).write_bytes(b)
        if t == UNIT:
            rigs[n] = report(*files[:2])
        wanted.remove(key)
    if wanted:
        raise ValueError("Missing resource templates " + str(sorted(wanted)))
    dump("native_summary.json", {"build": spec["build"]})
    dump("native_rigs.json", rigs)
    dump("resource_index.json", index)
    dump("package_members.json", packages)
    print("Checked", len(spec["resources"]), "native templates against Steam", spec["build"])


if __name__ == "__main__":
    prepare(Path(sys.argv[1]).resolve())
