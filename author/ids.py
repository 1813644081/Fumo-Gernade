from localhd import *

sys.path.insert(0, str(F))
from identity import murmur


def uid(n):
    return hx(murmur("zh/throwables/g142/remi_fo/danmaku/v1/" + n))


def node(n):
    return uid("mesh/" + n)[:8]


PLMAT = uid("cloth")
PLSLOT = node("cloth")
PLTEX = {k: uid("cloth/" + k) for k in ("color", "pbr", "normal")}
ORB = uid("clear110/orb")
ORBAUX = uid("clear110/bead")
ORBMAT = uid("clear110/lacquer")
ORBTEX = uid("clear110/pigment")
ORBLIGHT = uid("clear110/light")
ORBNAR = uid("clear110/normal")
ORBSLOT = node("clear110/lacquer")
ORBSHAPE = node("clear110/globe")
ORBAUXSHAPE = node("clear110/bead")
SPHERES = {ORB: ("orb", ORBSHAPE), ORBAUX: ("bead", ORBAUXSHAPE)}
EMISSION_RANGE = 4.25
# Legacy additive IDs are retained as a denylist for verification only.
ORBSPRITE = uid("orb/flare")
ORBSTEX = uid("orb/halo")
SOURCE_MESH = "0e2bb2be30802875"
CLOTH_TMPL = "7428c812ab71ff90"
LENS_TMPL = "4e342ad8c8871c2e"
SPR_TMPL = "578dddf2165eac54"
PATCH = AIR + ".patch_0"
STAGE = W / "staging"
STAGE.mkdir(exist_ok=True)
B = W / "build"
B.mkdir(exist_ok=True)
EXT = ["", ".gpu_resources", ".stream"]


def stage(k, t, c, g=b"", s=b""):
    for suffix, b in zip(("main", "gpu", "stream"), (c, g, s)):
        if b:
            (STAGE / (k + "." + t + "." + suffix)).write_bytes(b)


def staged(k, t):
    return tuple(
        f.read_bytes() if f.exists() else b""
        for f in [STAGE / (k + "." + t + "." + suffix) for suffix in ("main", "gpu", "stream")]
    )


def deps():
    return {(PLMAT, MAT)} | {(t, TEX) for t in PLTEX.values()}


def vfxdeps():
    return {
        (ORB, UNIT),
        (ORBMAT, MAT),
        (ORBTEX, TEX),
        (ORBLIGHT, TEX),
        (ORBNAR, TEX),
        (ORBAUX, UNIT),
    }
