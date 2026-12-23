"""Find far (small) pests by checking the photo in zoomed-in pieces (tiles).

Why: YOLO11n shrinks every photo to 640 px before it looks. A pest far from the camera
covers only a few pixels, and the network's finest grid cell is 8 px, so a pest under
about 10-15 px is usually missed. With the blueprint camera (HFOV 60.3 deg) a 640 px
photo at distance d covers  W = 2 * d * tan(30.15 deg)  of the bed, so one pixel is
W / 640:

    d = 0.45 m -> 0.82 mm/px    a 15 mm larva = 18 px  (found)
    d = 0.90 m -> 1.63 mm/px    a 15 mm larva =  9 px  (often missed)
    d = 1.50 m -> 2.72 mm/px    a 15 mm larva =  6 px  (missed)

Tiling cuts the photo into overlapping pieces and gives each piece the full 640 px, so a
pest in a piece is shown to the model 2x (VGA photo) or more (bigger photo) larger.
The whole photo is still checked once too, so near (big) pests are found as before.
Boxes from all pieces are put back on the whole photo and duplicates are removed.

Cost: one model run per piece. VGA (640x480) in auto mode = 4 pieces + whole photo
= 5 runs (Pi 5 NCNN ~63 ms each, about 0.3 s). The turret stops at each patrol
position before it looks, so this fits.
"""
from __future__ import annotations

import math
from typing import Callable, Iterable

from PIL import Image

# rows of (x1, y1, x2, y2 as fractions of the image given, class id, confidence)
Row = tuple[float, float, float, float, int, float]
Run = Callable[[Image.Image], Iterable[Row]]


def auto_tile(width: int, height: int) -> int:
    """Tile side in photo pixels: about 60% of the short side, kept between 320 and 800.

    VGA 640x480 -> 320 (2x2 pieces, each shown 2x larger); UXGA 1600x1200 -> 720 (3x2 pieces).
    """
    return int(min(800, max(320, round(0.6 * min(width, height)))))


def windows(width: int, height: int, tile: int, overlap: float = 0.25) -> list[tuple[int, int, int, int]]:
    """Overlapping square pieces (x1, y1, x2, y2 in pixels) that cover the whole photo.

    Neighbouring pieces share `overlap` of a tile, so a pest smaller than that overlap
    is always whole in at least one piece.
    """
    if tile <= 0 or not 0 <= overlap < 1:
        raise ValueError("tile must be > 0 and overlap in [0, 1)")
    tw, th = min(tile, width), min(tile, height)

    def starts(size: int, t: int) -> list[int]:
        if size <= t:
            return [0]
        step = max(1, int(t * (1 - overlap)))
        n = math.ceil((size - t) / step) + 1
        # spread the pieces evenly so the last one ends exactly at the photo edge
        return [round(i * (size - t) / (n - 1)) for i in range(n)]

    return [(x, y, x + tw, y + th) for y in starts(height, th) for x in starts(width, tw)]


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _inside(small, big) -> float:
    """Share of `small`'s area that lies inside `big`."""
    ix = max(0.0, min(small[2], big[2]) - max(small[0], big[0]))
    iy = max(0.0, min(small[3], big[3]) - max(small[1], big[1]))
    area = (small[2] - small[0]) * (small[3] - small[1])
    return ix * iy / area if area > 0 else 0.0


def merge(rows: Iterable[Row], iou_max: float = 0.5, inside_max: float = 0.8) -> list[Row]:
    """Remove duplicate boxes of the same class, keeping the most confident one.

    A box is a duplicate when it overlaps a kept box by IoU >= iou_max, or when at least
    inside_max of it lies inside a kept box (a piece of a big pest cut by a tile edge).
    """
    kept: list[Row] = []
    for r in sorted(rows, key=lambda r: -r[5]):
        dup = False
        for k in kept:
            if int(k[4]) != int(r[4]):
                continue
            if _iou(r, k) >= iou_max or _inside(r, k) >= inside_max or _inside(k, r) >= inside_max:
                dup = True
                break
        if not dup:
            kept.append(r)
    return kept


def tiled(run: Run, img: Image.Image, tile: int | None = None, overlap: float = 0.25,
          edge_px: float = 2.0) -> list[Row]:
    """Run the model on the whole photo and on each piece; return merged boxes as fractions
    of the whole photo.

    A box from a piece that touches an inner cut edge (not the photo's own edge) is a pest
    cut in half; it is dropped, because the overlapping neighbour piece or the whole-photo
    pass sees that pest whole.
    """
    w, h = img.size
    tile = tile or auto_tile(w, h)
    rows: list[Row] = list(run(img))
    pieces = windows(w, h, tile, overlap)
    if len(pieces) > 1:
        for x0, y0, x1, y1 in pieces:
            pw, ph = x1 - x0, y1 - y0
            crop = img.crop((x0, y0, x1, y1))
            for bx1, by1, bx2, by2, cls, conf in run(crop):
                px1, py1, px2, py2 = bx1 * pw, by1 * ph, bx2 * pw, by2 * ph
                cut = ((px1 <= edge_px and x0 > 0) or (py1 <= edge_px and y0 > 0)
                       or (px2 >= pw - edge_px and x1 < w) or (py2 >= ph - edge_px and y1 < h))
                if cut:
                    continue
                rows.append(((x0 + px1) / w, (y0 + py1) / h, (x0 + px2) / w, (y0 + py2) / h, int(cls), float(conf)))
    return merge(rows)
