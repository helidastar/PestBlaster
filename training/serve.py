"""Model server for the PestBlaster app. The app uses it when DETECTOR=http.

    python training/serve.py --model training/models/best.pt           # port 8000
    python training/serve.py --roboflow pest-detection-qbalv/3          # Roboflow-hosted model (roboflow_detector.py)
    # then in .env.local:  DETECTOR=http  and  DETECTOR_URL=http://localhost:8000/detect

POST /detect   body = raw JPEG/PNG bytes
               reply = {"detections": [{"pest", "confidence", "bbox": {x, y, w, h}}], ...}
               Box values are fractions of the photo (0-1), origin top-left, the same
               contract as src/lib/detector/http.ts.
GET  /health   model file, classes, image size and tiling.

Far pests (23 Dec): by default the photo is also checked in zoomed-in, overlapping pieces
(tiling.py), so a pest far from the camera is shown to the model larger. --tile off turns
it off; --tile 400 sets the piece size in photo pixels.

Runs on the team laptop or the field-test PC (a normal CPU is enough for YOLO11n).
"""
from __future__ import annotations

import argparse
import io
import os
import sys
import time
from pathlib import Path
from typing import Callable, Iterable, Sequence

from fastapi import FastAPI, HTTPException, Request
from PIL import Image, ImageOps, UnidentifiedImageError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CLASSES, OTHER_INSECT, ROOT, TARGET_PESTS  # noqa: E402
from tiling import tiled  # noqa: E402

# (image) -> rows of (x1, y1, x2, y2 as fractions, class id, confidence)
Predict = Callable[[Image.Image], Iterable[tuple[float, float, float, float, int, float]]]


def check_names(names: dict[int, str] | Sequence[str]) -> None:
    """The model's class list must be ours, in our order.

    A model trained before other_insect was added (only the 3 target pests) is still
    accepted: its class ids 0-2 mean the same thing, it just never answers other_insect.
    """
    got = [names[k] for k in sorted(names)] if isinstance(names, dict) else list(names)
    if got == TARGET_PESTS:
        print(f"Note: this model knows only {TARGET_PESTS}, not {OTHER_INSECT}. "
              "Other insects may be named as one of the pests until it is retrained.")
        return
    if got != CLASSES:
        raise SystemExit(f"Model classes {got} do not match {CLASSES}. Was it trained on the prepared dataset?")


def to_detections(rows: Iterable[tuple[float, float, float, float, int, float]]) -> list[dict]:
    out = []
    for x1, y1, x2, y2, cls, conf in rows:
        if not 0 <= int(cls) < len(CLASSES):
            continue
        x1, y1 = max(0.0, float(x1)), max(0.0, float(y1))
        x2, y2 = min(1.0, float(x2)), min(1.0, float(y2))
        if x2 <= x1 or y2 <= y1:
            continue
        out.append({
            "pest": CLASSES[int(cls)],
            "confidence": round(float(conf), 4),
            "bbox": {"x": round(x1, 4), "y": round(y1, 4), "w": round(x2 - x1, 4), "h": round(y2 - y1, 4)},
        })
    return sorted(out, key=lambda d: -d["confidence"])


def create_app(predict: Predict, info: dict) -> FastAPI:
    app = FastAPI(title="PestBlaster model server")

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, **info}

    @app.post("/detect")
    async def detect(request: Request) -> dict:
        body = await request.body()
        if not body:
            raise HTTPException(400, "Send the photo bytes as the request body.")
        try:
            img = ImageOps.exif_transpose(Image.open(io.BytesIO(body))).convert("RGB")
        except (UnidentifiedImageError, OSError):
            raise HTTPException(400, "The body is not a JPEG or PNG photo.")
        start = time.perf_counter()
        detections = to_detections(predict(img))
        return {"detections": detections, "ms": round((time.perf_counter() - start) * 1000, 1)}

    return app


def parse_tile(value: str) -> int | None:
    """'auto' -> 0 (size picked from the photo), 'off' -> None, '400' -> 400 px."""
    v = str(value).strip().lower()
    if v in ("off", "none", "no", "0"):
        return None
    if v == "auto":
        return 0
    n = int(v)
    if n < 64:
        raise argparse.ArgumentTypeError("--tile must be auto, off or a size of at least 64 px")
    return n


def with_tiles(run: Predict, tile: int | None, overlap: float) -> Predict:
    """Wrap a whole-photo predictor so it also checks zoomed-in pieces (tile None = off)."""
    if tile is None:
        return run
    return lambda img: tiled(run, img, tile or None, overlap)


def yolo_predictor(model_path: str, imgsz: int, min_conf: float,
                   tile: int | None = None, overlap: float = 0.25) -> tuple[Predict, dict]:
    from ultralytics import YOLO

    model = YOLO(model_path, task="detect")
    check_names(model.names)

    def whole(img: Image.Image):
        res = model.predict(img, imgsz=imgsz, conf=min_conf, verbose=False)[0]
        boxes = res.boxes
        return [(x1, y1, x2, y2, int(cls), conf) for (x1, y1, x2, y2), cls, conf in
                zip(boxes.xyxyn.tolist(), boxes.cls.tolist(), boxes.conf.tolist())]

    tiling = "off" if tile is None else ("auto" if tile == 0 else f"{tile} px")
    return with_tiles(whole, tile, overlap), {"model": str(model_path), "classes": CLASSES, "image_size": imgsz,
                                             "min_confidence": min_conf, "tiling": tiling, "tile_overlap": overlap}


def add_tile_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--tile", type=parse_tile, default=parse_tile(os.environ.get("PB_TILE", "auto")),
                    help="far-pest tiling: auto (default), off, or piece size in photo pixels")
    ap.add_argument("--tile-overlap", type=float, default=0.25, help="share of a piece its neighbour also covers (default 0.25)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=os.environ.get("PB_MODEL", str(ROOT / "models" / "best.pt")))
    ap.add_argument("--imgsz", type=int, default=int(os.environ.get("PB_IMGSZ", 640)))
    # Low on purpose: the app applies the grower's own threshold ("Only spray when at least ...% sure").
    ap.add_argument("--min-conf", type=float, default=float(os.environ.get("PB_MIN_CONF", 0.2)))
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    add_tile_args(ap)
    ap.add_argument("--roboflow", metavar="MODEL_ID", help="use a Roboflow-hosted model instead, e.g. pest-detection-qbalv/3 (needs ROBOFLOW_API_KEY and internet)")
    a = ap.parse_args()

    import uvicorn

    if a.roboflow:
        from roboflow_detector import roboflow_predictor

        predict, info = roboflow_predictor(a.roboflow, a.min_conf)
    else:
        if not Path(a.model).exists():
            raise SystemExit(f"Model file {a.model} not found. Download best.pt from the Colab run into training/models/.")
        predict, info = yolo_predictor(a.model, a.imgsz, a.min_conf, a.tile, a.tile_overlap)
    print(f"Tiling for far pests: {info.get('tiling', 'off')}")
    print(f"Serving {info['model']} on http://{a.host}:{a.port}/detect")
    uvicorn.run(create_app(predict, info), host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
