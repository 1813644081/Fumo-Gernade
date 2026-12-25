"""Require a complete link set in every current stock package that contains a changed unit."""

from probe_rig import *
from identity import *

DEST = ROOT / "staging"


def staged(n, t, part="main"):
    return DEST / (n + "." + t + "." + part)


def link():
    pks = get("package_members.json")
    idx = get("resource_index.json")
    units = get("mounts.json")
    assert get("native_summary.json")["build"] == BUILD
    refs = {}
    packages = {}
    required = set()
    for d in units:
        name = d["unit"]
        k = d["key"]
        source = staged(name, UNIT).read_bytes()
        assert set(d["materials"].items()).issubset(binds(source).items())
        shared = {(n, TEX) for n in maps(k).values()} | {(n, MAT) for n in d["materials"].values()}
        refs[name] = shared
        required |= shared
    assert len(refs) == 27
    assert all(n + "." + t not in idx for n, t in required)
    assert not (set(n for n, t in required) & set(e.split(".")[0] for e in idx))
    # Both official shader parents are resident through the base 18235e0c... package.
    # Keep their IDs unchanged, with the exact native GPU implementations and no shader overrides.
    assert ["18235e0c9ec0e636", PKG] in pks[BUNDLE]
    for n in (PARENT, TINT):
        assert [n, MAT] in pks["18235e0c9ec0e636"] and n + "." + MAT in idx
    linked = set()
    for arc, members in pks.items():
        targets = [n for n, t in members if t == UNIT and n in refs]
        if not targets:
            continue
        c, g, s = native(arc, PKG)
        assert not g and not s and ref(c) == list(map(tuple, members)), arc
        b = bytearray(c)
        additional = sorted(set.union(*(refs[n] for n in targets)), key=lambda p: (p[1], p[0]))
        assert not set(additional) & set(ref(c))
        assert len(set(ref(c))) == len(members)
        for n, t in additional:
            b.extend(struct.pack("<QQ", int(t, 16), int(n, 16)))
        struct.pack_into("<I", b, 8, len(members) + len(additional))
        assert ref(b) == ref(c) + additional
        staged(arc, PKG).write_bytes(b)
        packages[arc] = dict(
            targets=targets, extra=additional, old_count=len(members), new_count=len(ref(b))
        )
        linked.update(targets)
    assert linked == set(refs)
    dump(
        "links.json",
        dict(
            build=BUILD,
            root_archive=BUNDLE,
            packages=packages,
            new_entries=sorted(required),
            resident_parents=[PARENT, TINT],
        ),
    )
    print(
        "LINKED", len(packages), "packages", len(required), "custom resources", len(refs), "units"
    )


if __name__ == "__main__":
    link()
