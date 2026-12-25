"""Strict streaming DSAR/DSAA/Stingray reader. Formats documented by Filediver.
Independent implementation; does not apply loose/mod overlays.
"""

from pathlib import Path
from collections import OrderedDict
import bisect, hashlib, json, struct, threading, re
from pathlib import PurePosixPath


class AssetError(Exception):
    pass


def safe_rel(name):
    name = name.replace("\\", "/")
    p = PurePosixPath(name)
    if (
        not name
        or p.is_absolute()
        or any(x in ("..", ".") for x in name.split("/"))
        or ":" in name
        or "\x00" in name
    ):
        raise AssetError("Unsafe relative input path")
    return p.as_posix()


def fingerprint(path):
    s = Path(path).stat()
    return (s.st_size, s.st_mtime_ns)


class Reader:
    def __init__(self, sources, cache_bytes=128 * 1024**2):
        self.sources = {s["path"]: s for s in sources}
        self.cache_bytes = cache_bytes
        self.cache = OrderedDict()
        self.cached = 0
        self.lock = threading.RLock()
        self.bundles = []
        self.items = {}
        self.headers = {}
        self.index = self._open("data/bundles.nxa")
        raw = b"".join(self._chunk(self.index, i) for i in range(len(self.index["chunks"])))
        if len(raw) < 24 or raw[:4] != b"DSAA":
            raise AssetError("Invalid DSAA index")
        nb, ni = struct.unpack_from("<II", raw, 12)
        if nb > 256 or ni > 2000000 or 24 + ni * 24 + nb * 4 > len(raw):
            raise AssetError("DSAA count outside index bounds")

        def string(at):
            if at >= len(raw):
                raise AssetError("DSAA string offset outside index")
            end = raw.find(b"\0", at)
            if end < 0:
                raise AssetError("Unterminated DSAA name")
            return raw[at:end].decode("utf-8")

        for i in range(nb):
            off = struct.unpack_from("<I", raw, 24 + ni * 24 + i * 4)[0]
            self.bundles.append(self._open("data/" + safe_rel(string(off))))
        for i in range(ni):
            size, no, count, eo = struct.unpack_from("<QIIQ", raw, 24 + i * 24)
            if eo + count * 16 > len(raw) or count > 1000000:
                raise AssetError("DSAA extent list outside index")
            name = safe_rel(string(no))
            ext = []
            for j in range(count):
                at = eo + 16 * j
                aoff = struct.unpack_from("<I", raw, at)[0]
                boff = struct.unpack_from("<I", raw, at + 8)[0]
                bi = raw[at + 15]
                if bi >= len(self.bundles):
                    raise AssetError("Invalid bundle id")
                if ext and aoff <= ext[-1][0]:
                    raise AssetError("Unordered logical extents")
                bundle = self.bundles[bi]
                if boff not in bundle["lookup"]:
                    raise AssetError("Extent does not point to a DSAR chunk")
                ext.append((aoff, bi, bundle["lookup"][boff]))
            if name in self.items:
                raise AssetError("Duplicate DSAA logical filename")
            if size and (not ext or ext[0][0] != 0):
                raise AssetError("Logical file has a missing first extent")
            self.items[name] = dict(size=size, extents=ext, starts=[x[0] for x in ext])
        # Manifest-listed loose archives belong to the original depots too. Keep
        # their namespace separate, including companions, so variants survive.
        for path in sorted(self.sources):
            base = path.removeprefix("data/")
            if not re.fullmatch(r"[0-9a-fA-F]{16}(?:\.stream|\.gpu_resources)?", base):
                continue
            bundle = self._open(path)
            bi = len(self.bundles)
            self.bundles.append(bundle)
            size = sum(c[2] for c in bundle["chunks"])
            self.items["@loose/" + base] = dict(
                size=size, extents=[(0, bi, 0)] if size else [], starts=[0] if size else []
            )

    def _open(self, name):
        name = safe_rel(name)
        if name not in self.sources:
            raise AssetError("Unverified physical source requested: " + name)
        source = self.sources[name]
        path = Path(source["selected"])
        self._check(source)
        with path.open("rb") as f:
            head = f.read(32)
            if len(head) != 32 or head[:4] != b"DSAR":
                raise AssetError("Invalid DSAR header: " + name)
            count = struct.unpack_from("<I", head, 8)[0]
            if count > 10000000 or 32 + count * 32 > source["size"]:
                raise AssetError("DSAR table outside file")
            raw = f.read(count * 32)
        chunks = []
        for i in range(count):
            u, c, us, cs, codec = struct.unpack_from("<QQIIB", raw, i * 32)
            if (
                c + cs > source["size"]
                or (codec == 3 and us > 256 * 1024**2)
                or codec not in (0, 3)
                or (codec == 0 and us != cs)
            ):
                raise AssetError(
                    f"Invalid or unsupported DSAR chunk: {name}, chunk {i}, codec {codec}, size {us}, physical {c}+{cs}/{source['size']}"
                )
            if chunks and u != chunks[-1][0] + chunks[-1][2]:
                raise AssetError("Non-contiguous DSAR chunk offsets")
            chunks.append((u, c, us, cs, codec))
        return dict(source=source, chunks=chunks, lookup={c[0]: i for i, c in enumerate(chunks)})

    @staticmethod
    def _check(source):
        if fingerprint(source["selected"]) != (source["size"], source["mtime_ns"]):
            raise AssetError("Verified source changed: " + source["path"])

    def _chunk(self, bundle, index):
        source = bundle["source"]
        self._check(source)
        key = (source["cache_key"], index)
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
        u, c, us, cs, codec = bundle["chunks"][index]
        with Path(source["selected"]).open("rb") as f:
            f.seek(c)
            raw = f.read(cs)
        if len(raw) != cs:
            raise AssetError("Truncated compressed chunk")
        if codec == 0:
            decoded = raw
        else:
            import lz4.block

            try:
                decoded = lz4.block.decompress(raw, uncompressed_size=us)
            except Exception as e:
                raise AssetError("Corrupt LZ4 chunk") from e
        if len(decoded) != us:
            raise AssetError("DSAR decompressed size mismatch")
        with self.lock:
            if key not in self.cache:
                while self.cache and self.cached + len(decoded) > self.cache_bytes:
                    _, old = self.cache.popitem(last=False)
                    self.cached -= len(old)
                if len(decoded) <= self.cache_bytes:
                    self.cache[key] = decoded
                    self.cached += len(decoded)
        return decoded

    def fragments(self, name, start, length):
        if name not in self.items:
            raise AssetError("Missing logical file: " + name)
        item = self.items[name]
        if start < 0 or length < 0 or start + length > item["size"]:
            raise AssetError("Resource range outside logical file: " + name)
        if not length:
            return []
        at = start
        end = start + length
        out = []
        while at < end:
            ei = bisect.bisect_right(item["starts"], at) - 1
            if ei < 0:
                raise AssetError("Logical extent gap")
            aoff, bi, ci = item["extents"][ei]
            ext_end = item["extents"][ei + 1][0] if ei + 1 < len(item["extents"]) else item["size"]
            bundle = self.bundles[bi]
            pos = aoff
            while ci < len(bundle["chunks"]) and pos + bundle["chunks"][ci][2] <= at:
                pos += bundle["chunks"][ci][2]
                ci += 1
            if ci >= len(bundle["chunks"]):
                raise AssetError("Logical extent runs beyond bundle")
            size = bundle["chunks"][ci][2]
            n = min(end - at, ext_end - at, size - (at - pos))
            if n <= 0:
                raise AssetError("Logical read made no progress")
            out.append((bi, ci, at - pos, n))
            at += n
        return out

    def iter_bytes(self, name, start, length):
        for bi, ci, off, n in self.fragments(name, start, length):
            bundle = self.bundles[bi]
            source = bundle["source"]
            u, c, us, cs, codec = bundle["chunks"][ci]
            if codec == 0:
                self._check(source)
                with Path(source["selected"]).open("rb") as f:
                    f.seek(c + off)
                    remaining = n
                    while remaining:
                        raw = f.read(min(1024**2, remaining))
                        if not raw:
                            raise AssetError("Truncated raw DSAR chunk")
                        yield raw
                        remaining -= len(raw)
                self._check(source)
                continue
            b = self._chunk(self.bundles[bi], ci)
            for at in range(off, off + n, 1024**2):
                yield b[at : min(at + 1024**2, off + n)]

    def read(self, name, start, length):
        return b"".join(self.iter_bytes(name, start, length))

    def tables(self):
        for name, item in sorted(self.items.items()):
            base = name.removeprefix("@loose/")
            if len(base) != 16 or any(c not in "0123456789abcdefABCDEF" for c in base):
                continue
            if item["size"] < 72:
                continue
            h = self.read(name, 0, 72)
            magic, nt, nf = struct.unpack_from("<III", h)
            if magic != 0xF0000011:
                raise AssetError("Unknown archive header: " + name)
            start = 72 + nt * 32
            if start + nf * 80 > item["size"]:
                raise AssetError("Archive file table exceeds logical file")
            self.headers[name] = dict(size=start + nf * 80, type_count=nt, file_count=nf)
            table = self.read(name, start, nf * 80)
            for i in range(nf):
                e = struct.unpack_from("<7Q6I", table, i * 80)
                yield (
                    name,
                    i,
                    f"{e[0]:016x}",
                    f"{e[1]:016x}",
                    [
                        (name, e[2], e[7]),
                        (name + ".stream", e[3], e[8]),
                        (name + ".gpu_resources", e[4], e[9]),
                    ],
                )
