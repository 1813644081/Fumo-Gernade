"""Use the SDK export unchanged at the resource level, aligning the index and payload for the native loader."""

from probe_rig import *
from identity import *

PATCH = BUNDLE + ".patch_0"


def relink():
    sdk = ROOT / "build/sdk"
    dest = ROOT / "build/Addon"
    dest.mkdir(exist_ok=True)
    suffixes = ["", ".gpu_resources", ".stream"]
    cp, gp, sp = [(sdk / (PATCH + x)).read_bytes() for x in suffixes]
    values = parse_patch(cp, gp, sp)
    expected = get("inventory.json")
    assert len(values) == len(expected) == u(cp, 8)
    # Preserve SDK type grouping, entry numbering, placement budgets and exact GPU/stream bytes.
    ntypes = u(cp, 4)
    nf = u(cp, 8)
    start = 72 + 32 * ntypes
    payload = bytearray(cp[: start + 80 * nf])
    payload.extend(bytes((-len(payload)) % 256))
    mem0 = mem1 = 0
    for i in range(nf):
        a = start + 80 * i
        row = struct.unpack_from("<7Q6I", cp, a)
        key = row[:2]
        name = hx(key[0]) + "." + hx(key[1])
        assert [hashlib.sha256(b).hexdigest() for b in values[key]] == expected[name]["hashes"]
        assert row[5:7] == (mem0, mem1) and row[10:12] == (16, 64) and row[12] == i + 1
        assert row[4] % 64 == 0
        mem0 += (row[7] + 255) // 256 * 256
        mem1 += (row[9] + 255) // 256 * 256
        payload.extend(bytes((-len(payload)) % 16))
        struct.pack_into("<Q", payload, a + 16, len(payload))
        payload.extend(values[key][0])
    assert (mem0, mem1) == (q(cp, 32), q(cp, 40))
    assert parse_patch(payload, gp, sp) == values
    for ext, data in zip(suffixes, (payload, gp, sp)):
        (dest / (PATCH + ext)).write_bytes(data)
    print("LINK", len(values), "resources", list(map(len, [payload, gp, sp])), "bytes", flush=True)


if __name__ == "__main__":
    relink()
