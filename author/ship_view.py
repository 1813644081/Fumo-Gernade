"""Native display axes for Build 27243501. No .dl_bin entity, camera or gameplay edits."""

import numpy as np
import math
from dolls import DOLLS


def angles(code):
    # azimuth = 0 is the face of the source (-Y). The default thumbnail sees +X.
    # TED-63 is the one throwable with an EquipmentShowcaseComponent (180, 0, 15).
    # The sign of its elevation is also confirmed by the visible soles in the v1 screenshot.
    if code.startswith("child-"):
        return 0.0, 0.0  # These G-11 fragments have no armory tile.
    assert code in DOLLS
    return (-90.0, -15.0) if code == "TED-63" else (90.0, 0.0)


def rotation(code):
    # Rigid active rotation about the seated anchor. No change to any native joint.
    a, b = angles(code)
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    co, si = math.cos(math.radians(-b)), math.sin(math.radians(-b))
    r = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ np.array(
        [[1, 0, 0], [0, co, -si], [0, si, co]]
    )
    r[abs(r) < 1.0e-14] = 0
    assert np.allclose(r.T @ r, np.eye(3)) and np.linalg.det(r) > 0.9999999
    return r


def view_axes(code):
    # Camera basis for the offline WebGL viewer, from the actual showcase view direction.
    a, b = np.radians(angles(code))
    eye = np.array([np.sin(a) * np.cos(b), -np.cos(a) * np.cos(b), np.sin(b)])
    right = np.array([np.cos(a), np.sin(a), 0.0])
    return np.column_stack([right, -eye, np.cross(eye, right)])
