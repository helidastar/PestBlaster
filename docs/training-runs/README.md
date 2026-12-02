# Pest Detector Training Runs

One row per training run, newest first. Put each run's files in a folder named by date
(`metrics.json`, `model_card.json`, `confusion_matrix.png`, `results.png`, and the `evaluate.py` result).
How to train: [`training/README.md`](../../training/README.md).

| Date | Photos (train / val / test) | Boxes per pest | Base model | Test mAP50 | Recall (larva / looper / aphids) | Suggested threshold | What changed |
|------|-----------------------------|----------------|------------|-----------|-----------------------------------|---------------------|--------------|
| 2026-12-01 | 5,299 / 1,514 / 757 (7,570) | 1,167 / 5,855 / 2,443 (looper / larva / aphid colonies) | YOLO11n | **0.901** | 0.861 / 0.929 / 0.799 | 0.45 | First Kaggle run (1× T4, 150/150 epochs, 2.1 h). 9 Roboflow sources (6 added), single-aphid boxes joined into colony boxes. **New test split** (no `manifest.json` was carried over), so not directly comparable with 2026-11-13. [metrics](2026-12-01/metrics.json) |
| 2026-11-13 | see `model_card.json` | ~840 / ~760 / ~1,450 (looper / larva / aphids, before clean-up) | YOLO11n | **0.913** | 0.938 / 0.940 / 0.794 | 0.24 | Baseline on public photos only (3 Roboflow copies, CC BY 4.0, `ROBOFLOW_SOURCES` in the notebook). Test split is public photos too, not our lettuce. [metrics](2026-11-13/metrics.json) |

Targets (documentation, Appendix C.3): mAP50 ≥ 0.70, recall ≥ 0.75 per pest (loopers reported separately).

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
