from ids import *
from geometry import D, sampling
import numpy as np
import make_units as mu


def run():
    c, g, _ = parts(G, UNIT)
    rig = mu.report(c, g)
    stock = load(F / "native_rigs.json")[G]
    assert all([len(rig["meshes"]) == 9, len(rig["layouts"]) == 1, len(rig["bones"]) == 9])
    compiled = load(D / "plush.json")
    code = "G-142"

    def placement(d):
        lo, hi = np.array(compiled["bbox"])
        t = mu.xform(c)[12][:3, 3].astype("f8")  # actual base of the stand
        rot = mu.ship_view.rotation(code)
        assert np.allclose(rot @ np.array([0.0, -1.0, 0.0]), [1.0, 0.0, 0.0])
        z0 = lo[2]
        seat = np.array([0.0, 0.0, z0])
        M = np.eye(4)
        M[:3, :3] = rot * (0.134 / (hi[2] - z0))
        M[:3, 3] = t - M[:3, :3] @ seat
        return M, seat, t

    mu.get = lambda p: compiled
    mu.placement = placement
    mu.slot = lambda k, i: PLSLOT
    mu.material = lambda k, i: PLMAT
    mu.ASSETS = D
    mu.TARGET = STAGE
    mu.native = lambda k: parts(k, UNIT)
    manifest = mu.studio(
        dict(unit=G, code=code, node=11, key="plush", name="烟花术", model="手蕾 蕾米莉亚 FO"), rig
    )
    assert manifest["materials"] == {PLSLOT: PLMAT}
    assert len(manifest["draws"]) == 9
    R = np.array(manifest["similarity"])
    v = sampling.load_np(D / "plush_0.npz")["v"]
    fw = mu.affine(R, v)
    manifest["envelope_mm"] = (np.array([fw.min(0), fw.max(0)]) * 1000).round(3).tolist()
    manifest["spin_mm"] = (mu.xform(c)[11][:3, 3].astype("f8") * 1000).round(3).tolist()
    put(REPORT / "mount.json", manifest)
    print(code, "draws", len(manifest["draws"]), manifest["envelope_mm"], manifest["gpu_size"])


if __name__ == "__main__":
    run()
