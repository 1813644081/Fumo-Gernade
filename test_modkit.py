"""Small offline regression tests. No Steam installation, SDK or model input required."""

import json
from pathlib import Path
import struct
import unittest
import tempfile
import zipfile

import modkit as mk


class PatchTests(unittest.TestCase):
    def setUp(self):
        self.layout = mk.recipe()
        self.manifest = json.loads((mk.RECIPE / "manifest.json").read_bytes())

    def test_options_and_resources(self):
        self.assertEqual(self.layout["guid"], self.manifest["Guid"])
        paths = [folder for opt in self.manifest["Options"] for folder in opt["Include"]]
        self.assertCountEqual(paths, self.layout["folders"])
        self.assertEqual(len(set(paths)), len(paths))
        allkeys = {name for folder in self.layout["folders"].values() for name in folder}
        self.assertEqual(set(self.layout["hashes"]), allkeys)
        for key in allkeys:
            self.assertRegex(key, r"^[0-9a-f]{16}\.[0-9a-f]{16}$")
        for name in [self.manifest.get("IconPath")] + [
            o.get("Image") for o in self.manifest["Options"]
        ]:
            if name:
                self.assertTrue((mk.RECIPE / name).is_file())

    def test_archive(self):
        example = {
            "1111111111111111.aaaaaaaaaaaaaaaa": (b"abc", b"x" * 33),
            "2222222222222222.bbbbbbbbbbbbbbbb": (b"y" * 13, b""),
            "3333333333333333.aaaaaaaaaaaaaaaa": (b"x" * 258, b"z" * 300),
        }
        cpu, gpu, stream = mk.encode(example)
        self.assertEqual(mk.parse((cpu, gpu, stream)), example)
        with self.assertRaises(ValueError):
            mk.parse((cpu, gpu[:-1], stream))
        broken = bytearray(cpu)
        struct.pack_into("<I", broken, 0, 0)
        with self.assertRaises(ValueError):
            mk.parse((broken, gpu, stream))
        with self.assertRaises(ValueError):
            mk.merge(dict(example), {next(iter(example)): (b"different", b"")})

    def test_package_with_synthetic_resources(self):
        # Unique values ensure that wrong includes and inconsistent duplicate keys are caught.
        inputs = {
            key: (key.encode("ascii"), bytes(i % 127))
            for i, key in enumerate(self.layout["hashes"])
        }
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            mk.save_parts(inputs, root / "parts")
            output = root / "test.zip"
            mk.build(output, root / "parts")
            self.assertEqual(mk.read_bundle(output), inputs)
            with self.assertRaises(ValueError):
                mk.read_bundle(output, exact=True)
            with zipfile.ZipFile(output) as z:
                self.assertEqual(
                    z.read("manifest.json"), (mk.RECIPE / "manifest.json").read_bytes()
                )
                for part in self.layout["folders"]:
                    for suffix in mk.SUFFIXES:
                        self.assertIn(f"{part}/{mk.MOUNT}{suffix}", z.namelist())


if __name__ == "__main__":
    unittest.main()
