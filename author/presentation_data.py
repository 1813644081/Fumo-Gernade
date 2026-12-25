"""Typography and order for the read-back catalog."""

from dolls import *

KEYS = list(FIXED) + [k for k in DOLLS if k not in FIXED]
ORDER = [DOLLS[k] for k in KEYS]
VERSION = "1.1.0"
DELIVERY = ROOT / "review"
