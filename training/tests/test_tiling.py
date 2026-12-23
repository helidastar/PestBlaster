import io

import pytest
from PIL import Image, ImageDraw

from evaluate import Box, far_copy, iou
from serve import parse_tile, with_tiles
from tiling import auto_tile, merge, tiled, windows


def test_auto_tile_sizes():
    assert auto_tile(640, 480) == 320
    assert auto_tile(1600, 1200) == 720
    assert auto_tile(4000, 3000) == 800
    assert auto_tile(300, 200) == 320


@pytest.mark.parametrize("w,h,tile", [(640, 480, 320), (1600, 1200, 720), (500, 300, 320), (640, 480, 640)])
def test_windows_cover_the_whole_photo_with_overlap(w, h, tile):
    wins = windows(w, h, tile, 0.25)
    for x1, y1, x2, y2 in wins:
        assert 0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h
    for y in list(range(0, h, 7)) + [h - 1]:
        for x in list(range(0, w, 7)) + [w - 1]:
            assert any(x1 <= x < x2 and y1 <= y < y2 for x1, y1, x2, y2 in wins)
    xs = sorted({x1 for x1, _, _, _ in wins})
    for a, b in zip(xs, xs[1:]):  # neighbours share at least a quarter tile
        assert (a + min(tile, w)) - b >= 0.25 * min(tile, w) - 1


def test_windows_single_piece_when_photo_is_small():
    assert windows(300, 200, 320) == [(0, 0, 300, 200)]


def test_merge_keeps_best_and_drops_cut_pieces():
    rows = [
        (0.10, 0.10, 0.30, 0.30, 0, 0.9),
        (0.11, 0.10, 0.31, 0.30, 0, 0.6),   # same pest again
        (0.10, 0.10, 0.20, 0.30, 0, 0.5),   # left half of the same pest
        (0.10, 0.10, 0.30, 0.30, 2, 0.7),   # other class, same place: kept
        (0.60, 0.60, 0.65, 0.65, 0, 0.4),   # another pest
    ]
    out = merge(rows)
    assert len(out) == 3
    assert out[0][5] == 0.9


def blob_detector(min_px: float, imgsz: int = 640):
    """Fake YOLO: finds red squares, but only if they are at least min_px wide after the
    photo is resized to imgsz on its long side (like the real model)."""
    def run(img):
        w, h = img.size
        scale = imgsz / max(w, h)
        px = img.load()
        found, done = [], set()
        for y in range(0, h):
            for x in range(0, w):
                if (x, y) in done or px[x, y] != (255, 0, 0):
                    continue
                x2 = x
                while x2 + 1 < w and px[x2 + 1, y] == (255, 0, 0):
                    x2 += 1
                y2 = y
                while y2 + 1 < h and px[x, y2 + 1] == (255, 0, 0):
                    y2 += 1
                for yy in range(y, y2 + 1):
                    for xx in range(x, x2 + 1):
                        done.add((xx, yy))
                if (x2 - x + 1) * scale >= min_px:
                    found.append((x / w, y / h, (x2 + 1) / w, (y2 + 1) / h, 0, 0.9))
        return found
    return run


def scene(squares, size=(640, 480)):
    img = Image.new("RGB", size, (60, 140, 60))
    d = ImageDraw.Draw(img)
    for x, y, s in squares:
        d.rectangle((x, y, x + s - 1, y + s - 1), fill=(255, 0, 0))
    return img


def test_tiles_find_a_far_pest_the_whole_photo_misses():
    run = blob_detector(min_px=12)
    img = scene([(100, 100, 8), (400, 300, 60)])   # 8 px far pest, 60 px near pest
    assert len(run(img)) == 1                        # whole photo: only the near pest
    out = tiled(run, img)
    assert len(out) == 2                             # tiles: both
    far = min(out, key=lambda r: r[2] - r[0])
    assert abs(far[0] * 640 - 100) < 1 and abs(far[1] * 480 - 100) < 1


def test_tiles_do_not_double_count_a_pest_on_a_cut_edge():
    run = blob_detector(min_px=12)
    wins = windows(640, 480, 320)
    cut_x = wins[1][0]                               # left edge of the second piece
    img = scene([(cut_x - 4, 200, 10)])              # 10 px pest across that edge
    out = tiled(run, img)
    assert len(out) == 1


def test_tiles_keep_a_big_pest_as_one_box():
    run = blob_detector(min_px=12)
    img = scene([(150, 100, 300)])                   # big near pest spanning all pieces
    out = tiled(run, img)
    assert len(out) == 1
    assert out[0][2] - out[0][0] > 0.4


def test_parse_tile_and_off_switch():
    assert parse_tile("auto") == 0
    assert parse_tile("off") is None
    assert parse_tile("400") == 400
    run = blob_detector(min_px=12)
    assert with_tiles(run, None, 0.25) is run


def test_far_copy_moves_boxes_with_each_copy():
    img = scene([(64, 48, 64)])
    buf = io.BytesIO()
    img.save(buf, "PNG")
    truth = [Box(0, 0.1, 0.1, 0.1, 64 / 480)]
    data, boxes = far_copy(buf.getvalue(), truth, 2)
    assert len(boxes) == 4
    out = Image.open(io.BytesIO(data)).convert("RGB")
    assert out.size == (640, 480)
    # every moved box sits on red pixels in the new photo
    for b in boxes:
        cx, cy = (b.x + b.w / 2) * 640, (b.y + b.h / 2) * 480
        r, g, _ = out.getpixel((int(cx), int(cy)))
        assert r > 200 and g < 60
    # boxes are half size
    assert abs(boxes[0].w - 0.05) < 1e-9
    data1, boxes1 = far_copy(buf.getvalue(), truth, 1)
    assert boxes1 == truth and data1 == buf.getvalue()
    assert iou(boxes[0], boxes[0]) == 1.0
