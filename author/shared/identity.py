from dolls import *

BUILD = "27243501"
BUNDLE = "9ba626afa44a3aa3"
PARENT = "7712ee7808e0ec50"
TINT = "84e5de1cc6b74ada"
BASE_M = "7428c812ab71ff90"
TINT_M = "68a3fcd7d278cafb"
ALLMAPS = {0x756F6FA6: "pbr", 0xAC652E43: "color", 0xCAED6CD6: "normal"}


def murmur(text):
    data = text.encode("utf8")
    mask = 2**64 - 1
    mult = 0xC6A4A7935BD1E995
    h = len(data) * mult & mask
    length = len(data) // 8 * 8
    for i in range(0, length, 8):
        k = int.from_bytes(data[i : i + 8], "little") * mult & mask
        k ^= k >> 47
        h = (h ^ (k * mult & mask)) * mult & mask
    if length < len(data):
        h = (h ^ int.from_bytes(data[length:], "little")) * mult & mask
    h ^= h >> 47
    h = h * mult & mask
    return h ^ (h >> 47)


def ident(k, part):
    return f"{murmur('touhou_fumo/throwable/' + str(k) + '/' + part):016x}"


def material(k, i):
    return ident(k, "fabric" if i == -1 else "translucent_" + str(i))


def slot(k, i):
    return ident(k, "slot_" + str(i))[:8]


def tlog(k, role):
    return ident(k, "map_" + role)


def maps(k):
    return {role: tlog(k, role) for role in ALLMAPS.values()}
