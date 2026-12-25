import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ids import *
from sdk_backend import init_sdk


def packlinks():
    targets = {(G, UNIT)} | {(x, FX) for x in load(REPORT / "visual_changes.json")["emitters"]}
    entries = targets | deps() | vfxdeps()
    links = {}
    for key in (GPK, OTHER):
        c = bytearray(read(key, PKG))
        refs = members(c)
        if key == GPK:
            assert targets.issubset(refs)
        else:
            assert targets.intersection(refs) == {(G, UNIT)}
        add = sorted(deps() | (vfxdeps() if key == GPK else set()), key=lambda x: (x[1], x[0]))
        assert not set(add).intersection(refs)
        for k, t in add:
            c.extend(pack(t) + pack(k))
        struct.pack_into("<I", c, 8, len(refs) + len(add))
        assert members(c) == refs + add
        stage(key, PKG, c)
        links[key] = dict(before=len(refs), after=len(refs) + len(add), add=add)
        entries.add((key, PKG))
    put(REPORT / "packages.json", links)
    return entries


def build():
    sdk = init_sdk()
    for job in load(REPORT / "textures.json"):
        k = job["id"]
        dds = (W / "dds" / (k + ".dds")).read_bytes()
        assert sha(dds) == job["dds_sha256"]
        tex = sdk.StingrayTexture()
        tex.FromDDS(dds)
        tex.UnkID = {
            "color": 0xFCE7DA44,
            "pbr": 0x12977EA2,
            "normal": 0xC322A444,
            "surface": 0xF65CB0E8,
            "nar": 0x0172E796,
            "light": 0xFCE7DA44,
        }[job["name"]]
        cpu, gpu, stream = [sdk.MemoryStream(IOMode="write") for i in range(3)]
        tex.Serialize(cpu, gpu, stream)
        assert (
            bytes(cpu.Data[192:]) == dds[:148] and bytes(gpu.Data) == dds[148:] and not stream.Data
        )
        stage(k, TEX, bytes(cpu.Data), bytes(gpu.Data))
    entries = packlinks()
    toc = sdk.StreamToc()
    toc.magic = 0xF0000011
    inv = {}
    cb = gb = 0
    for k, t in sorted(entries, key=lambda x: (x[1], x[0])):
        d = staged(k, t)
        assert d[0] and not d[2]
        e = sdk.TocEntry()
        e.FileID = int(k, 16)
        e.TypeID = int(t, 16)
        e.SetData(*d)
        e.Unknown1 = cb
        e.Unknown2 = gb
        e.Unknown3 = 16
        e.Unknown4 = 64
        toc.AddEntry(e, ReloadUI=False)
        cb += (len(d[0]) + 255) // 256 * 256
        gb += (len(d[1]) + 255) // 256 * 256
        inv[k + "." + t] = dict(kind=TYS[t], hashes=list(map(sha, d)), sizes=list(map(len, d)))
    print("TOTAL", len(entries), cb, gb)
    struct.pack_into("<QQ", toc.unk4Data, 16, cb, gb)
    (B / "sdk").mkdir(exist_ok=True)
    toc.ToFile(str(B / "sdk" / PATCH))
    put(REPORT / "inventory.json", inv)
    # The SDK stores the resource table unpadded. Align the block and every entry like the source build.
    cpu, gpu, stream = [(B / "sdk" / (PATCH + x)).read_bytes() for x in EXT]
    nt, nf = u(cpu, 4), u(cpu, 8)
    start = 72 + 32 * nt
    assert nf == len(inv) and (cb, gb) == (q(cpu, 32), q(cpu, 40))
    out = bytearray(cpu[: start + 80 * nf])
    out.extend(bytes(-len(out) % 256))
    for j in range(nf):
        off = start + 80 * j
        row = struct.unpack_from("<7Q6I", cpu, off)
        k, t = hx(row[0]), hx(row[1])
        b = cpu[row[2] : row[2] + row[7]]
        assert sha(b) == inv[k + "." + t]["hashes"][0] and row[4] % 64 == 0
        out.extend(bytes((-len(out)) % 16))
        struct.pack_into("<Q", out, off + 16, len(out))
        out.extend(b)
    dest = B / "Addon"
    dest.mkdir(exist_ok=True)
    for e, b in zip(EXT, (out, gpu, stream)):
        (dest / (PATCH + e)).write_bytes(b)
    print(
        "HD2 patch", len(out), len(gpu), len(stream), dict(Counter(e["kind"] for e in inv.values()))
    )


if __name__ == "__main__":
    build()
