"""Writes pestblaster_detector_colab.ipynb (runs on Colab and Kaggle) from the cells below.

Edit the cells here, then run:  python training/build_notebook.py
Keeping the source as plain Python makes notebook changes easy to review in pull requests.
"""
import json
from pathlib import Path

CELLS: list[tuple[str, str]] = [
    ("markdown", """# PestBlaster — Pest Detector Training (Colab or Kaggle)

Trains a small **YOLO** object detector to find the three lettuce pests and draw a box around each one,
so the turret knows where to aim. The trained model is then served to the PestBlaster app through
`DETECTOR=http` (see `training/README.md`, section 5).

| Class id | Name |
|---|---|
| 0 | `looper` |
| 1 | `armyworm_cutworm` |
| 2 | `aphid_colony` |
| 3 | `other_insect` (any insect that is not one of the three pests; never sprayed) |

The same notebook runs on **Google Colab** and on **Kaggle**; it finds out which one by itself.

**Before you start on Colab**
1. `Runtime → Change runtime type → T4 GPU`
2. Add your Roboflow private API key once as a Colab secret: key icon on the left → **Add new secret** →
   name `ROBOFLOW_API_KEY`, paste the key, turn on **Notebook access**. Never paste the key into a cell.
3. `Runtime → Run all`. Everything is saved to `MyDrive/pestblaster/`.

**Before you start on Kaggle** (full steps in `training/README.md`, section 3)
1. Your Kaggle account must be phone-verified (needed for GPU and Internet).
2. Right panel → **Session options**: Accelerator **GPU T4 x2**, **Internet on**.
3. **Add-ons → Secrets** → add `ROBOFLOW_API_KEY` and tick it for this notebook.
4. Optional but recommended: our own no-pest photos (faces, hands, soil, healthy lettuce) as a dataset
   whose name contains `no-pest`, added with **Add Input**. (Colab: put them in `MyDrive/pestblaster/no-pest/`.)
5. **Save Version → Save & Run All (Commit)**. Everything is saved to `/kaggle/working/pestblaster/`
   and shows up in the version's **Output** tab.

**If a run stops part-way** (Colab GPU limit, Kaggle 12-hour limit) just run the notebook again:
with `RESUME = 'auto'` it continues the unfinished run from its last saved epoch (`last.pt`).
On Kaggle, first add the stopped version's output (or your Drive `runs/<date-time>` folder uploaded
as a Kaggle dataset) with **Add Input**."""),

    ("markdown", "## 1. Settings"),
    ("code", """import os, sys

# Where is this running?
IN_COLAB = 'google.colab' in sys.modules
IN_KAGGLE = os.path.isdir('/kaggle/working')
PLATFORM = 'colab' if IN_COLAB else 'kaggle' if IN_KAGGLE else 'local'

DATA_SOURCE = 'roboflow'    # 'roboflow' = download and build here; 'saved_zip' = use a dataset saved before
RESUME = 'auto'             # 'auto' = continue the newest unfinished run if there is one;
                            # False = always start a new run; or the path of a last.pt to continue
REPO_URL    = 'https://github.com/helidastar/PestBlaster.git'
REPO_BRANCH = 'feat/AI'

# Roboflow copies of the public datasets (all CC BY 4.0), downloaded in YOLOv8 format.
# Folder name -> (workspace, project, version). The folder names match training/sources.example.yaml.
ROBOFLOW_SOURCES = {
    'caterpillar-dataset':  ('charitys-workspace-mgd6i', 'caterpillar_dataset-szb9v', 1),
    'yolo-detection-lafjj': ('charitys-workspace-mgd6i', 'yolo_detection-lafjj-fjg3h', 1),
    'pest-s0hhq':           ('charitys-workspace-mgd6i', 'pest-s0hhq-kbpwv', 1),
    'lettuce-pests':        ('charitys-workspace-mgd6i', 'lettuce-pests-zbudd', 1),   # aphids on lettuce
    'uet-pest-detection':   ('charitys-workspace-mgd6i', 'pest-detection-v9gfo-fytaz', 1),
    'tobacco-cutworm':      ('charitys-workspace-mgd6i', 'tobacco-cutworm-upn9q', 1),
    'pests-ux2g8':          ('charitys-workspace-mgd6i', 'pests-ux2g8-oiudn', 1),
    'fall-armyworm':        ('charitys-workspace-mgd6i', 'fall-armyworm-ql9od', 1),
    'cruciferous-pest':     ('charitys-workspace-mgd6i', 'cruciferous-pest-ow04t', 1),   # outlines, read as boxes
    # No-pest photos (all labels ignored), so faces, hands and bare leaves are not called pests.
    # Downloaded straight from Roboflow Universe; version None = the newest version.
    'lettuce-healthy':       ('hydromac', 'lettuce-healthy', None),
    'leafy-vegetable-crops': ('tsqs-workspace', 'leafy-vegetable-crops', None),
    'faces':                 ('vibs', 'face-detection-mik1i-a1ujt', None),
}
# Our own no-pest photos (faces, hands, soil, healthy lettuce ...), copied to training/raw/own-no-pest/.
# Colab: put them in MyDrive/pestblaster/no-pest/. Kaggle: upload the folder as a dataset whose name
# contains "no-pest" and add it with Add Input.
BASE_MODEL = 'yolo11n.pt'   # small and fast; try 'yolo11s.pt' if accuracy is too low
EPOCHS     = 150
PATIENCE   = 30             # stop early when validation stops improving for this many epochs
IMGSZ      = 640
BATCH      = 16             # per GPU
SEED       = 42
# Training changes so the model also finds pests that are far, turned, tilted or in other light
# (23 Dec). Each photo is changed at random every epoch; the labels move with it.
AUGMENT = dict(
    degrees=180,          # any turn: a larva on a leaf can face any way when seen from above
    flipud=0.5, fliplr=0.5,
    scale=0.9,            # size 10%-190%: small = pest far from the camera (was 0.5 = 50%-150%)
    perspective=0.0005,   # camera looking at the bed at a slant, not straight down
    shear=5,
    translate=0.2,        # pest near the photo edge
    hsv_v=0.5, hsv_s=0.7, # darker / brighter, dull / strong colour (cloudy, shade, evening)
    mosaic=1.0, close_mosaic=10,  # 4 photos in one = more, smaller pests per photo; off for the last 10 epochs
)
USE_ALL_GPUS = False        # Kaggle 'GPU T4 x2': True trains on both GPUs, but then the time guard
                            # below cannot stop training safely. One GPU is the tested setting.
# Kaggle stops a version after 12 hours. Stop training cleanly before that, keeping last.pt,
# so the next version can continue it. (Not used on Colab, where Drive keeps last.pt anyway.)
TIME_LIMIT_HOURS = 11.0 if IN_KAGGLE else None

# Must match training/common.py CLASSES: PEST_TYPES in src/lib/pests.ts, then NON_TARGET.
EXPECTED_CLASSES = ['looper', 'armyworm_cutworm', 'aphid_colony', 'other_insect']
TARGET_PESTS = EXPECTED_CLASSES[:3]   # the recall target is checked for these only

# Acceptance targets from the documentation (Appendix C.3). Confirm them with the adviser.
TARGET_MAP50 = 0.70
TARGET_RECALL = 0.75

# Where results are saved, and a scratch folder for downloads.
# Colab: Google Drive, so it survives a disconnect. Kaggle: /kaggle/working, kept as the version's Output.
if IN_COLAB:
    SAVE_ROOT, WORK = '/content/drive/MyDrive/pestblaster', '/content'
elif IN_KAGGLE:
    SAVE_ROOT, WORK = '/kaggle/working/pestblaster', '/tmp/pestblaster'
else:  # laptop test run: settings come from environment variables
    SAVE_ROOT = os.path.abspath(os.environ.get('PB_OUT', 'runs'))
    WORK = os.path.join(SAVE_ROOT, 'work')
    EPOCHS = int(os.environ.get('PB_EPOCHS', EPOCHS))
    IMGSZ = int(os.environ.get('PB_IMGSZ', IMGSZ))
    BATCH = int(os.environ.get('PB_BATCH', BATCH))
    BASE_MODEL = os.environ.get('PB_BASE_MODEL', BASE_MODEL)
    RESUME = os.environ.get('PB_RESUME', RESUME)
    if os.environ.get('PB_TIME_LIMIT_HOURS'):
        TIME_LIMIT_HOURS = float(os.environ['PB_TIME_LIMIT_HOURS'])
if DATA_SOURCE == 'drive_zip':   # older name of the same option
    DATA_SOURCE = 'saved_zip'
if RESUME in ('False', 'false', 'no', ''):
    RESUME = False
DATASET_ZIP = os.path.join(SAVE_ROOT, 'dataset.zip')
MANIFEST    = os.path.join(SAVE_ROOT, 'manifest.json')   # keeps test photos in test across runs
OUT_ROOT    = os.path.join(SAVE_ROOT, 'runs') if PLATFORM != 'local' else SAVE_ROOT
print(PLATFORM, '| epochs', EPOCHS, '| image size', IMGSZ, '| saving to', SAVE_ROOT)"""),

    ("markdown", """## 2. Install YOLO, find an unfinished run, get the dataset
If an unfinished run is found, the dataset saved with it is reused so the run continues on the same photos."""),
    ("code", """import glob, shutil, subprocess, time, zipfile

def need_internet():
    try:
        import urllib.request
        urllib.request.urlopen('https://pypi.org', timeout=10)
    except Exception:
        raise RuntimeError('No internet. Kaggle: right panel > Session options > Internet on '
                           '(the account must be phone-verified), then run again.')

if PLATFORM != 'local':
    need_internet()
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'ultralytics'], check=True)
if IN_COLAB:
    from google.colab import drive
    drive.mount('/content/drive')
os.makedirs(OUT_ROOT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

import torch
import ultralytics  # noqa: F401  (needed to read YOLO checkpoints)

N_GPUS = torch.cuda.device_count()
if N_GPUS == 0 and PLATFORM != 'local':
    raise RuntimeError('No GPU. Colab: Runtime > Change runtime type > T4 GPU. '
                       'Kaggle: Session options > Accelerator > GPU T4 x2.')
if N_GPUS > 1 and USE_ALL_GPUS:
    DEVICE = list(range(N_GPUS))
    TIME_LIMIT_HOURS = None   # the guard runs in this process; multi-GPU training runs in another
    print('WARNING: training on', N_GPUS, 'GPUs; the time guard is off.')
else:
    DEVICE = 0 if N_GPUS else 'cpu'
TRAIN_BATCH = BATCH * (len(DEVICE) if isinstance(DEVICE, list) else 1)
if N_GPUS:
    print('GPU:', torch.cuda.get_device_name(0), 'x', N_GPUS, '| training on', DEVICE)

def kaggle_inputs(pattern):
    \"\"\"Files matching pattern under /kaggle/input (datasets and notebook outputs added with Add Input).\"\"\"
    return sorted(glob.glob(os.path.join('/kaggle/input', '**', pattern), recursive=True)) if IN_KAGGLE else []

def unfinished_epoch(last):
    \"\"\"Last finished epoch (0-based) stored in last.pt, or None when that run already finished.\"\"\"
    try:
        ckpt = torch.load(last, map_location='cpu', weights_only=False)
    except Exception as e:
        print('Skipping', last, '(cannot read it:', e, ')')
        return None
    epoch = ckpt.get('epoch', -1)  # YOLO sets -1 when training ends
    return epoch if epoch is not None and epoch >= 0 and ckpt.get('optimizer') is not None else None

def run_folder(last):
    \"\"\"<run>/train/weights/last.pt -> <run>, or None when last.pt is not in that layout.\"\"\"
    w = os.path.dirname(os.path.abspath(last))
    t = os.path.dirname(w)
    return os.path.dirname(t) if os.path.basename(w) == 'weights' and os.path.basename(t) == 'train' else None

RESUME_FROM, RUN_DIR = None, None
if RESUME:
    if RESUME == 'auto':
        found = glob.glob(os.path.join(OUT_ROOT, '*', 'train', 'weights', 'last.pt')) + kaggle_inputs('last.pt')
        # Newest first by run name (the date-time); copies in OUT_ROOT win over inputs of the same name.
        found.sort(key=lambda p: (os.path.basename(run_folder(p) or ''), p.startswith(OUT_ROOT)), reverse=True)
        found = [p for p in found if unfinished_epoch(p) is not None]
    else:
        found = [RESUME]
        if unfinished_epoch(RESUME) is None:
            raise RuntimeError(RESUME + ' cannot be continued (it is a finished run or not a YOLO last.pt).')
    if found:
        src = found[0]
        name = os.path.basename(run_folder(src) or '') or 'resumed-' + time.strftime('%Y%m%d-%H%M%S')
        RUN_DIR = os.path.join(os.path.abspath(OUT_ROOT), name)
        RESUME_FROM = os.path.join(RUN_DIR, 'train', 'weights', 'last.pt')
        if os.path.abspath(src) != RESUME_FROM:   # e.g. from /kaggle/input: copy to where we can write
            if run_folder(src):
                shutil.copytree(run_folder(src), RUN_DIR, dirs_exist_ok=True)
            else:
                os.makedirs(os.path.dirname(RESUME_FROM), exist_ok=True)
                shutil.copy(src, RESUME_FROM)
        print('Continuing unfinished run', RUN_DIR, 'from', src)
    else:
        print('No unfinished run found: starting a new one.')

def roboflow_key():
    if IN_COLAB:
        from google.colab import userdata
        try:
            return userdata.get('ROBOFLOW_API_KEY')
        except Exception:
            raise RuntimeError('Add the Colab secret ROBOFLOW_API_KEY (key icon on the left) and turn on Notebook access.')
    if IN_KAGGLE:
        from kaggle_secrets import UserSecretsClient
        try:
            return UserSecretsClient().get_secret('ROBOFLOW_API_KEY')
        except Exception:
            raise RuntimeError('Add the Kaggle secret ROBOFLOW_API_KEY: Add-ons > Secrets > Add secret, '
                               'then tick it so this notebook can use it.')
    return os.environ['ROBOFLOW_API_KEY']

def find_saved_dataset():
    \"\"\"A dataset saved by an earlier run: dataset.zip, or a folder with data.yaml (Kaggle unzips uploaded zips).\"\"\"
    if os.path.exists(DATASET_ZIP):
        return DATASET_ZIP
    if IN_COLAB:
        found = sorted(glob.glob('/content/drive/MyDrive/**/dataset*.zip', recursive=True))
        return found[0] if found else None
    found = kaggle_inputs('dataset*.zip')
    if found:
        return found[0]
    for y in kaggle_inputs('data.yaml'):
        d = os.path.dirname(y)
        if os.path.isdir(os.path.join(d, 'images')) and os.path.isdir(os.path.join(d, 'labels')):
            return d
    return None

def unpack(saved):
    if os.path.isdir(saved):
        return saved
    dest = os.path.join(WORK, 'unzipped')
    try:
        with zipfile.ZipFile(saved) as z:
            z.extractall(dest)
    except zipfile.BadZipFile:
        raise RuntimeError(saved + ' is not a valid zip. Wait for the upload to finish, then run again.')
    return os.path.join(dest, 'dataset')

def own_no_pest_folders():
    \"\"\"Folders holding our own no-pest photos (see ROBOFLOW_SOURCES).\"\"\"
    if IN_COLAB:
        return [d for d in [os.path.join(SAVE_ROOT, 'no-pest')] if os.path.isdir(d)]
    if IN_KAGGLE:
        return sorted(d for d in glob.glob('/kaggle/input/**/', recursive=True)
                      if any(k in os.path.basename(d.rstrip('/')).lower() for k in ('no-pest', 'no_pest', 'nopest')))
    return [d for d in [os.environ.get('PB_NO_PEST_DIR', '')] if d and os.path.isdir(d)]

def copy_own_no_pest(dest):
    os.makedirs(dest, exist_ok=True)
    n = 0
    for folder in own_no_pest_folders():
        for p in glob.glob(os.path.join(folder, '**', '*'), recursive=True):
            if os.path.splitext(p)[1].lower() in ('.jpg', '.jpeg', '.png', '.bmp', '.webp'):
                shutil.copy(p, os.path.join(dest, os.path.basename(p)))
                n += 1
    print(f'Our own no-pest photos: {n}')
    if n == 0:
        print('WARNING: none found. Colab: MyDrive/pestblaster/no-pest/. Kaggle: Add Input a dataset named "...no-pest...".')

def build_from_roboflow():
    rf_key = roboflow_key()
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'roboflow'], check=True)
    repo = os.path.join(WORK, 'PestBlaster')
    if not os.path.exists(repo):
        subprocess.run(['git', 'clone', '-q', '--depth', '1', '-b', REPO_BRANCH, REPO_URL, repo], check=True)
    from roboflow import Roboflow
    rf = Roboflow(api_key=rf_key)
    raw = os.path.join(repo, 'training', 'raw')
    for folder, (ws, proj, ver) in ROBOFLOW_SOURCES.items():
        dest = os.path.join(raw, folder)
        if not os.path.exists(os.path.join(dest, 'data.yaml')):
            if ver is not None:
                rf.workspace(ws).project(proj).version(ver).download('yolov8', location=dest)
                continue
            # Public no-pest set from Roboflow Universe: optional. If it cannot be downloaded
            # (no published version, removed, no access), skip it instead of stopping the run.
            try:
                project = rf.workspace(ws).project(proj)
                nums = [int(str(v.version).split('/')[-1]) for v in project.versions()]
                if not nums:
                    raise RuntimeError('it has no downloadable version')
                print(f'{folder}: {ws}/{proj} version {max(nums)}')
                project.version(max(nums)).download('yolov8', location=dest)
            except Exception as e:
                shutil.rmtree(dest, ignore_errors=True)
                print(f'WARNING: skipped no-pest set {folder} ({ws}/{proj}): {e}')
    copy_own_no_pest(os.path.join(raw, 'own-no-pest'))
    shutil.copy(os.path.join(repo, 'training', 'sources.example.yaml'), os.path.join(repo, 'training', 'sources.yaml'))
    out = os.path.join(repo, 'training', 'dataset')
    os.makedirs(out, exist_ok=True)
    # Earlier runs' splits, so the test set stays the same. On Kaggle it can come in with Add Input.
    old = MANIFEST if os.path.exists(MANIFEST) else next(iter(kaggle_inputs('manifest.json')), None)
    if old:
        print('Keeping the splits from', old)
        shutil.copy(old, os.path.join(out, 'manifest.json'))
    else:
        print('WARNING: no manifest.json from an earlier run; the test photos will differ from earlier runs.')
    subprocess.run([sys.executable, os.path.join(repo, 'training', 'prepare_dataset.py'), '--zip'], check=True)
    os.makedirs(SAVE_ROOT, exist_ok=True)
    shutil.copy(os.path.join(out, 'manifest.json'), MANIFEST)
    shutil.copy(os.path.join(repo, 'training', 'dataset.zip'), DATASET_ZIP)   # same dataset for later runs
    return out

if PLATFORM == 'local':
    DATA_DIR = os.environ['PB_DATASET']
else:
    saved = find_saved_dataset() if (DATA_SOURCE == 'saved_zip' or RESUME_FROM) else None
    if DATA_SOURCE == 'saved_zip' and not saved:
        raise FileNotFoundError('No saved dataset found. Colab: upload dataset.zip to ' + DATASET_ZIP +
                                '. Kaggle: add it with Add Input.')
    if saved:
        print('Using saved dataset', saved)
        DATA_DIR = unpack(saved)
        # Kaggle: keep a copy in this version's Output too, so the next version can continue from it.
        os.makedirs(SAVE_ROOT, exist_ok=True)
        if saved.endswith('.zip') and os.path.abspath(saved) != DATASET_ZIP:
            shutil.copy(saved, DATASET_ZIP)
        old = next(iter(kaggle_inputs('manifest.json')), None)
        if old and not os.path.exists(MANIFEST):
            shutil.copy(old, MANIFEST)
    else:
        DATA_DIR = build_from_roboflow()

assert os.path.exists(os.path.join(DATA_DIR, 'data.yaml')), 'data.yaml not found in ' + DATA_DIR
print('Dataset:', DATA_DIR)"""),

    ("markdown", "## 3. Check the dataset"),
    ("code", """import collections, json, yaml

with open(os.path.join(DATA_DIR, 'data.yaml')) as f:
    spec = yaml.safe_load(f)
names = spec['names']
names = [names[k] for k in sorted(names)] if isinstance(names, dict) else names
assert names == EXPECTED_CLASSES, f'Class names/order {names} do not match {EXPECTED_CLASSES}'

counts = {}
for split in ('train', 'val', 'test'):
    boxes, photos, empty = collections.Counter(), 0, 0
    for lbl in glob.glob(os.path.join(DATA_DIR, 'labels', split, '*.txt')):
        photos += 1
        lines = [l for l in open(lbl).read().splitlines() if l.strip()]
        empty += not lines
        for l in lines:
            boxes[EXPECTED_CLASSES[int(l.split()[0])]] += 1
    counts[split] = {'photos': photos, 'no_pest_photos': empty, **{c: boxes[c] for c in EXPECTED_CLASSES}}
    print(f'{split:5s}', counts[split])
assert counts['test']['photos'] > 0, 'The test split is empty. Add more photos before training.'
for c in EXPECTED_CLASSES:
    total = sum(counts[s][c] for s in counts)
    if total < 300:
        print(f'WARNING: only {total} {c} boxes; aim for 300+ or accuracy will be weak')

if RUN_DIR is None:
    RUN_DIR = os.path.abspath(os.path.join(OUT_ROOT, time.strftime('%Y%m%d-%H%M%S')))
os.makedirs(RUN_DIR, exist_ok=True)

# YOLO resolves relative dataset paths against its own settings folder, so write an absolute copy.
# When continuing a run this is rewritten too, because the dataset may now be in a different folder.
DATA_YAML = os.path.join(RUN_DIR, 'data.yaml')
with open(DATA_YAML, 'w') as f:
    yaml.safe_dump({**spec, 'path': os.path.abspath(DATA_DIR)}, f, sort_keys=False)
print('Saving to', RUN_DIR)"""),

    ("markdown", """## 4. Train
Starts from weights pretrained on everyday objects (COCO) and fine-tunes them on our pests.
`flipud` flips photos upside down too, because the camera also looks up at leaf undersides.
YOLO writes `train/weights/last.pt` after every epoch, which is what a later run continues from."""),
    ("code", """from ultralytics import YOLO, __version__ as YOLO_VERSION

class TimeLimitReached(Exception):
    pass

def add_time_guard(model):
    \"\"\"Stop after TIME_LIMIT_HOURS, right after an epoch's last.pt is saved, so it can be continued.
    (Stopping YOLO the normal way would mark last.pt as finished.)\"\"\"
    if not TIME_LIMIT_HOURS:
        return
    start = time.time()
    def check(trainer):
        if time.time() - start > TIME_LIMIT_HOURS * 3600 and trainer.epoch + 1 < trainer.epochs:
            raise TimeLimitReached(f'stopped after epoch {trainer.epoch + 1} of {trainer.epochs}')
    model.add_callback('on_fit_epoch_end', check)

TRAIN_DIR = os.path.join(RUN_DIR, 'train')
if RESUME_FROM:
    # The checkpoint remembers the folders of the machine it was made on (for example Google Drive).
    # Point it at this machine's folders, so it keeps saving where this notebook can find it.
    ckpt = torch.load(RESUME_FROM, map_location='cpu', weights_only=False)
    ckpt['train_args'].update(data=DATA_YAML, project=RUN_DIR, name='train', save_dir=TRAIN_DIR)
    torch.save(ckpt, RESUME_FROM)
    print(f"Continuing at epoch {ckpt['epoch'] + 2} of {ckpt['train_args']['epochs']}")
    del ckpt
    model = YOLO(RESUME_FROM)
    add_time_guard(model)
    train_args = dict(resume=True, device=DEVICE, batch=TRAIN_BATCH)
else:
    model = YOLO(BASE_MODEL)
    add_time_guard(model)
    train_args = dict(
        data=DATA_YAML, epochs=EPOCHS, patience=PATIENCE, imgsz=IMGSZ, batch=TRAIN_BATCH, seed=SEED,
        device=DEVICE, project=RUN_DIR, name='train', exist_ok=True,
        **AUGMENT,
        plots=True, verbose=False,
    )

TRAINING_DONE = True
try:
    model.train(**train_args)
except TimeLimitReached as e:
    TRAINING_DONE = False
    print('TIME LIMIT:', e)
    print('last.pt is saved in', os.path.join(TRAIN_DIR, 'weights'))
    print('To continue: open a new version, Add Input > this version\\'s output, then Save & Run All again.')

BEST = os.path.join(TRAIN_DIR, 'weights', 'best.pt')
EVAL_DEVICE = DEVICE[0] if isinstance(DEVICE, list) else DEVICE
print('Best weights:', BEST)"""),

    ("markdown", """## 5. Evaluate on the locked test set
The test photos were never used for training or for choosing the best epoch, so these are the honest
numbers for the thesis (testing strategy B.1: accuracy per pest type)."""),
    ("code", """import numpy as np

if not TRAINING_DONE:
    print('NOTE: training stopped at the time limit, so these are the numbers of an UNFINISHED run.')
best = YOLO(BEST)
res = best.val(data=DATA_YAML, split='test', imgsz=IMGSZ, batch=BATCH, device=EVAL_DEVICE,
               project=RUN_DIR, name='test', exist_ok=True, plots=True, verbose=False)

per_class = {}
for i, c in enumerate(EXPECTED_CLASSES):
    if i in list(res.box.ap_class_index):
        p, r, ap50, ap = res.box.class_result(list(res.box.ap_class_index).index(i))
        per_class[c] = {'precision': round(float(p), 3), 'recall': round(float(r), 3),
                        'mAP50': round(float(ap50), 3), 'mAP50_95': round(float(ap), 3)}
    else:
        per_class[c] = None  # no boxes of this pest in the test split

# Confidence where the average F1 over all classes is highest: a good starting value
# for "Only spray when at least ...% sure" in the app.
f1 = np.asarray(res.box.f1_curve)
best_conf = None
if f1.size and f1.mean(0).max() > 0.05:  # no useful threshold if the model finds almost nothing
    best_conf = float(res.box.px[int(f1.mean(0).argmax())])

metrics = {
    'overall': {'precision': round(float(res.box.mp), 3), 'recall': round(float(res.box.mr), 3),
                'mAP50': round(float(res.box.map50), 3), 'mAP50_95': round(float(res.box.map), 3)},
    'per_class': per_class,
    'suggested_confidence_threshold': round(best_conf, 2) if best_conf is not None else None,
    'speed_ms_per_image': {k: round(v, 1) for k, v in res.speed.items()},
}
print(json.dumps(metrics, indent=2))

# No-pest test photos (faces, bare leaves ...) on which the model still finds a target pest,
# at the suggested threshold: each one would be a wrong spray.
SPRAY_CONF = best_conf if best_conf is not None else 0.45
no_pest = [os.path.join(DATA_DIR, 'images', 'test', os.path.basename(l)[:-4] + '.jpg')
           for l in glob.glob(os.path.join(DATA_DIR, 'labels', 'test', '*.txt')) if not open(l).read().strip()]
wrong = 0
for i in range(0, len(no_pest), 32):
    for r in best.predict(no_pest[i:i + 32], imgsz=IMGSZ, conf=SPRAY_CONF, device=EVAL_DEVICE, verbose=False):
        wrong += any(int(c) < len(TARGET_PESTS) for c in r.boxes.cls.tolist())
metrics['no_pest_test_photos'] = len(no_pest)
metrics['false_spray_on_no_pest_photos'] = wrong
metrics['false_spray_rate'] = round(wrong / len(no_pest), 3) if no_pest else None
print(f'No-pest test photos: {len(no_pest)}, would be sprayed at conf {SPRAY_CONF:.2f}: {wrong}')

ok_map = metrics['overall']['mAP50'] >= TARGET_MAP50
ok_recall = all(per_class[c] is None or per_class[c]['recall'] >= TARGET_RECALL for c in TARGET_PESTS)
print('mAP50  ', 'PASS' if ok_map else 'BELOW TARGET', f'(target {TARGET_MAP50})')
print('recall ', 'PASS' if ok_recall else 'BELOW TARGET for at least one pest', f'(target {TARGET_RECALL})')"""),

    ("markdown", """### 5b. Far test: does it still find pests farther away?
Each test photo is shrunk to 1/2 and 1/3 and repeated to fill the photo, so every pest looks 2x and 3x
farther away (evaluate.py --far). Recall is measured twice: the whole photo only, and with the
zoomed-in pieces the detect server uses (tiling.py). This is the "what if the pest is far" table."""),
    ("code", """FAR_TEST_PHOTOS = 300   # enough for a stable recall; more takes longer
repo = os.path.join(WORK, 'PestBlaster')
if not os.path.exists(os.path.join(repo, 'training', 'tiling.py')):
    subprocess.run(['git', 'clone', '-q', '--depth', '1', '-b', REPO_BRANCH, REPO_URL, repo], check=True)
sys.path.insert(0, os.path.join(repo, 'training'))
import io
from pathlib import Path
from PIL import Image
from evaluate import Box, far_copy, match, read_truth
from tiling import tiled

def run_whole(img):
    r = best.predict(img, imgsz=IMGSZ, conf=0.2, device=EVAL_DEVICE, verbose=False)[0]
    return [(*xy, int(c), float(p)) for xy, c, p in
            zip(r.boxes.xyxyn.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist())]

test_imgs = sorted(glob.glob(os.path.join(DATA_DIR, 'images', 'test', '*.jpg')))
test_imgs = [p for p in test_imgs if read_truth(Path(DATA_DIR, 'labels', 'test', Path(p).stem + '.txt'))]
test_imgs = test_imgs[:FAR_TEST_PHOTOS]
far = {}
for k in (1, 2, 3):
    for mode in ('whole photo', 'with tiles'):
        tp = [0] * len(EXPECTED_CLASSES); fn = [0] * len(EXPECTED_CLASSES)
        for path in test_imgs:
            truth = read_truth(Path(DATA_DIR, 'labels', 'test', Path(path).stem + '.txt'))
            data, truth = far_copy(open(path, 'rb').read(), truth, k)
            img = Image.open(io.BytesIO(data)).convert('RGB')
            rows = tiled(run_whole, img) if mode == 'with tiles' else run_whole(img)
            preds = [Box(c, x1, y1, x2 - x1, y2 - y1, p) for x1, y1, x2, y2, c, p in rows]
            t, _, f, _ = match(truth, preds, SPRAY_CONF, 0.5)
            tp = [a + b for a, b in zip(tp, t)]; fn = [a + b for a, b in zip(fn, f)]
        rec = {c: round(tp[i] / (tp[i] + fn[i]), 3) if tp[i] + fn[i] else None for i, c in enumerate(EXPECTED_CLASSES)}
        far[f'{k}x farther, {mode}'] = rec
        print(f'{k}x farther, {mode:11s}', '  '.join(f'{c} {v}' for c, v in rec.items() if c in TARGET_PESTS))
metrics['far_test_recall'] = far
metrics['far_test_photos'] = len(test_imgs)"""),

    ("markdown", "## 6. Export and save the model card"),
    ("code", """import shutil

EXPORT_DIR = os.path.join(RUN_DIR, 'export')
os.makedirs(EXPORT_DIR, exist_ok=True)
shutil.copy(BEST, os.path.join(EXPORT_DIR, 'best.pt'))
onnx_path = best.export(format='onnx', imgsz=IMGSZ)
shutil.copy(onnx_path, os.path.join(EXPORT_DIR, 'best.onnx'))

card = {
    'trained_at': time.strftime('%Y-%m-%d %H:%M'), 'platform': PLATFORM,
    'training_finished': TRAINING_DONE, 'continued_from_last_pt': bool(RESUME_FROM),
    'base_model': BASE_MODEL, 'ultralytics_version': YOLO_VERSION,
    'epochs_requested': EPOCHS, 'image_size': IMGSZ, 'seed': SEED, 'augment': AUGMENT,
    'classes': EXPECTED_CLASSES, 'dataset': counts, 'test_metrics': metrics,
}
with open(os.path.join(EXPORT_DIR, 'model_card.json'), 'w') as f:
    json.dump(card, f, indent=2)
with open(os.path.join(RUN_DIR, 'metrics.json'), 'w') as f:
    json.dump(metrics, f, indent=2)
print('Saved to', EXPORT_DIR, sorted(os.listdir(EXPORT_DIR)))"""),

    ("markdown", """## 7. Next steps
1. Download `export/best.pt` and `export/model_card.json` to `training/models/` on the laptop.
   Colab: from `MyDrive/pestblaster/runs/<date-time>/`. Kaggle: the version's **Output** tab →
   `pestblaster/runs/<date-time>/`. If `training_finished` in the model card is `false`, run the
   notebook again first (it continues the run).
2. Copy `metrics.json`, `test/confusion_matrix.png` and `train/results.png` into
   `docs/training-runs/<date>/` and record the run in `docs/training-runs/README.md`.
3. Start the model server and point the app at it (`training/README.md`, section 5).
4. Run `training/evaluate.py` to measure the model through the same connection the turret uses."""),
]


def build() -> dict:
    cells = []
    for kind, src in CELLS:
        cell = {"cell_type": kind, "metadata": {}, "source": src.splitlines(keepends=True)}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    return {
        "cells": cells,
        "metadata": {
            "accelerator": "GPU",
            "colab": {"provenance": [], "gpuType": "T4"},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 0,
    }


def code_only() -> str:
    """All code cells joined, for running the notebook as a plain script in tests."""
    return "\n\n".join(src for kind, src in CELLS if kind == "code")


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "pestblaster_detector_colab.ipynb"
    out.write_text(json.dumps(build(), indent=1) + "\n")
    print(f"Wrote {out}")
