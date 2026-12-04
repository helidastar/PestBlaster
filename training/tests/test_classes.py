import re
from pathlib import Path

from common import CLASSES, OTHER_INSECT, TARGET_PESTS


def test_classes_match_the_app():
    """The model's class ids must line up with PEST_TYPES (+ NON_TARGET) in the app."""
    ts = (Path(__file__).resolve().parents[2] / "src" / "lib" / "pests.ts").read_text()
    m = re.search(r"PEST_TYPES\s*=\s*\[([^\]]*)\]", ts)
    assert m, "PEST_TYPES not found in src/lib/pests.ts"
    assert re.findall(r'"([^"]+)"', m.group(1)) == TARGET_PESTS
    n = re.search(r'NON_TARGET\s*=\s*"([^"]+)"', ts)
    assert n, "NON_TARGET not found in src/lib/pests.ts"
    assert n.group(1) == OTHER_INSECT
    assert CLASSES == [*TARGET_PESTS, OTHER_INSECT]
