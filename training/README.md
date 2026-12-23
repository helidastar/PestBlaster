# Training the PestBlaster Pest Detector

How to collect and label photos, build the dataset, train the model in Google Colab, and connect it to the app.
Everything here is free: public datasets, our own photos, Google Colab or Kaggle, and the team laptop.

**Related:** notebook → [`pestblaster_detector_colab.ipynb`](pestblaster_detector_colab.ipynb) · plan and targets → [documentation, Appendix C](../docs/DOCUMENTATION.md#appendix-c--pest-detection-model-plan)

## How the pieces fit

```
photos (public + ours) ──label──▶ training/raw/
        │  python training/prepare_dataset.py --zip
        ▼
training/dataset.zip ──upload──▶ Google Drive ──▶ Colab notebook (T4 GPU) ──▶ best.pt + metrics
                                                                                   │ download
                                                                                   ▼
ESP32-S3 turret ──photo──▶ Next.js app (DETECTOR=http) ──▶ training/serve.py (best.pt) on the laptop
```

The model is a **YOLO object detector** (YOLO11n). A classifier would only say *which* pest is in the photo; the turret also needs *where* it is, to aim. YOLO returns a box per pest, and the app aims at the box center.

| Class id | Name | Label rule |
|---|---|---|
| 0 | `looper` | One box per looper, including the arched part |
| 1 | `armyworm_cutworm` | One box per larva, tight around the body |
| 2 | `aphid_colony` | One box around each **group** of aphids (not one per aphid). A single isolated aphid gets its own box. Public datasets that box every aphid are joined into colony boxes by `prepare_dataset.py` (`--aphid-gap`, default 1 aphid-width). |
| 3 | `other_insect` | One box per insect or bug that is **not** one of the three pests: ladybug, bee, ant, fly, beetle, grasshopper, cricket, cockroach, spider. The app shows "Other insect – not a target pest, no spray" and the turret never sprays it. Do not use it for eggs, droppings, leaf damage or disease. |

Classes 0–2 must match `PEST_TYPES` in `src/lib/pests.ts` and class 3 `NON_TARGET` (a test checks this). Without class 3 the model can only answer one of the three pests, so it calls any insect it sees a pest (a cockroach came out as "Aphid colony 68%"). A model trained before class 3 was added still loads in `serve.py`; it just never answers `other_insect`.

## Setup (laptop, once)

Needs Python 3.10 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r training/requirements.txt
```

## 1. Where to get photos

Read each dataset's license before use; most allow academic use only, which fits a thesis. Always look at the photos, not just the labels: many public pest photos are from other crops or are close-ups on white backgrounds, unlike what the turret camera sees.

| Source | What to take | Notes |
|---|---|---|
| **Our own photos** (most important) | All three pests on real lettuce, leaf tops **and undersides**, at 10–20 cm, morning / noon / late afternoon | These match what the turret will see. Aim for at least half of the dataset. |
| [Roboflow Universe](https://universe.roboflow.com) | Search "aphid", "armyworm", "cutworm", "spodoptera", "cabbage looper", "caterpillar" | Many are already labeled with boxes. Export as **YOLOv8**. Check each dataset's license and class names. |
| [IP102](https://github.com/xpwu95/IP102) | Its detection subset has bounding boxes for 102 insect pests | Check its class list for aphids, loopers, armyworms and cutworms, and use only those. Academic use. |
| [iNaturalist](https://www.inaturalist.org) | Research-grade observations of *Spodoptera litura*, *Agrotis* spp., *Trichoplusia ni*, aphids | Real field photos, but no boxes: they must be labeled by us. `python training/fetch_inaturalist.py --per-class 300` downloads CC0 / CC BY photos (larvae only for the caterpillars) into `training/raw/inaturalist/<class>/` and writes `credits.csv` for the thesis. Upload them to Roboflow, label, export as YOLOv8 and add the export as a source. |
| **No-pest photos** | **Faces and hands at 0.5–1 m**, healthy lettuce, bite holes without a pest, water drops, soil, bird droppings, leaf veins, pots, the bench | Teaches the model when **not** to spray. Without them it calls a face a pest. Aim for about 10–20% of the dataset. The notebook adds three public CC BY 4.0 sets (healthy lettuce, lettuce leaves, faces) on top of our own; see section 3. |

### Taking our own photos
- Use the turret camera (OV5640) once it works; until then a phone at the same distance is fine.
- Name files `plantNN_<anything>.jpg`, for example `plant07_under_02.jpg`. Every photo of the same plant then stays in the same split, so the test score is honest.
- Take several angles of the same pest, not the same shot twice.
- Never put a pest on the leaf by hand for a photo without noting it; staged photos are fine but say so in the thesis.

### Labeling
Use [Roboflow](https://roboflow.com) (free, in the browser), [Label Studio](https://labelstud.io) or [CVAT](https://www.cvat.ai). Draw rectangles (not polygons) and export in **YOLO** format. Rules:
- Box the whole visible pest, tight, no big margins.
- Box a pest that is more than half visible; skip ones hidden almost completely under a leaf.
- When unsure which pest it is, leave it out rather than guess.
- Two people label; the third checks 10% of each person's photos.

**Target:** at least 300 boxes per pest (the script shows how many are missing). 1,000+ is better.

## 2. Build the dataset

1. Put each labeled export in its own folder under `training/raw/`, e.g. `training/raw/roboflow-aphids/`. No-pest photos go in their own folder, e.g. `training/raw/healthy-leaves/`.
2. Copy `training/sources.example.yaml` to `training/sources.yaml` and describe each folder: how its class names map to ours, which to drop, and which folder is no-pest photos.
3. Check first (writes nothing):
   ```bash
   python training/prepare_dataset.py --dry-run
   ```
4. Build it and make the zip for Colab:
   ```bash
   python training/prepare_dataset.py --zip
   ```

The script:
- renames source classes to ours and drops the others (a photo with only dropped classes is left out);
- keeps at most 1,500 photos that show only other insects (`--max-other-photos`), so they do not outnumber the pest photos;
- removes unreadable and tiny photos and broken labels;
- removes copies of the same photo with the same labels (resized or re-saved copies too), keeping the largest; copies with **different** labels are all kept and listed for you to check;
- shrinks photos to 1280 px on the longest side (`--max-size`);
- splits **70 / 20 / 10** into train / val / test, keeping each plant (the `group` in `sources.yaml`) in one split;
- remembers every photo's split in `training/dataset/manifest.json`, so when you add photos later, test photos **stay** in test.

`training/raw/`, `training/dataset/`, `dataset.zip`, `training/runs/` and `training/models/` are git-ignored. Share photos through Google Drive, not the repository.

## 3. Train in Colab or Kaggle

The notebook [`pestblaster_detector_colab.ipynb`](pestblaster_detector_colab.ipynb) runs on both and finds out which one by itself. Use **Kaggle** when Colab says *"Cannot connect to GPU backend ... usage limits"*: Kaggle gives about 30 GPU hours a week and up to 12 hours per run.

The dataset comes one of two ways (`DATA_SOURCE` in the notebook's step 1):
- **`'roboflow'` (default):** the notebook downloads our Roboflow copies of the public datasets (looper, armyworm/cutworm and aphid photos; CC BY 4.0, one MIT; listed in `ROBOFLOW_SOURCES`), runs `prepare_dataset.py` with `sources.example.yaml`, and saves `dataset.zip` and `manifest.json` next to the runs, so the test photos stay the same in later runs. It needs the Roboflow private API key as a secret named `ROBOFLOW_API_KEY` (steps below). Never paste the key into a cell.
- **No-pest photos** come with the `'roboflow'` option too: three public Roboflow Universe sets (healthy lettuce, lettuce leaves with diseases, people's faces; all CC BY 4.0, newest version, capped by `max_photos` in `sources.example.yaml`) plus **our own** no-pest photos. Put ours in `MyDrive/pestblaster/no-pest/` (Colab), or upload the folder as a Kaggle dataset whose name contains `no-pest` (for example `pestblaster-no-pest`) and add it with **Add Input** (Kaggle). The notebook prints how many it found. Step 5 then reports how many no-pest test photos would still be sprayed (`false_spray_on_no_pest_photos` in `metrics.json`).
- **`'saved_zip'`** (old name `'drive_zip'`): use a `dataset.zip` you built with `prepare_dataset.py --zip`. Colab: upload it to `MyDrive/pestblaster/dataset.zip`. Kaggle: upload it as a Kaggle dataset and add it with **Add Input**.

### Colab
1. Open the notebook in Colab (File → Open notebook → GitHub, or upload it).
2. Add the secret once: key icon on the left → **Add new secret** → name `ROBOFLOW_API_KEY`, paste the key, turn on **Notebook access**.
3. `Runtime → Change runtime type → T4 GPU`, then `Runtime → Run all`.

Results go to `MyDrive/pestblaster/runs/<date-time>/`.

### Kaggle
1. **Account (once):** sign up at kaggle.com, then **Settings → Phone verification**. Without it Kaggle gives no GPU and no Internet.
2. **Notebook:** **Create → New Notebook → File → Import Notebook**, and give it the GitHub link of `training/pestblaster_detector_colab.ipynb` (or upload the file).
3. **Session options** (right panel): **Accelerator → GPU T4 x2**, **Internet → on**. Do not pick P100: Kaggle's newer PyTorch no longer supports it. The notebook trains on one of the two T4s (see `USE_ALL_GPUS`).
4. **Secret (once):** **Add-ons → Secrets → Add secret**, label `ROBOFLOW_API_KEY`, paste the key, then tick the box next to it so this notebook can use it.
5. **Our no-pest photos:** **Create → New Dataset**, name it `pestblaster-no-pest`, upload the photos, then **Add Input** it to the notebook.
6. **To keep the same test photos as the Colab runs:** upload `MyDrive/pestblaster/manifest.json` as a Kaggle dataset (**Create → New Dataset**) and add it to the notebook with **Add Input**. Without it the notebook warns and makes a new split, so the scores are not comparable with earlier runs.
7. **Run:** **Save Version → Save & Run All (Commit) → Save**. You can close the browser; it runs on Kaggle. Watch it under **View Active Events**.
8. **Results:** open the finished version → **Output** tab → `pestblaster/runs/<date-time>/`.

### When a run stops part-way (resume)
YOLO saves `train/weights/last.pt` after every epoch. With `RESUME = 'auto'` (default) the notebook looks for the newest run whose `last.pt` is not finished, continues it from the next epoch, and reuses the `dataset.zip` saved with it so it trains on the same photos.
- **Colab:** wait until a GPU is free again and `Run all`. The run is already in Drive.
- **Kaggle, after its 12-hour limit:** the notebook stops itself after 11 hours (`TIME_LIMIT_HOURS`), right after an epoch is saved. Click **Edit**, **Add Input → Your Work → Notebooks →** this notebook (its last version's output), then **Save & Run All** again.
- **A Colab run continued on Kaggle:** zip `MyDrive/pestblaster/runs/<date-time>/` together with `MyDrive/pestblaster/dataset.zip` and `manifest.json`, upload them as one Kaggle dataset, add it with **Add Input**, and **Save & Run All**. The notebook copies the run into `/kaggle/working` and points the checkpoint at the Kaggle folders.
- To start a fresh run instead, set `RESUME = False`.

It checks the dataset, trains YOLO11n (up to 150 epochs, stopping early when it stops improving), evaluates on the **locked test split**, suggests a confidence threshold, and saves everything to `runs/<date-time>/` (in Drive or in the Kaggle Output):

| File | What it is |
|---|---|
| `export/best.pt` | The trained model (for `serve.py`) |
| `export/best.onnx` | Same model in ONNX format |
| `export/model_card.json` | Dataset counts, settings and test results of this run |
| `metrics.json` | Test precision, recall and mAP per pest |
| `test/confusion_matrix.png`, `train/results.png` | Charts for the thesis |

A run of about 1,000 photos takes roughly 20–40 minutes on the free T4; the full public dataset takes several hours.

To change the notebook, edit `training/build_notebook.py` and run `python training/build_notebook.py`, so changes are readable in pull requests.

## 4. Connect the model to the app

On the team laptop (or the field-test PC):

1. Put the downloaded `best.pt` in `training/models/best.pt`.
2. Start the model server:
   ```bash
   python training/serve.py --model training/models/best.pt
   ```
3. In `.env.local` set:
   ```
   DETECTOR=http
   DETECTOR_URL=http://localhost:8000/detect
   ```
4. Restart the app (`npm run dev` or `npm start`).
5. With no turret yet, feed it real photos through the simulator:
   ```bash
   npm run simulate -- --photos training/dataset/images/test
   ```
   The drawn cartoon leaves only work with `DETECTOR=simulated`.

The server keeps every detection at 20% confidence or higher; the app's own setting ("Only spray when at least …% sure") decides when to spray. Set that from the threshold the notebook or `evaluate.py` suggests.

### Before our model is trained: a Roboflow-hosted model
`pest-detection-qbalv/3` on Roboflow can stand in for our model, through the same `/detect` connection, so the app does not change.

1. Get the API key at https://app.roboflow.com/settings/api and keep it out of the repo (an environment variable only; the key is sent in the `Authorization: Bearer` header, never in the URL).
2. Try one photo. It prints the Roboflow class names and what the app would get:
   ```bash
   export ROBOFLOW_API_KEY=...          # Windows PowerShell: $env:ROBOFLOW_API_KEY="..."
   python training/roboflow_detector.py photo.jpg
   ```
3. Serve it, then do steps 3-5 above:
   ```bash
   python training/serve.py --roboflow pest-detection-qbalv/3
   ```

This model has 19 general classes (Aphid, Caterpillar, Moth, Beetle, Ant, …). Aphid counts as aphid colony and Caterpillar as armyworm/cutworm, because it cannot tell a looper from an armyworm. Roboflow class names are mapped to ours in `CLASS_PATTERNS` in `roboflow_detector.py` (looper, armyworm/cutworm, aphid); other insects (ladybug, beetle, bee, ant, fly, moth, ...) become `other_insect`, and anything else is dropped. If step 2 shows one of our pests as "dropped", add its name there. It needs internet, so on the Pi it only works with the pocket Wi-Fi router, and each photo takes a round trip to Roboflow. Use it for demos and testing, not for the response-time test.

## 5. Measure it (testing strategy B.1)

With `serve.py` running:

```bash
python training/evaluate.py --url http://localhost:8000/detect
```

It sends every test photo through the same HTTP connection the app uses and reports, per pest: precision, recall, F1 at every threshold from 0.20 to 0.95, sprays on no-pest photos, aim error (distance between the predicted and true pest center), and time per photo. Results go to `training/runs/eval-<date-time>.json`.

### Far pests, small pests and any angle

A pest far from the camera covers only a few pixels after the photo is shrunk to 640 px, and the
model misses anything under about 10-15 px. Three things handle this:

1. **Tiling in the detect server** (`tiling.py`, on by default in `serve.py` and `live_view.py`).
   The photo is checked whole and also in overlapping, zoomed-in pieces; the boxes are merged.
   A 640x480 photo = 4 pieces + the whole photo = 5 model runs (about 0.3 s on the Pi 5 with NCNN).
   `--tile off` turns it off, `--tile 400` sets the piece size.
2. **Training changes** (`AUGMENT` in the notebook): any turn (`degrees=180`), sizes from 10% to
   190% (`scale=0.9`), slanted camera (`perspective`), darker and brighter light. Needs a retrain.
3. **A bigger photo from the camera** (ESP32 `FRAMESIZE_UXGA`, 1600x1200) gives the pieces real
   detail instead of enlarged pixels.

Measure it with the far test: `--far 2` and `--far 3` make every pest look 2x and 3x farther away.

```bash
python training/evaluate.py --far 1
python training/evaluate.py --far 2
python training/evaluate.py --far 3
```

The notebook prints the same table (step 5b) for the whole photo and with tiles.

## 6. Record each run

Copy `metrics.json`, `model_card.json`, `test/confusion_matrix.png`, `train/results.png` and the `evaluate.py` result into `docs/training-runs/<date>/`, and add a row to [`docs/training-runs/README.md`](../docs/training-runs/README.md) with what changed since the last run.

## 7. Check the pipeline without real photos

`make_smoke_dataset.py` draws cartoon leaves and pests to test the tools end to end. A model trained on it is useless on real photos.

```bash
python training/make_smoke_dataset.py --out /tmp/smoke
python training/prepare_dataset.py --raw /tmp/smoke/raw --sources /tmp/smoke/sources.yaml --out /tmp/smoke/dataset
```

Run the tests with `python -m pytest training/tests`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Class names/order ... do not match` in Colab or Kaggle | The zip was not built by `prepare_dataset.py`. Rebuild it. |
| `The test split is empty` | Too few plants/photos. Add photos, or check the `group` pattern isn't putting everything in one group. |
| Recall for `looper` much lower than the others | Expected (they blend into the leaf). Add more looper photos, especially close-ups on lettuce. |
| Many sprays on no-pest photos | Add more no-pest photos (holes, water drops) and raise the app's threshold. |
| `serve.py`: model classes do not match | The model was trained on a different class list. Retrain from the prepared dataset. |
| App shows an error with `DETECTOR=http` | Is `serve.py` running? Open http://localhost:8000/health. The simulator needs `--photos` with a real model. |
| Kaggle: `No internet` or no GPU in the list | The account is not phone-verified, or Internet is off in Session options. |
| Kaggle: `Add the Kaggle secret ROBOFLOW_API_KEY` | Add-ons → Secrets: add it **and** tick its box for this notebook. |
| `cannot be continued (it is a finished run ...)` | That run already finished. Set `RESUME = False` to start a new one. |
