# Pest Detector Training Runs

One row per training run, newest first. Put each run's files in a folder named by date
(`metrics.json`, `model_card.json`, `confusion_matrix.png`, `results.png`, and the `evaluate.py` result).
How to train: [`training/README.md`](../../training/README.md).

| Date | Photos (train / val / test) | Boxes per pest | Base model | Test mAP50 | Recall (larva / looper / aphids) | Suggested threshold | What changed |
|------|-----------------------------|----------------|------------|-----------|-----------------------------------|---------------------|--------------|
| 2026-12-01 | 5,299 / 1,514 / 757 (7,570) | 1,167 / 5,855 / 2,443 (looper / larva / aphid colonies) | YOLO11n | **0.901** | 0.861 / 0.929 / 0.799 | 0.45 | First Kaggle run (1× T4, 150/150 epochs, 2.1 h). 9 Roboflow sources (6 added), single-aphid boxes joined into colony boxes. **New test split** (no `manifest.json` was carried over), so not directly comparable with 2026-11-13. [metrics](2026-12-01/metrics.json), [Pi 5 test](2026-12-01/eval-20261205-004122.json) |
| 2026-11-13 | see `model_card.json` | ~840 / ~760 / ~1,450 (looper / larva / aphids, before clean-up) | YOLO11n | **0.913** | 0.938 / 0.940 / 0.794 | 0.24 | Baseline on public photos only (3 Roboflow copies, CC BY 4.0, `ROBOFLOW_SOURCES` in the notebook). Test split is public photos too, not our lettuce. [metrics](2026-11-13/metrics.json) |

Targets (documentation, Appendix C.3): mAP50 ≥ 0.70, recall ≥ 0.75 per pest (loopers reported separately).

### 2026-12-01 run measured on the Raspberry Pi 5 (2026-12-05)
`training/evaluate.py` on the same 757 test photos (the run's own `dataset.zip`), sent one by one over HTTP to
`training/serve.py` running on the Pi 5 CPU (`http://localhost:8000/detect`), with the model exported to NCNN
(`best_ncnn_model`, Ultralytics 8.4.226, torch 2.15.0+cpu). A pest counts as found only if the box has the right
name and overlaps the hand-drawn box by at least 50% (IoU 0.5). Full table for every threshold 0.20 to 0.95:
[eval-20261205-004122.json](2026-12-01/eval-20261205-004122.json).

Best threshold 0.50 (highest overall F1):

| Pest | Precision | Recall | F1 | Found | Missed | Wrong |
|------|-----------|--------|----|-------|--------|-------|
| Looper | 0.966 | 0.905 | 0.934 | 114 | 12 | 4 |
| Armyworm / cutworm | 0.930 | 0.849 | 0.888 | 507 | 90 | 38 |
| Aphid colony | 0.921 | 0.789 | 0.850 | 187 | 50 | 16 |
| **All pests** | **0.933** | **0.842** | **0.885** | 808 | 152 | 58 |

Check: precision = found / (found + wrong), recall = found / (found + missed); for all pests 808 / 866 = 0.933,
808 / 960 = 0.842, F1 = 2 × 0.933 × 0.842 / (0.933 + 0.842) = 0.885.

- Time per photo on the Pi, including the HTTP round trip on the Pi itself: 77.8 ms median, 80.0 ms average,
  89.8 ms for the slowest 5%. Model alone (`yolo predict` on 20 photos): 5.5 + 63.3 + 0.8 = 69.6 ms.
  The ESP32's Wi-Fi time is not included; measure it when the ESP32 posts to the Pi.
- Aim error (box centre to true centre, found pests only): 1.9% of the photo. In mm: 0.019 × W, where W is the
  width the camera sees at the leaf distance. W is not measured yet.
- At 0.45 the recall is 0.859 / 0.913 / 0.802 (armyworm / looper / aphid), close to the Kaggle test recall
  0.861 / 0.929 / 0.799 for `best.pt`. So the NCNN export kept the accuracy (the two use different matching
  code, so this is a rough check, not an exact one).
- "Sprays on photos with no pest: 0" is **not a result**: the test split has no no-pest photos, so nothing could
  be counted. A false alarm on healthy lettuce was seen in a 20-photo spot check (`lettuce2.jpg` boxed as looper).
- Limits: public dataset photos, not the turret's OV5640 photos of our lettuce; insects outside the three classes
  are not in the test split (a cockroach was boxed as aphid colony in the spot check). Both need their own tests.
- The JSON does not record which model file was served. NCNN is what was run per the setup steps; the 70-80 ms
  speed fits NCNN on the Pi CPU.

### 2026-12-01 Kaggle run: notes
- Run `20261201-080343` on Kaggle (GPU T4 x2, trained on one T4), Ultralytics 8.4.224, torch 2.11. Fresh run, not continued from the stopped Colab run. All 150 epochs finished (about 51 s per epoch).
- All targets met on the public test split: mAP50 0.901 (target 0.70), mAP50-95 0.624; recall 0.861 armyworm/cutworm, 0.929 looper, 0.799 aphid colony (target 0.75).
- Aphid colony is still the weakest (precision 0.875, mAP50 0.828). Its colony boxes are made by joining single-aphid boxes (`prepare_dataset.py --aphid-gap`), so they are not hand-drawn colony boxes.
- New test split: the run had no `manifest.json` from earlier runs, and the aphid labels changed, so do not compare the score head-to-head with 2026-11-13. This run's `manifest.json` (Kaggle Output, `pestblaster/manifest.json`) must be kept and added to later runs.
- Looper has 1,167 boxes in total, below the adviser's suggested 3,000 per pest. There are no no-pest photos, so this run does not measure sprays on healthy leaves.
- `prepare_dataset.py` reported several look-alike photos with different labels and kept them all. If copies of one photo sit in both train and test, the test score is slightly optimistic. Not checked yet.
- Speed on the Kaggle T4: 3.8 ms inference per photo (5.5 ms with pre- and post-processing). Not the Pi 5 speed.
- Still to add to this folder: `model_card.json`, `confusion_matrix.png`, `results.png` from the Kaggle Output (`pestblaster/runs/20261201-080343/`).

### 2026-11-13 baseline: notes
- All targets met on the public test split: mAP50 0.913 (target 0.70); recall per pest 0.938 armyworm/cutworm, 0.940 looper, 0.794 aphid colony (target 0.75).
- Aphid colony is the weakest (precision 0.798, mAP50 0.858, mAP50-95 0.441): the public photos often box single aphids, while our label rule is one box per colony.
- Speed on the Colab T4: 10 ms inference per photo (19 ms with pre- and post-processing). Not the Pi 5 speed.
- This does not show how the model does on our turret's photos. The thesis number must come from our own lettuce photos in the test split.
