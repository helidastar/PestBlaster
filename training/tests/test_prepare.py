import json
import shutil

import pytest
import yaml
from PIL import Image, ImageDraw

import prepare_dataset as prep
from common import CLASSES


def photo(path, seed, size=(320, 240)):
    """A distinct photo per seed (different shapes, so the duplicate check tells them apart)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, (90, 160, 70))
    d = ImageDraw.Draw(img)
    for i in range(6):
        x = (seed * 37 + i * 53) % size[0]
        y = (seed * 91 + i * 29) % size[1]
        d.rectangle([x, y, x + 40, y + 30], fill=((seed * 50 + i * 40) % 255, (i * 70) % 255, (seed * 13) % 255))
    img.save(path)


@pytest.fixture
def raw(tmp_path):
    src = tmp_path / "raw" / "rf"
    (src / "data.yaml").parent.mkdir(parents=True)
    (src / "data.yaml").write_text(yaml.safe_dump({"names": ["Aphid", "Cabbage Looper", "Beetle"]}))
    for i in range(20):
        photo(src / "images" / f"plant{i // 2:02d}_{i}.jpg", i)
        (src / "labels").mkdir(exist_ok=True)
        cls = i % 3
        (src / "labels" / f"plant{i // 2:02d}_{i}.txt").write_text(f"{cls} 0.5 0.5 0.2 0.2\n1 0.3 0.3 0.1 0.1\n")
    neg = tmp_path / "raw" / "healthy"
    for i in range(4):
        photo(neg / f"h{i}.jpg", 100 + i)
    sources = tmp_path / "sources.yaml"
    sources.write_text(yaml.safe_dump({"sources": {
        "rf": {"map": {"aphid": "aphid_colony", "cabbage looper": "looper", "beetle": None}, "group": r"^(plant\d+)_"},
        "healthy": {"negatives": True},
    }}))
    return tmp_path


def run(raw, *extra):
    return prep.main(["--raw", str(raw / "raw"), "--sources", str(raw / "sources.yaml"), "--out", str(raw / "dataset"), *extra])


def labels(raw):
    out = {}
    for split in ("train", "val", "test"):
        for f in (raw / "dataset" / "labels" / split).glob("*.txt"):
            out[f.stem] = (split, f.read_text())
    return out


def test_builds_yolo_dataset_with_our_class_ids(raw):
    assert run(raw) == 0
    spec = yaml.safe_load((raw / "dataset" / "data.yaml").read_text())
    assert spec["names"] == {i: c for i, c in enumerate(CLASSES)}
    got = labels(raw)
    assert len(got) == 24
    ids = {int(line.split()[0]) for _, text in got.values() for line in text.splitlines()}
    assert ids <= {CLASSES.index("aphid_colony"), CLASSES.index("looper")}
    assert sum(1 for _, text in got.values() if text == "") == 4  # the healthy photos


def test_photos_of_one_plant_stay_in_one_split(raw):
    run(raw)
    manifest = json.loads((raw / "dataset" / "manifest.json").read_text())
    assert set(manifest.values()) <= {"train", "val", "test"}
    report = json.loads((raw / "dataset" / "report.json").read_text())
    assert report["splits"]["test"]["photos"] > 0
    # Rebuild the items to map keys back to plants.
    r = prep.Report()
    items = prep.dedupe(prep.inspect(prep.load_sources(yaml.safe_load((raw / "sources.yaml").read_text()), raw / "raw", r), r), r)
    by_group = {}
    for it in items:
        by_group.setdefault(it.group, set()).add(manifest[it.key])
    assert all(len(s) == 1 for s in by_group.values())


def test_test_photos_stay_in_test_when_more_photos_are_added(raw):
    run(raw)
    before = {k: v for k, v in json.loads((raw / "dataset" / "manifest.json").read_text()).items() if v == "test"}
    src = raw / "raw" / "rf"
    for i in range(20, 40):
        photo(src / "images" / f"plant{i // 2:02d}_{i}.jpg", i)
        (src / "labels" / f"plant{i // 2:02d}_{i}.txt").write_text("0 0.5 0.5 0.2 0.2\n")
    run(raw)
    after = json.loads((raw / "dataset" / "manifest.json").read_text())
    assert all(after[k] == "test" for k in before)


def test_resized_copy_with_same_labels_is_removed(raw):
    src = raw / "raw" / "rf"
    Image.open(src / "images" / "plant00_0.jpg").resize((160, 120)).save(src / "images" / "copy_0.jpg")
    shutil.copy(src / "labels" / "plant00_0.txt", src / "labels" / "copy_0.txt")
    run(raw)
    report = json.loads((raw / "dataset" / "report.json").read_text())
    assert report["dropped"]["duplicate photo"] == 1
    assert len(labels(raw)) == 24


def test_same_photo_with_different_labels_is_kept_and_reported(raw):
    src = raw / "raw" / "rf"
    shutil.copy(src / "images" / "plant00_0.jpg", src / "images" / "other_0.jpg")
    (src / "labels" / "other_0.txt").write_text("1 0.8 0.8 0.1 0.1\n")
    run(raw)
    report = json.loads((raw / "dataset" / "report.json").read_text())
    assert "duplicate photo" not in report["dropped"]
    assert any("different labels" in w for w in report["warnings"])
    assert len(labels(raw)) == 25


def test_broken_labels_and_unmapped_only_photos_are_left_out(raw):
    src = raw / "raw" / "rf"
    photo(src / "images" / "bad.jpg", 200)
    (src / "labels" / "bad.txt").write_text("0 0.5 0.5 1.5 0.2\n")
    photo(src / "images" / "beetles.jpg", 201)
    (src / "labels" / "beetles.txt").write_text("2 0.5 0.5 0.2 0.2\n")
    run(raw)
    report = json.loads((raw / "dataset" / "report.json").read_text())
    assert report["dropped"]["photo with a broken label"] == 1
    assert report["dropped"]["photo with only unmapped pests"] == 1


def test_dry_run_writes_nothing(raw):
    assert run(raw, "--dry-run") == 0
    assert not (raw / "dataset").exists()


def test_unknown_target_class_is_an_error(raw):
    (raw / "sources.yaml").write_text(yaml.safe_dump({"sources": {"rf": {"map": {"aphid": "grasshopper"}}}}))
    with pytest.raises(SystemExit):
        run(raw)


# ---------- aphid colonies ----------

A = CLASSES.index("aphid_colony")
L = CLASSES.index("looper")


def test_touching_aphids_become_one_colony_box():
    boxes = [prep.Box(A, 0.30, 0.30, 0.02, 0.02), prep.Box(A, 0.33, 0.30, 0.02, 0.02),
             prep.Box(A, 0.36, 0.31, 0.02, 0.02)]  # a chain, each 1 aphid-width from the next
    out = prep.merge_colonies(boxes, 1.0)
    assert len(out) == 1
    b = out[0]
    assert b.cls == A
    assert b.x - b.w / 2 == pytest.approx(0.29) and b.x + b.w / 2 == pytest.approx(0.37)
    assert b.y - b.h / 2 == pytest.approx(0.29) and b.y + b.h / 2 == pytest.approx(0.32)


def test_far_apart_colonies_and_other_pests_stay_separate():
    boxes = [prep.Box(A, 0.10, 0.10, 0.02, 0.02), prep.Box(A, 0.12, 0.10, 0.02, 0.02),
             prep.Box(A, 0.80, 0.80, 0.02, 0.02), prep.Box(L, 0.11, 0.10, 0.10, 0.05)]
    out = prep.merge_colonies(boxes, 1.0)
    assert sum(b.cls == A for b in out) == 2
    assert [b for b in out if b.cls == L] == [boxes[3]]


def test_gap_zero_turns_merging_off():
    boxes = [prep.Box(A, 0.30, 0.30, 0.02, 0.02), prep.Box(A, 0.31, 0.30, 0.02, 0.02)]
    assert prep.merge_colonies(boxes, 0) == boxes


def test_build_joins_aphid_boxes(tmp_path):
    src = tmp_path / "raw" / "rf"
    (src / "labels").mkdir(parents=True)
    (src / "data.yaml").write_text(yaml.safe_dump({"names": ["Aphid"]}))
    for i in range(10):
        photo(src / "images" / f"p{i}.jpg", i)
        (src / "labels" / f"p{i}.txt").write_text("0 0.50 0.50 0.04 0.04\n0 0.54 0.50 0.04 0.04\n0 0.10 0.10 0.04 0.04\n")
    (tmp_path / "sources.yaml").write_text(yaml.safe_dump({"sources": {"rf": {"map": {"aphid": "aphid_colony"}}}}))
    assert run(tmp_path) == 0
    got = labels(tmp_path)
    assert len(got) == 10
    assert all(len(text.splitlines()) == 2 for _, text in got.values())


def test_segmentation_outline_becomes_its_box():
    report = prep.Report()
    boxes = prep.parse_label("0 0.2 0.3 0.4 0.3 0.4 0.5 0.2 0.5\n", {0: L}, "x", report)
    assert len(boxes) == 1
    b = boxes[0]
    assert (b.cls, b.x, b.y) == (L, pytest.approx(0.3), pytest.approx(0.4))
    assert (b.w, b.h) == (pytest.approx(0.2), pytest.approx(0.2))


def test_odd_number_of_values_is_rejected():
    report = prep.Report()
    assert prep.parse_label("0 0.2 0.3 0.4\n", {0: L}, "x", report) is None
    assert report.warnings


def test_other_insect_only_photos_are_capped(tmp_path):
    src = tmp_path / "raw" / "bugs"
    src.mkdir(parents=True)
    (src / "data.yaml").write_text(yaml.safe_dump({"names": ["Ladybug", "Aphid"]}))
    for i in range(10):
        photo(src / "images" / f"b{i}.jpg", 200 + i)
        (src / "labels").mkdir(exist_ok=True)
        line = "0 0.5 0.5 0.2 0.2\n" if i < 8 else "0 0.5 0.5 0.2 0.2\n1 0.2 0.2 0.1 0.1\n"
        (src / "labels" / f"b{i}.txt").write_text(line)
    (tmp_path / "sources.yaml").write_text(yaml.safe_dump({"sources": {
        "bugs": {"map": {"ladybug": "other_insect", "aphid": "aphid_colony"}}}}))
    assert prep.main(["--raw", str(tmp_path / "raw"), "--sources", str(tmp_path / "sources.yaml"),
                      "--out", str(tmp_path / "dataset"), "--aphid-gap", "0", "--max-other-photos", "3"]) == 0
    got = labels(tmp_path)
    other = CLASSES.index("other_insect")
    only_other = [t for _, t in got.values() if {int(l.split()[0]) for l in t.splitlines()} == {other}]
    assert len(only_other) == 3          # 8 ladybug-only photos capped to 3
    assert len(got) == 5                 # + the 2 photos that also have aphids


def test_max_photos_caps_a_no_pest_source_and_keeps_test_photos(raw):
    faces = raw / "raw" / "faces"
    for i in range(10):
        photo(faces / "train" / "images" / f"f{i}.jpg", 300 + i)
    (faces / "train" / "labels").mkdir(parents=True)
    (faces / "train" / "labels" / "f0.txt").write_text("0 0.5 0.5 0.3 0.3\n")  # face box, ignored
    spec = yaml.safe_load((raw / "sources.yaml").read_text())
    spec["sources"]["faces"] = {"negatives": True, "max_photos": 3}
    (raw / "sources.yaml").write_text(yaml.safe_dump(spec))
    assert run(raw) == 0
    got = labels(raw)
    assert sum(1 for _, t in got.values() if t == "") == 4 + 3   # healthy (no cap) + 3 faces
    report = json.loads((raw / "dataset" / "report.json").read_text())
    assert report["dropped"]["photo over max_photos of faces"] == 7

    # Raising the cap later keeps every face photo that was already picked, in the same split.
    before = {k: v for k, v in got.items() if v[1] == ""}
    spec["sources"]["faces"]["max_photos"] = 6
    (raw / "sources.yaml").write_text(yaml.safe_dump(spec))
    assert run(raw) == 0
    after = labels(raw)
    assert all(after[k][0] == split for k, (split, _) in before.items())
    assert sum(1 for _, t in after.values() if t == "") == 4 + 6
