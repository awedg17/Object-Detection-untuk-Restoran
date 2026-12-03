"""CPU-only synthetic checks. No project images, labels, raw results or lock needed."""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ML = Path(__file__).resolve().parent
A = (0, 0, .5, .5)
B = (.5, .5, 1, 1)


def score(gt, raw, task="objects", names=("person", "cup"), threshold=.5):
    if __package__:
        from .score import score_predictions
    else:
        from score import score_predictions
    return score_predictions(task, names, gt, raw, threshold)


class BoxAndPhoto(unittest.TestCase):
    def test_duplicate_sorted_by_score_inclusive_threshold(self):
        report, rows = score({"a": [[0, *A]]}, {"a": [[0, .5, *A], [0, .8, *A], [0, .49, *B]]})
        box = report["per_class"]["person"]["box"]
        self.assertEqual((box["tp"], box["fp"], box["fn"], box["tn"]), (1, 1, 0, None))
        self.assertEqual((box["gt_boxes"], box["pred_boxes"]), (1, 2))
        self.assertEqual((box["precision"], box["recall"], box["f1"]), (.5, 1, 2/3))
        self.assertEqual(rows[0]["per_class"]["person"]["fp_indices"], [0])

    def test_poor_localization_is_box_fp_and_fn_but_photo_tp(self):
        report, rows = score({"a": [[0, *A]]}, {"a": [[0, .9, *B]]})
        p = report["per_class"]["person"]
        self.assertEqual((p["box"]["tp"], p["box"]["fp"], p["box"]["fn"]), (0, 1, 1))
        self.assertEqual(p["presence"]["tp"], 1)
        self.assertEqual(rows[0]["per_class"]["person"]["fn_indices"], [0])

    def test_wrong_class_and_unverified_object_absence(self):
        report, _ = score({"a": [[0, *A]], "empty": []}, {"a": [[1, .9, *A]], "empty": []})
        person, cup = (report["per_class"][k] for k in ("person", "cup"))
        self.assertEqual((person["box"]["fn"], cup["box"]["fp"]), (1, 1))
        self.assertEqual((person["presence"]["fn"], person["presence"]["ignored"]), (1, 1))
        self.assertEqual((cup["presence"]["ignored"], cup["presence"]["ignored_pred_positive"]), (2, 1))
        for p in (person, cup):
            self.assertIsNone(p["presence"]["fp"])
            self.assertIsNone(p["presence"]["tn"])
        self.assertIsNone(cup["box"]["recall"])
        self.assertIsNone(cup["ap50"])

    def test_best_available_gt_not_first_or_already_used(self):
        g1, g2 = (.125, 0, .625, 1), (0, 0, .5, 1)
        for second in [(.25, 0, .75, 1), g2]:
            with self.subTest(second=second):
                report, _ = score({"a": [[0, *g1], [0, *g2]]}, {"a": [[0, .9, *g2], [0, .8, *second]]})
                self.assertEqual(report["box_micro"]["tp"], 2)

    def test_ap_perfect_missed_and_masked(self):
        for raw, expected in [([[0, .1, *A]], 1), ([], 0)]:
            with self.subTest(expected=expected):
                report, _ = score({"a": [[0, *A]]}, {"a": raw})
                self.assertEqual((report["map50"], report["map50_95"]), (expected, expected))
                self.assertEqual(report["box_micro"]["fn"], 1)  # AP uses all scores, not frozen cutoff
                self.assertIsNone(report["per_class"]["cup"]["ap50_95"])
                self.assertIsNone(report["per_class"]["cup"]["box"]["f1"])

    def test_ap_rematches_each_iou_including_exact_half(self):
        report, _ = score({"a": [[0, 0, 0, 1, 1]]}, {"a": [[0, .9, 0, 0, .5, 1], [0, .8, 0, 0, 1, 1]]})
        self.assertEqual(report["map50"], 1)
        self.assertAlmostEqual(report["map50_95"], .55)  # (1 + 9 * .5) / 10

    def test_ap_101_point_global_ranking_partial_recall(self):
        report, _ = score({"a": [[0, *A]], "b": [[0, *A]]}, {"a": [[0, .2, *A]], "b": [[0, .9, *B]]})
        self.assertAlmostEqual(report["map50"], 51/101 * .5)

    def test_clipped_padding_boxes_excluded_and_logged_but_other_errors_raise(self):
        raw = {'a': [[0, .99, 0., 1., .23, 1.], [0, .8, *A]]}
        result, rows = score({'a': [[0, *A]]}, raw)
        self.assertEqual((result['discarded_border_candidates'], rows[0]['discarded_border_candidates']), (1, 1))
        self.assertEqual(rows[0]['per_class']['person']['tp_pairs'], [[1, 0]])
        self.assertEqual((result['box_micro']['tp'],result['box_micro']['fp'],result['map50']), (1,0,1))
        for bad in [[0.,.4,.23,.4], [.9,1.,.2,1.], [0.,1.,2.,1.]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError): score({'a': []}, {'a': [[0,.9,*bad]]})
        with self.assertRaises(ValueError): score({'a': [[0, 0.,1.,.23,1.]]}, {'a': []})

    def test_reject_id_mismatch_and_invalid_candidates_even_below_cutoff(self):
        for raw in [{}, {"a": [], "extra": []}, {"a": [[1.5, 0, *A]]}, {"a": [[2, 0, *A]]},
                    {"a": [[0, float("nan"), *A]]}, {"a": [[0, 1.1, *A]]},
                    {"a": [[0, .01, 0, 0, float("inf"), 1]]}, {"a": [[0, .01, 1, 0, 0, 1]]}]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                score({"a": []}, raw)


class SyntheticCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.results = self.root / "ml/results"
        self.results.mkdir(parents=True)
        self.assertTrue((ML / "score.py").is_file(), "evaluator CLI not implemented")
        for filename in ("kontrak.json", "score.py"):
            shutil.copyfile(ML / filename, self.root / "ml" / filename)

    def dataset(self, task, split, labels, raw):
        base = self.root / "ml/work/v1/data" / task
        directory = base / "labels" / split
        directory.mkdir(parents=True)
        with (base / "manifest.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["id", "split", "group", "source", "n_boxes"])
            for image, (text, group, source) in labels.items():
                writer.writerow([image, split, group, source, len(text.splitlines())])
                (directory / (image + ".txt")).write_text(text, encoding="utf-8")
            writer.writerow(["not_in_split", "train", "other", "other", 1])  # no label file
        (self.results / f"{task}_{split}.json").write_text(json.dumps(raw), encoding="utf-8")
        return directory

    def cli(self, *args, ok=True):
        run = subprocess.run([sys.executable, "-B", "ml/score.py", *args], cwd=self.root,
                             capture_output=True, text=True, timeout=15)
        if ok:
            self.assertEqual(run.returncode, 0, run.stderr)
        else:
            self.assertNotEqual(run.returncode, 0)
        return run

    def result(self, filename):
        return json.loads((self.results / filename).read_text(encoding="utf-8"))

    def test_val_grid_macro_not_micro_and_evaluate_only_uses_lock(self):
        labels = {str(i): ("0 .25 .25 .5 .5", "g", "s") for i in range(8)}
        labels["rare"] = ("1 .25 .25 .5 .5", "g", "s")
        raw = {str(i): [[0, .8 if i < 4 else .25, *A]] for i in range(8)}
        raw.update(rare=[[1, .8, *A]])
        for i in ("0", "1"):
            raw[i].append([1, .25, *A])
        self.dataset("objects", "val", labels, raw)
        self.cli("calibrate", "objects")
        cal = self.result("objects_calibration.json")
        self.assertEqual([r["threshold"] for r in cal["grid"]], [i/100 for i in range(5, 100, 5)])
        self.assertEqual(cal["threshold"], .30)  # macro high: (2/3 + 1)/2; low: (1 + .5)/2
        self.assertAlmostEqual(cal["grid"][5]["macro_f1"], 5/6)
        self.assertIsNone(cal["grid"][5]["per_class_f1"]["cup"])
        self.cli("evaluate", "objects", "val", ok=False)  # no fallback to calibration
        lock = self.results / "lock.json"
        lock.write_text('{"tasks":{"objects":{"threshold":0.9},"spills":{"threshold":0.5}}}')
        before = lock.read_bytes()
        self.cli("evaluate", "objects", "val")
        report = self.result("objects_val_metrics.json")
        self.assertEqual((report["threshold"], report["box_micro"]["fn"], report["box_micro"]["pred_boxes"]), (.9, 9, 0))
        self.assertEqual(lock.read_bytes(), before)
        with (self.results / "objects_val_per_class.csv").open(encoding="utf-8", newline="") as fh:
            counts = {r["class_name"]: r for r in csv.DictReader(fh)}
        self.assertEqual((counts["person"]["gt_boxes"], counts["plate"]["gt_boxes"]), ("8", "1"))

    def test_equidistant_grid_tie_prefers_lower(self):
        self.dataset("spills", "val", {"x": ("0 .25 .25 .5 .5\n0 .75 .75 .5 .5", "g", "s")},
                     {"x": [[0, .8, *A], [0, .25, *A], [0, .2, *B], [0, .2, *B]]})
        self.cli("calibrate", "spills")
        self.assertEqual(self.result("spills_calibration.json")["threshold"], .2)

    def test_synthetic_spill_negatives_and_source_partitions(self):
        self.dataset("spills", "test", {"ok": ("0 .25 .25 .5 .5", "g1", "s"),
                     "alarm": ("", "g2", "s"), "quiet": ("", "g2", "other")},
                     {"ok": [[0, .5, *A]], "alarm": [[0, .9, *B]], "quiet": []})
        (self.results / "lock.json").write_text('{"tasks":{"spills":{"threshold":0.5},"objects":{"threshold":0.9}}}')
        self.cli("evaluate", "spills", "test")
        report = self.result("spills_test_metrics.json")
        p = report["presence_micro"]
        self.assertEqual((p["tp"], p["fp"], p["fn"], p["tn"], p["ignored"]), (1, 1, 0, 1, 0))
        self.assertEqual(report["by_group"]["g2"]["presence_micro"]["tn"], 1)
        self.assertIsNone(report["by_group"]["g2"]["map50"])
        self.assertEqual(report["by_source"]["s"]["map50"], .5)
        path = self.results / "spills_test_errors.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(r["id"], r["per_class"]["liquid_spill"]["presence"]) for r in rows],
                         [("alarm", "fp"), ("ok", "tp"), ("quiet", "tn")])

    def test_input_errors_never_treated_as_empty(self):
        directory = self.dataset("spills", "val", {"x": ("0 .25 .25 .5 .5", "g", "s")}, {"x": []})
        for text in ["", "0 nan .25 .5 .5", "0 .25 .25 2 .5"]:
            (directory / "x.txt").write_text(text)
            self.cli("calibrate", "spills", ok=False)
        (directory / "x.txt").unlink()
        self.cli("calibrate", "spills", ok=False)
        (directory / "x.txt").write_text("0 .25 .25 .5 .5")
        (directory / "orphan.txt").write_text("")
        self.cli("calibrate", "spills", ok=False)
        (directory / "orphan.txt").unlink()
        (self.results / "spills_val.json").write_text('{"x":[],"x":[]}')
        self.cli("calibrate", "spills", ok=False)
        self.assertFalse((self.results / "spills_calibration.json").exists())


if __name__ == "__main__":
    unittest.main()
