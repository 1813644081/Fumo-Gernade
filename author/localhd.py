from pathlib import Path
import json, sys, os, hashlib, re, struct, collections
from collections import Counter, defaultdict

W = Path(__file__).resolve().parent
R = W.parent
OUT = R / "交付"
REPORT = R / "reports"
F = W / "shared"
SDK = Path(os.environ["HD2_SDK"])
RAW = F / "native"
REPORT.mkdir(exist_ok=True)
AIR = "9ba626afa44a3aa3"
G = "03f31caf3a7d8f4e"
GPK = "1721eee4581a9c54"
OTHER = "fc5b6bff0db90aab"
BUILD = "27243501"
TYS = dict(
    l.split()[:2]
    for l in (SDK / "hashlists/typehash.txt").read_text("utf-8-sig").splitlines()
    if l.strip()
)
TID = {v: k for k, v in TYS.items()}
UNIT = TID["unit"]
PKG = TID["package"]
TEX = TID["texture"]
MAT = TID["material"]
FX = TID["particles"]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def get(p):
    return Path(p).read_text("utf-8-sig")


def load(p):
    return json.loads(get(p))


def put(p, d, indent=1):
    Path(p).write_text(json.dumps(d, ensure_ascii=False, indent=indent), "utf8")


def u(b, i=0):
    return struct.unpack_from("<I", b, i)[0]


def q(b, i=0):
    return struct.unpack_from("<Q", b, i)[0]


def ff(b, i=0):
    return struct.unpack_from("<f", b, i)[0]


def hx(v):
    return "%016x" % v


def pack(h):
    return int(h, 16).to_bytes(8, "little")


def vp(k, t=FX, s="main"):
    return RAW / (k + "." + t + "." + s)


def read(k, t=FX, s="main"):
    return vp(k, t, s).read_bytes()


def parts(k, t):
    return tuple(
        vp(k, t, s).read_bytes() if vp(k, t, s).is_file() else b""
        for s in ("main", "gpu", "stream")
    )


def members(b):
    assert len(b) == 16 + u(b, 8) * 16
    return [(hx(n), hx(t)) for t, n in struct.iter_unpack("<QQ", b[16:])]
