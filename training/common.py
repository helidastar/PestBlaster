"""Shared constants for the PestBlaster training tools."""
from pathlib import Path

# The three pests the turret sprays. Must match PEST_TYPES in src/lib/pests.ts, in the same order.
TARGET_PESTS = ["looper", "armyworm_cutworm", "aphid_colony"]

# Any other insect or bug (ladybug, bee, ant, fly, spider, cockroach, grasshopper, ...).
# The model names it so it does not force it into one of our pests; it is never sprayed.
# Must match NON_TARGET in src/lib/pests.ts.
OTHER_INSECT = "other_insect"

# The model's classes. The order is the class id: 0, 1, 2, 3.
CLASSES = [*TARGET_PESTS, OTHER_INSECT]

ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "raw"
DATASET_DIR = ROOT / "dataset"
RUNS_DIR = ROOT / "runs"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SPLITS = ("train", "val", "test")
