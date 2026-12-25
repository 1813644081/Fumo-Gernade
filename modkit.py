"""Split a published HD2 release, edit resource payloads and rebuild Arsenal patch sets.

Only the Python standard library is needed for this path. The Blender path in
author/ generates the same resource slots from the original model sources.
"""

from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zipfile

ROOT = Path(__file__).resolve().parent
RECIPE = ROOT / "recipe"
WORK = ROOT / "work"
MOUNT = "9ba626afa44a3aa3.patch_0"
SUFFIXES = ("", ".gpu_resources", ".stream")
HEADER = struct.Struct("<III20sQQ24s")
GROUP = struct.Struct("<IIQIIII")
ENTRY = struct.Struct("<7Q6I")
MAGIC = 0xF0000011


def require(test, reason):
    if not test:
        raise ValueError(reason)


def sha(block):
    return hashlib.sha256(block).hexdigest()


def recipe():
    return json.loads((RECIPE / "layout.json").read_text("utf-8"))


def aligned(offset, alignment):
    return (offset + alignment - 1) // alignment * alignment


def parse(blobs):
    cpu, gpu, stream = blobs
    magic, groups, count, _, size_c, size_g, _ = HEADER.unpack_from(cpu)
    start = HEADER.size + GROUP.size * groups
    require(magic == MAGIC and start + count * ENTRY.size <= len(cpu), "Bad header")
    data = {}
    expected = []
    for i in range(groups):
        _, _, type_id, total, _, ac, ag = GROUP.unpack_from(cpu, HEADER.size + GROUP.size * i)
        require(total <= count - len(expected) and (ac, ag) == (16, 64), "Bad group")
        expected.extend([type_id] * total)
    require(len(expected) == count, "Entry count mismatch")
    cm = gm = 0
    for i in range(count):
        n, t, oc, os, og, mc, mg, nc, ns, ng, ac, ag, index = ENTRY.unpack_from(
            cpu, start + ENTRY.size * i
        )
        key = f"{n:016x}.{t:016x}"
        require(
            key not in data and t == expected[i] and index == i + 1, "Duplicate or unsorted record"
        )
        require((mc, mg, ac, ag) == (cm, gm, 16, 64), "Bad allocation")
        require(oc % ac == og % ag == 0 and nc and oc + nc <= len(cpu), "Bad CPU span")
        require(not ng or og + ng <= len(gpu), "Bad GPU span")
        require(not ns and not stream, "Unexpected streamed payload")
        data[key] = cpu[oc : oc + nc], gpu[og : og + ng]
        cm += aligned(nc, 256)
        gm += aligned(ng, 256)
    require((size_c, size_g) == (cm, gm), "Bad allocation totals")
    return data


def encode(data):
    keys = sorted(data, key=lambda k: (k[17:], k[:16]))
    groups = sorted({k[17:] for k in keys})
    start = HEADER.size + GROUP.size * len(groups)
    cpu = bytearray(aligned(start + ENTRY.size * len(keys), 256))
    gpu = bytearray()
    cm = gm = 0
    for i, key in enumerate(keys):
        name, kind = (int(part, 16) for part in key.split("."))
        main, graphics = data[key]
        oc, og = aligned(len(cpu), 16), aligned(len(gpu), 64)
        cpu.extend(bytes(oc - len(cpu)))
        cpu.extend(main)
        if graphics:
            gpu.extend(bytes(og - len(gpu)))
            gpu.extend(graphics)
        ENTRY.pack_into(
            cpu,
            start + i * ENTRY.size,
            name,
            kind,
            oc,
            0,
            og,
            cm,
            gm,
            len(main),
            0,
            len(graphics),
            16,
            64,
            i + 1,
        )
        cm += aligned(len(main), 256)
        gm += aligned(len(graphics), 256)
    HEADER.pack_into(cpu, 0, MAGIC, len(groups), len(keys), b"", cm, gm, b"")
    for i, kind in enumerate(groups):
        GROUP.pack_into(
            cpu,
            HEADER.size + GROUP.size * i,
            0,
            0,
            int(kind, 16),
            sum(k[17:] == kind for k in keys),
            0,
            16,
            64,
        )
    result = bytes(cpu), bytes(gpu), b""
    require(parse(result) == data, "Archive round-trip failed")
    return result


def merge(items, source):
    for key, value in source.items():
        require(key not in items or items[key] == value, "Conflicting records for " + key)
        items[key] = value


def read_bundle(path, exact=False):
    spec = recipe()
    payloads = {}
    with zipfile.ZipFile(path) as archive:
        files = archive.namelist()
        require(
            len(files) == len(set(files)) and set(files) == set(spec["files"]),
            "Unexpected ZIP members",
        )
        require(archive.testzip() is None, "ZIP CRC error")
        man = json.loads(archive.read("manifest.json"))
        require(man["Guid"] == spec["guid"], "Not this mod")
        folders = [f for row in man["Options"] for f in row["Include"]]
        require(sorted(folders) == sorted(spec["folders"]), "Check the Include list")
        for option in man["Options"]:
            if "Image" in option:
                require(option["Image"] in files, "Missing option image")
        for folder, keys in spec["folders"].items():
            blobs = tuple(archive.read(folder + "/" + MOUNT + s) for s in SUFFIXES)
            data = parse(blobs)
            require(sorted(data) == sorted(keys), "Unexpected resources in " + folder)
            require(encode(data) == blobs, "Noncanonical layout in " + folder)
            merge(payloads, data)
    if exact:
        require(
            all([sha(x) for x in val] == spec["hashes"][k] for k, val in payloads.items()),
            "Resource payloads do not match this release",
        )
    return payloads


def save_parts(items, destination):
    spec = recipe()
    require(set(items) == set(spec["hashes"]), "Missing or unknown model dependencies")
    out = Path(destination)
    out.mkdir(exist_ok=True, parents=True)
    for name, pair in items.items():
        for ext, block in zip((".main", ".gpu"), pair):
            file = out / (name + ext)
            if block or file.exists():
                file.write_bytes(block)
    print("Extracted", len(items), "unique resources into", out)


def import_patch(cpu, destination):
    blobs = tuple(Path(str(cpu) + ext).read_bytes() for ext in SUFFIXES)
    save_parts(parse(blobs), destination)


def build(destination, source):
    spec = recipe()
    parts = {}
    for key in spec["hashes"]:
        main = (source / (key + ".main")).read_bytes()
        gpu = source / (key + ".gpu")
        parts[key] = main, gpu.read_bytes() if gpu.exists() else b""
    files = {}
    for folder, keys in spec["folders"].items():
        trio = encode({key: parts[key] for key in keys})
        for suffix, payload in zip(SUFFIXES, trio):
            files[folder + "/" + MOUNT + suffix] = payload
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(".building")
    with zipfile.ZipFile(tmp, "w", allowZip64=False) as archive:
        for name, entry in spec["files"].items():
            info = zipfile.ZipInfo(name, tuple(entry["date"]))
            info.create_system = 0
            info.external_attr = 32
            # Windows ZIP tools can place distinct Unicode and timestamp fields
            # in the local file header and in the central directory.
            info.extra = bytes.fromhex(entry.get("local_extra", ""))
            payload = files[name] if name in files else (RECIPE / name).read_bytes()
            archive.writestr(
                info, payload, compress_type=zipfile.ZIP_DEFLATED, compresslevel=entry["level"]
            )
            info.extra = bytes.fromhex(entry.get("central_extra", ""))
    require(read_bundle(tmp) == parts, "Payload mismatch after repacking")
    tmp.replace(destination)
    print("Built", destination, sha(destination.read_bytes()))


def cli():
    spec = recipe()
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="command", required=True)
    for command in ("verify", "unpack", "import-patch", "build"):
        sub = subs.add_parser(command)
        if command != "build":
            sub.add_argument("file", type=Path)
        else:
            sub.add_argument("--out", type=Path, default=ROOT / "dist" / spec["archive"])
        if command != "verify":
            sub.add_argument("--parts", type=Path, default=WORK / "parts")
    args = p.parse_args()
    if args.command == "import-patch":
        import_patch(args.file, args.parts)
    elif args.command == "build":
        build(args.out, args.parts)
    elif args.command == "unpack":
        save_parts(read_bundle(args.file), args.parts)
    else:
        items = read_bundle(args.file, exact=True)
        print(len(items), "resources match the published build")
        print("ZIP SHA-256", sha(args.file.read_bytes()))
        print("Byte-identical ZIP:", sha(args.file.read_bytes()) == spec["sha256"])


if __name__ == "__main__":
    cli()
