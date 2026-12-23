"""PestBlaster live view: the same detect server as serve.py, plus a web page
that shows the camera's latest photo with labelled boxes around each pest.

Put this file in PestBlaster\\training\\ and run (instead of serve.py):
    python training/live_view.py --model training/models/best.pt
Then open  http://localhost:8000/view  in the laptop's browser.

The ESP32 keeps posting photos to http://<laptop IP>:8000/detect exactly as before
(same reply format as serve.py). Every photo it sends shows up on the page.
You can also pick a photo on the page to test without the camera.

Person and object filter (7 Dec): a second small YOLO model trained on 80 everyday things
(COCO: person, cell phone, cup, bottle, chair, keyboard ...) also looks at every photo.
  - A person in view (--person-conf, default 0.5): every looper / armyworm / aphid box is removed,
    so the ESP32 never aims or sprays while someone is in front of the camera. Keep people out of
    the frame when you show the pest cards. other_insect boxes stay (never sprayed anyway).
  - A pest box that sits on another object (overlap >= --object-iou) is removed, so a phone or
    a cup is never called a pest.
First run downloads yolo11n.pt (5 MB, needs internet once). On the Pi, export it to NCNN for speed
(yolo export model=yolo11n.pt format=ncnn) and pass --objects-model yolo11n_ncnn_model.
--no-object-filter turns all of this off.

Far pests (23 Dec): the photo is also checked in zoomed-in pieces (see tiling.py and serve.py).
--tile off turns it off. The reply to the ESP32 keeps the same format as before.
"""
from __future__ import annotations

import argparse
import io
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CLASSES, ROOT  # noqa: E402
from serve import add_tile_args, create_app, yolo_predictor  # noqa: E402

from fastapi.responses import HTMLResponse, Response  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

NAMES = {"looper": "Looper", "armyworm_cutworm": "Armyworm / cutworm", "aphid_colony": "Aphid colony",
         "other_insect": "Other insect - no spray"}
COLORS = {"looper": (232, 72, 85), "armyworm_cutworm": (255, 159, 28), "aphid_colony": (46, 196, 182),
          "other_insect": (120, 120, 120)}
STATE = {"jpg": None, "count": 0, "time": None, "finds": [], "history": []}
OTHER_ID = CLASSES.index("other_insect") if "other_insect" in CLASSES else len(CLASSES)


def font(size: int):
    for name in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def object_finder(model_path: str, imgsz: int, conf: float):
    """Everyday objects from a COCO-pretrained YOLO: list of (x1, y1, x2, y2, name) as fractions."""
    from ultralytics import YOLO

    model = YOLO(model_path, task="detect")

    def objects(img: Image.Image):
        res = model.predict(img, imgsz=imgsz, conf=conf, verbose=False)[0]
        names = res.names
        return [(*xy, names[int(c)], float(p)) for xy, c, p in
                zip(res.boxes.xyxyn.tolist(), res.boxes.cls.tolist(), res.boxes.conf.tolist())]
    return objects


def draw(img: Image.Image, rows: list, faces: list = (), objects: list = ()) -> bytes:
    img = img.copy()
    d = ImageDraw.Draw(img)
    w, h = img.size
    lw = max(3, w // 200)
    f = font(max(16, w // 32))
    for x1, y1, x2, y2, name in objects:
        d.rectangle((x1 * w, y1 * h, x2 * w, y2 * h), outline=(170, 170, 255), width=max(1, lw // 2))
        d.text((x1 * w + 6, y2 * h - 30), f"{name} - not a pest", fill=(170, 170, 255), font=f)
    for x1, y1, x2, y2 in faces:
        d.rectangle((x1 * w, y1 * h, x2 * w, y2 * h), outline=(60, 120, 255), width=lw)
        d.text((x1 * w + 6, y1 * h + 4), "Person - no spray", fill=(60, 120, 255), font=f)
    for x1, y1, x2, y2, cls, conf in rows:
        pest = CLASSES[int(cls)]
        col = COLORS.get(pest, (80, 200, 80))
        box = (x1 * w, y1 * h, x2 * w, y2 * h)
        d.rectangle(box, outline=col, width=lw)
        label = f"{NAMES.get(pest, pest)} {conf:.0%}"
        tb = d.textbbox((0, 0), label, font=f)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        ty = box[1] - th - 10 if box[1] - th - 10 > 0 else box[1]
        d.rectangle((box[0], ty, box[0] + tw + 12, ty + th + 10), fill=col)
        d.text((box[0] + 6, ty + 3), label, fill=(255, 255, 255), font=f)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    return out.getvalue()


PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PestBlaster live view</title><style>
body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#0f1f17;color:#eaf5ee}
header{display:flex;justify-content:space-between;align-items:center;padding:14px 22px;background:#1d5a36}
h1{font-size:22px;margin:0} #st{font-size:14px;opacity:.85}
main{display:grid;grid-template-columns:minmax(0,3fr) minmax(260px,1fr);gap:18px;padding:18px 22px}
#pic{width:100%;max-height:calc(100vh - 110px);border-radius:12px;background:#000;min-height:300px;object-fit:contain}
.card{background:#173326;border-radius:12px;padding:14px 16px;margin-bottom:14px}
#now{font-size:26px;font-weight:700} .row{display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid #24493a;font-size:14px}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
label{font-size:13px;opacity:.8} @media(max-width:800px){main{grid-template-columns:1fr}}
</style></head><body>
<header><h1>PestBlaster · live pest check</h1><span id="st">waiting for the camera...</span></header>
<main><div><img id="pic" alt="Latest camera photo with pest boxes"></div>
<div><div class="card"><div style="font-size:13px;opacity:.8">Latest photo</div><div id="now">No photo yet</div><div id="det"></div></div>
<div class="card"><div style="font-size:13px;opacity:.8;margin-bottom:6px">Recent finds</div><div id="hist"></div></div>
<div class="card"><label>Test with a photo (no camera needed)</label><br><input type="file" id="f" accept="image/*"></div>
<div class="card" style="font-size:13px">
<span class="dot" style="background:#e84855"></span>Looper<br><span class="dot" style="background:#ff9f1c"></span>Armyworm / cutworm<br><span class="dot" style="background:#2ec4b6"></span>Aphid colony</div></div></main>
<script>
let last=-1;
async function tick(){try{const s=await (await fetch('/state')).json();
 if(s.count!==last){last=s.count;document.getElementById('pic').src='/last.jpg?n='+s.count;
  document.getElementById('now').textContent=s.finds.length?s.finds[0]:'No pest found';
  document.getElementById('det').innerHTML=s.finds.slice(1).map(x=>'<div>'+x+'</div>').join('');
  document.getElementById('hist').innerHTML=s.history.map(h=>'<div class="row"><span>'+h[1]+'</span><span>'+h[0]+'</span></div>').join('')||'<div style="opacity:.6">none yet</div>';}
 document.getElementById('st').textContent=s.count?('photos checked: '+s.count+' · last at '+s.time):'waiting for the camera...';
}catch(e){document.getElementById('st').textContent='server not reachable';}}
setInterval(tick,700);tick();
document.getElementById('f').onchange=async e=>{const file=e.target.files[0];if(!file)return;
 await fetch('/detect',{method:'POST',body:await file.arrayBuffer()});tick();};
</script></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=os.environ.get("PB_MODEL", str(ROOT / "models" / "best.pt")))
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--min-conf", type=float, default=0.2, help="lowest score sent back to the ESP32 (it applies its own cut-off)")
    ap.add_argument("--show-conf", type=float, default=0.6, help="lowest score drawn on the page (0.6 since 6 Dec: hides weak guesses such as faces)")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    add_tile_args(ap)
    ap.add_argument("--no-object-filter", action="store_true", help="do not remove pest boxes that are everyday objects")
    ap.add_argument("--objects-model", default="yolo11n.pt", help="COCO model for the object filter (Pi: yolo11n_ncnn_model)")
    ap.add_argument("--object-conf", type=float, default=0.4, help="how sure the object model must be (default 0.4)")
    ap.add_argument("--object-iou", type=float, default=0.4, help="pest box overlapping an object this much is removed")
    ap.add_argument("--person-conf", type=float, default=0.5, help="a person this sure puts every spray on hold")
    a = ap.parse_args()

    base, info = yolo_predictor(a.model, a.imgsz, a.min_conf, a.tile, a.tile_overlap)
    find_objects = None if a.no_object_filter else object_finder(a.objects_model, a.imgsz, a.object_conf)
    info["object_filter"] = find_objects is not None

    def predict(img: Image.Image):
        rows = list(base(img))
        objects = find_objects(img) if find_objects and rows else []
        faces = [o[:4] for o in objects if o[4] == "person" and o[5] >= a.person_conf]
        objects = [o[:5] for o in objects]
        hit = []
        if faces:  # a person is in view: never aim or spray at anything in this photo
            rows = [r for r in rows if int(r[4]) == OTHER_ID]
        if objects:  # a "pest" that is really a phone, cup, person ... is not a pest
            keep = []
            for r in rows:
                o = next((o for o in objects if iou(r[:4], o[:4]) >= a.object_iou), None)
                (hit if o else keep).append(o or r)
            rows = keep
        shown = [r for r in rows if r[5] >= a.show_conf]
        STATE["jpg"] = draw(img, shown, faces, hit)
        STATE["count"] += 1
        STATE["time"] = time.strftime("%H:%M:%S")
        STATE["finds"] = (["Person in view - spray on hold"] if faces else []) + \
            [f"{o[4]} - not a pest" for o in hit] + \
            [f"{NAMES.get(CLASSES[int(r[4])], CLASSES[int(r[4])])} {r[5]:.0%}" for r in sorted(shown, key=lambda r: -r[5])][:10]
        for t in reversed(STATE["finds"]):
            STATE["history"].insert(0, (STATE["time"], t))
        del STATE["history"][12:]
        return rows

    app = create_app(predict, info)

    @app.get("/view", response_class=HTMLResponse)
    def view() -> str:
        return PAGE

    @app.get("/state")
    def state() -> dict:
        return {k: STATE[k] for k in ("count", "time", "finds", "history")}

    @app.get("/last.jpg")
    def last() -> Response:
        if STATE["jpg"] is None:
            return Response(status_code=204)
        return Response(STATE["jpg"], media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    import uvicorn
    print("Tiling for far pests:", info["tiling"])
    print("Person + object filter:", f"ON ({a.objects_model})" if find_objects else "OFF")
    print(f"Live view: open http://localhost:{a.port}/view   (ESP32 posts to http://<this laptop IP>:{a.port}/detect)")
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
