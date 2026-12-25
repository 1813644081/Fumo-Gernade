"""Run the actual Blender → geometry → Stingray → HD2 Arsenal toolchain."""

from pathlib import Path
import argparse
import os
import subprocess
import sys
import shutil
import json
import hashlib
import modkit

ROOT = Path(__file__).resolve().parent
A = ROOT / "author"
FUMO = (A / "link_dependencies.py").exists()
SHARED = A if FUMO else A / "shared"


def run(src, args=(), blend=None, in_blender=False):
    if in_blender:
        cmd = [os.environ["BLENDER"], "--background", "--factory-startup", "--disable-autoexec"]
        if blend is not None:
            cmd.append(str(blend))
        cmd += ["--python-exit-code", "1", "--python", str(src), "--"]
    else:
        cmd = [sys.executable, "-X", "utf8", str(src)]
    print("Building", src.name, flush=True)
    subprocess.run(cmd + list(map(str, args)), cwd=A, check=True)


def main():
    if not __debug__:
        raise RuntimeError("Build-time assertions are required. Run without -O.")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--game", type=Path, required=True, help="Helldivers 2 folder containing data/")
    p.add_argument("--sdk", type=Path, required=True, help="Path to HD2SDK-CommunityEdition")
    p.add_argument("--blender", type=Path, required=True)
    p.add_argument("--meshopt", type=Path, required=True)
    p.add_argument("--sampler", type=Path, required=True)
    p.add_argument("--source", type=Path, help="Folder containing your Blender sources")
    p.add_argument("--skip-export", action="store_true", help="Reuse existing Blender exports")
    p.add_argument("--compiled", action="store_true", help="Reuse compiled meshes and textures")
    args = p.parse_args()
    os.environ.update(
        HD2_SDK=str(args.sdk.resolve()),
        BLENDER=str(args.blender.resolve()),
        MESHOPT_DLL=str(args.meshopt.resolve()),
        SAMPLER_DLL=str(args.sampler.resolve()),
    )
    for d in [ROOT / "reports", A / "compiled", A / "quality", A / "build", A / "source"]:
        d.mkdir(exist_ok=True)
    for path in (args.blender, args.meshopt, args.sampler, args.sdk / "__init__.py"):
        if not path.is_file():
            p.error(f"Missing input file {path}")
    if not args.compiled and not args.skip_export:
        if args.source is None:
            p.error("Specify --source with the original .blend input directory")
        original = json.loads((SHARED / "recipes" / "models.json").read_text("utf8"))
        for name, expected in original.items():
            path = args.source / (name + ".blend" if FUMO else name)
            if not path.is_file():
                p.error(f"Missing input model {path}")
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != expected:
                print("Using edited model", path.name, flush=True)
    run(SHARED / "native_scan.py", [args.game.resolve()])
    if not args.compiled and not args.skip_export:
        source = args.source.resolve()
        if FUMO:
            for name in json.loads((A / "recipes" / "models.json").read_text("utf8")):
                src = source / (name + ".blend")
                dst = A / "source" / src.name
                if src.resolve() != dst.resolve():
                    if dst.exists() and dst.read_bytes() != src.read_bytes():
                        raise FileExistsError(
                            f"Different model already in the working directory: {dst}"
                        )
                    shutil.copyfile(src, dst)
            for step in ["probe_blends", "inspect_source", "export_source"]:
                run(A / (step + ".py"), in_blender=True)
        else:
            plush = source / "手蕾_蕾米莉亚FO_无钥匙扣.blend"
            ball = source / "红色小球_白芯红环.blend"
            for src in (plush, ball):
                if not src.is_file():
                    raise FileNotFoundError(src)
                run(A / "source_export.py", blend=src, in_blender=True)
            run(A / "sheets.py", blend=plush, in_blender=True)
    if FUMO:
        if not args.compiled:
            for path in (A / "recipes").glob("*.parts"):
                shutil.copyfile(path, A / "quality" / path.name)
            for step in ["lod_mesh", "model_sampling", "surfaces"]:
                run(A / (step + ".py"))
        for step in ["make_units", "link_dependencies"]:
            run(A / (step + ".py"))
        run(A / "sdk_backend.py", in_blender=True)
        run(A / "link_archive.py")
    else:
        if not args.compiled:
            for step in ["geometry", "fabric"]:
                run(A / (step + ".py"))
        for step in ["mount", "orbmesh", "textures", "effects"]:
            run(A / (step + ".py"))
        run(A / "bundle.py", in_blender=True)
    parts = ROOT / "work" / "from-models"
    modkit.import_patch(A / "build" / "Addon" / modkit.MOUNT, parts)
    archive = ROOT / "dist" / modkit.recipe()["archive"]
    modkit.build(archive, parts)
    expected_hashes = modkit.recipe()["hashes"]
    diff = [
        name
        for name, pair in modkit.read_bundle(archive).items()
        if [modkit.sha(x) for x in pair] != expected_hashes[name]
    ]
    print("Resources different from published release:", len(diff))
    if diff:
        print(*diff, sep="\n")


if __name__ == "__main__":
    main()
