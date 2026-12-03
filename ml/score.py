"""Offline scorer. No image decoder, model, training dependency or inference.

Raw: {manifest_id: [[class_id, confidence, x1, y1, x2, y2], ...]}.
GT for score_predictions(): same IDs, [class_id, x1, y1, x2, y2] rows.
Coordinates are normalized to the original image. CLI reads YOLO xywh labels.
See METHOD for matching, AP, undefined metrics and image-presence semantics.
"""
import argparse
import csv
import json
import math
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
from itertools import accumulate
from operator import itemgetter
from pathlib import Path
from tempfile import NamedTemporaryFile


ROOT = Path(__file__).resolve().parent.parent
TASKS = ("objects", "spills")
IOUS = tuple(p / 100 for p in range(50, 100, 5))
METHOD = {
    "box": "At confidence >= threshold and IoU >= 0.50, per image/class, highest confidence first; best available GT. FP relative to annotations. Box TN not applicable.",
    "border": "Omit only normalized prediction rows clipped to zero area exactly at an image edge; count them separately and preserve original raw indices. Reject all other invalid boxes and any invalid GT.",
    "ap": "All positive-area candidates (no operating threshold). Rematch per IoU=0.50:0.05:0.95. Global confidence ranking per class, suffix-max precision at 101 recall levels 0:0.01:1. No crowds, area filtering or additional maxDets (including per-class caps).",
    "ties": "Score ties: lexicographic manifest ID then original raw index. IoU ties: first GT in label order.",
    "presence": "One decision per image/class, any surviving box regardless of IoU. No GT: unknown for objects, verified negative for spills. Presence micro counts image/class pairs, not boxes.",
    "rates": "P=TP/(TP+FP), R=TP/(TP+FN), F1=2TP/(2TP+FP+FN). Null for unavailable counts or zero denominators; macro averages only defined classes. AP null without GT, zero for missed GT. CSV nulls are empty cells.",
    "support": "gt_images/pred_images count distinct images with GT/surviving predictions. Error indices are zero-based in original raw list / nonblank label rows; tp_pairs are [pred_index, gt_index].",
}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _read_json(path):
    try:
        with path.open(encoding="utf-8-sig") as stream:
            return json.load(stream, object_pairs_hook=_unique_object)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _same_ids(expected, actual, where):
    missing, extra = set(expected) - set(actual), set(actual) - set(expected)
    if missing or extra:
        raise ValueError(f"{where}: missing {len(missing)} {sorted(missing)[:5]}, extra {len(extra)} {sorted(extra)[:5]}")


def _unit(value, where):
    # Chained comparison rejects both infinities and NaN, even below the operating cutoff.
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError(f"{where}: expected finite number in [0,1], got {value!r}")
    return float(value)


def _class_id(value, n, where):
    if type(value) not in (int, float) or not 0 <= value < n or int(value) != value:
        raise ValueError(f"{where}: invalid class ID {value!r}; expected 0..{n-1}")
    return int(value)


def _box(values, where, *, prediction=False):
    x1, y1, x2, y2 = (_unit(v, where) for v in values)
    if prediction and x1 <= x2 and y1 <= y2 and ((x1 == x2 and x1 in (0., 1.)) or (y1 == y2 and y1 in (0., 1.))):
        return None  # Post-letterbox clipping left no pixels inside the original image.
    if x2 <= x1 or y2 <= y1 or (x2 - x1) * (y2 - y1) == 0:
        raise ValueError(f"{where}: box must have positive area, got {values!r}")
    return x1, y1, x2, y2


def _labels(path, nclasses):
    result = []
    with path.open(encoding="utf-8-sig") as stream:
        for line_no, line in enumerate(stream, 1):
            fields = line.split()
            if not fields:
                continue
            where = f"{path}:{line_no}"
            if len(fields) != 5:
                raise ValueError(f"{where}: expected class cx cy width height")
            try:
                cls, cx, cy, w, h = map(float, fields)
            except ValueError as exc:
                raise ValueError(f"{where}: invalid YOLO number") from exc
            cls = _class_id(cls, nclasses, where)
            for value in (cx, cy, w, h):
                _unit(value, where)
            xyxy = (cx-w/2, cy-h/2, cx+w/2, cy+h/2)
            # Independently rounded YOLO center/size fields can overshoot an edge by <1e-6.
            if min(xyxy) < -1e-6 or max(xyxy) > 1 + 1e-6:
                raise ValueError(f"{where}: label extends outside normalized image")
            result.append([cls, *_box([min(1., max(0., v)) for v in xyxy], where)])
    return result


def load_split(task_dir, split, nclasses):
    """Read manifest and requested labels ONLY. Return (normalized GT, manifest metadata)."""
    if split not in ("val", "test"):
        raise ValueError("expected val or test split")
    task_dir = Path(task_dir)
    manifest = task_dir / "manifest.csv"
    metadata, seen = {}, set()
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if not {"id", "split"}.issubset(fields) or len(fields) != len(set(fields)):
            raise ValueError(f"{manifest}: missing id/split or duplicate CSV headers")
        for row in reader:
            image = row["id"]
            if not image or image != image.strip() or image in seen or not row["split"]:
                raise ValueError(f"{manifest}:{reader.line_num}: invalid/duplicate ID or missing split: {image!r}")
            seen.add(image)
            if row["split"] != split:
                continue
            if None in row or None in row.values():
                raise ValueError(f"{manifest}:{reader.line_num}: wrong CSV field count")
            metadata[image] = row
    if not metadata:
        raise ValueError(f"{manifest}: no IDs in split {split!r}")
    label_dir = task_dir / "labels" / split
    paths = {}
    for path in label_dir.rglob("*.txt"):
        if path.stem in paths:
            raise ValueError(f"{path}: duplicate label ID {path.stem!r}")
        paths[path.stem] = path
    _same_ids(metadata, paths, label_dir)
    gt = {}
    for image in sorted(metadata):
        gt[image] = _labels(paths[image], nclasses)
        if "n_boxes" in metadata[image] and int(metadata[image]["n_boxes"]) != len(gt[image]):
            raise ValueError(f"{paths[image]}: label count differs from manifest n_boxes")
    return gt, metadata


def _iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.
    intersection = w*h
    return intersection / ((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - intersection)


@dataclass
class _Cell:
    """One image/class. matches[IoU][prediction rank] = original GT index, or -1."""
    gt_indices: list
    ranked: list  # (original raw index, confidence), descending score, stable ties
    matches: dict


def _match(gt, pred, cutoffs):
    pred.sort(key=itemgetter(1), reverse=True)
    choices = []
    for _, _, box in pred:
        overlaps = [(_iou(box, other), index) for index, _, other in gt]
        choices.append(sorted(((v, i) for v, i in overlaps if v >= cutoffs[0]),
                              key=itemgetter(0), reverse=True))
    matches = {}
    for cutoff in cutoffs:
        used, match = set(), []
        for candidates in choices:
            target = -1
            for iou, index in candidates:
                if iou < cutoff:
                    break
                if index not in used:
                    used.add(index)
                    target = index
                    break
            match.append(target)
        matches[cutoff] = match
    return _Cell([i for i, _, _ in gt], [(i, p) for i, p, _ in pred], matches)


def _group_rows(rows, n, pred, where):
    if not isinstance(rows, (list, tuple)):
        raise ValueError(f"{where}: expected list, including [] for empty")
    groups = [[] for _ in range(n)]
    for i, row in enumerate(rows):
        loc = f"{where}[{i}]"
        if not isinstance(row, (list, tuple)) or len(row) != (6 if pred else 5):
            raise ValueError(f"{loc}: wrong box row shape")
        cls = _class_id(row[0], n, loc)
        conf = _unit(row[1], loc) if pred else None
        box = _box(row[-4:], loc, prediction=pred)
        if box is not None:
            groups[cls].append((i, conf, box))
    return groups


def _prepare(task, names, gt, raw, cutoffs):
    if task not in TASKS or not isinstance(names, (list, tuple)) or not names or not all(
            isinstance(k, str) and k for k in names) or len(set(names)) != len(names):
        raise ValueError("invalid task or class names (must be unique and ordered by ID)")
    if not isinstance(gt, dict) or not gt or not isinstance(raw, dict):
        raise ValueError("expected ID-keyed GT and prediction objects, at least one image")
    if any(not isinstance(i, str) or not i for ids in (gt, raw) for i in ids):
        raise ValueError("IDs must be nonempty strings")
    _same_ids(gt, raw, "predictions vs manifest")
    images = {}
    for image in sorted(gt):
        targets = _group_rows(gt[image], len(names), False, f"GT {image}")
        candidates = _group_rows(raw[image], len(names), True, f"predictions {image}")
        images[image] = [_match(g, p, cutoffs) for g, p in zip(targets, candidates)]
    return images


def _ratio(a, b):
    return a / b if b else None


def _mean(values):
    values = [v for v in values if v is not None]
    return _ratio(math.fsum(values), len(values))


def _ap101(hits, gt_count):
    if not gt_count:
        return None
    # Precision can only improve at a TP. Store the envelope at those ranks.
    curve = []
    for rank, hit in enumerate(hits, 1):
        if hit:
            curve.append((len(curve)+1) / rank)
    for k in range(len(curve)-2, -1, -1):
        curve[k] = max(curve[k], curve[k+1])
    # First TP count reaching r: ceil(gt_count*r/100). Integer lookup includes endpoints.
    indices = (max(1, (gt_count*r + 99)//100) - 1 for r in range(101))
    return math.fsum(curve[i] for i in indices if i < len(curve)) / 101


def _ranked(cells):
    # Callers supply cells in sorted image-ID order. Stable sort preserves both tie rules.
    return sorted(((p, cell, j) for cell in cells for j, (_, p) in enumerate(cell.ranked)),
                  key=itemgetter(0), reverse=True)


def _box_metrics(counts, images, gt_images, pred_images):
    gt, pred, tp, fp, fn = (counts[k] for k in ("gt_boxes", "pred_boxes", "tp", "fp", "fn"))
    checks = {"tp_plus_fn_eq_gt_boxes": tp+fn == gt, "tp_plus_fp_eq_pred_boxes": tp+fp == pred}
    if not all(checks.values()):
        raise RuntimeError(f"box count invariant failed: {counts}")
    return dict(images=images, gt_images=gt_images, pred_images=pred_images, gt_boxes=gt,
                pred_boxes=pred, tp=tp, fp=fp, fn=fn, tn=None, precision=_ratio(tp, pred),
                recall=_ratio(tp, gt), f1=_ratio(2*tp, gt+pred), invariants=checks)


def _presence(task, counts, pairs):
    tp, fn, fp, tn, ignored = (counts[k] for k in ("tp", "fn", "fp", "tn", "ignored"))
    if tp+fn+fp+tn+ignored != pairs:
        raise RuntimeError("presence count invariant failed")
    known_negatives = task == "spills"
    return dict(pairs=pairs, scored=pairs-ignored, tp=tp, fn=fn,
                fp=fp if known_negatives else None, tn=tn if known_negatives else None,
                ignored=ignored, ignored_pred_positive=counts["ignored_pred_positive"],
                precision=_ratio(tp, tp+fp) if known_negatives else None, recall=_ratio(tp, tp+fn),
                f1=_ratio(2*tp, 2*tp+fp+fn) if known_negatives else None)


def _summary(task, names, images, ids, threshold, rows=None):
    image_gt, image_pred = set(), set()
    all_boxes, all_photos, per_class = Counter(), Counter(), {}
    for cls, name in enumerate(names):
        boxes, photos = Counter(), Counter()
        cells = [images[i][cls] for i in ids]
        gt_images = pred_images = 0
        for image, cell in zip(ids, cells):
            pairs, fp_indices = [], []
            for (index, conf), target in zip(cell.ranked, cell.matches[.5]):
                if conf < threshold:
                    break  # match of a rank does not depend on lower-scored candidates
                if target < 0:
                    fp_indices.append(index)
                else:
                    pairs.append([index, target])
            used = {target for _, target in pairs}
            fn_indices = [i for i in cell.gt_indices if i not in used]
            ng, nd = len(cell.gt_indices), len(pairs) + len(fp_indices)
            counts = dict(gt_boxes=ng, pred_boxes=nd, tp=len(pairs), fp=len(fp_indices), fn=len(fn_indices))
            boxes.update(counts)
            if ng:
                gt_images += 1
                image_gt.add(image)
                decision = "tp" if nd else "fn"
            elif task == "spills":
                decision = "fp" if nd else "tn"
            else:
                decision = "ignored"
                photos["ignored_pred_positive"] += bool(nd)
            if nd:
                pred_images += 1
                image_pred.add(image)
            photos[decision] += 1
            if rows is not None:
                rows[image]["per_class"][name] = dict(**counts, tp_pairs=pairs, fp_indices=fp_indices,
                                                       fn_indices=fn_indices, presence=decision)
        ranked = _ranked(cells)
        aps = {f"{iou:.2f}": _ap101((cell.matches[iou][j] >= 0 for _, cell, j in ranked),
                                  boxes["gt_boxes"]) for iou in IOUS}
        per_class[name] = dict(class_id=cls, box=_box_metrics(boxes, len(ids), gt_images, pred_images),
                               presence=_presence(task, photos, len(ids)), ap50=aps["0.50"],
                               ap50_95=_mean(aps.values()), ap_by_iou=aps)
        all_boxes.update(boxes)
        all_photos.update(photos)
    classes = per_class.values()
    return dict(images=len(ids), per_class=per_class,
                box_micro=_box_metrics(all_boxes, len(ids), len(image_gt), len(image_pred)),
                box_macro={k: _mean(c["box"][k] for c in classes) for k in ("precision", "recall", "f1")},
                presence_micro=_presence(task, all_photos, len(ids)*len(names)),
                map50=_mean(c["ap50"] for c in classes), map50_95=_mean(c["ap50_95"] for c in classes))


def _evaluate(task, names, gt, raw, threshold, metadata=None, partition=False):
    threshold = _unit(threshold, "threshold")
    images = _prepare(task, names, gt, raw, IOUS)
    ids = sorted(images)
    rows = {i: {"id": i, "per_class": {}, "discarded_border_candidates": len(raw[i]) - sum(len(c.ranked) for c in images[i])} for i in ids}
    report = _summary(task, names, images, ids, threshold, rows)
    report.update(task=task, threshold=threshold, box_match_iou=.5, method=METHOD.copy(),
                  discarded_border_candidates=sum(row["discarded_border_candidates"] for row in rows.values()))
    if metadata is not None:
        for key in ("group", "source"):
            buckets = defaultdict(list)
            for i in ids:
                value = metadata[i].get(key) or None
                rows[i][key] = value
                if partition:
                    if value is None:
                        raise ValueError(f"manifest: missing {key} for spills test ID {i!r}")
                    buckets[value].append(i)
            if partition:
                report["by_" + key] = {value: _summary(task, names, images, bucket, threshold)
                                       for value, bucket in sorted(buckets.items())}
    return report, list(rows.values())


def score_predictions(task, class_names, ground_truth, predictions, threshold):
    """Pure scoring API: return (metrics dict, per-image rows), write nothing.

    Supply JSON-compatible rows described above, with classes already mapped to the
    same IDs 0..len(class_names)-1, and complete image coverage (including []).
    """
    return _evaluate(task, class_names, ground_truth, predictions, threshold)


def _calibration(task, names, gt, raw, thresholds):
    images = _prepare(task, names, gt, raw, (.5,))
    stats = []
    for cls in range(len(names)):
        cells = [row[cls] for row in images.values()]
        ranked = _ranked(cells)
        negative_scores = [-score for score, _, _ in ranked]
        prefix_tp = [0, *accumulate(cell.matches[.5][j] >= 0 for _, cell, j in ranked)]
        stats.append((sum(len(c.gt_indices) for c in cells), negative_scores, prefix_tp))
    grid, best_key, best = [], None, None
    for t in thresholds:
        t = _unit(t, "threshold grid")
        f1 = {}
        for name, (ng, scores, hits) in zip(names, stats):
            nd = bisect_right(scores, -t)
            f1[name] = Fraction(2*hits[nd], ng+nd) if ng+nd else None
        defined = [v for v in f1.values() if v is not None]
        macro = sum(defined) / len(defined) if defined else None
        point = dict(threshold=t, macro_f1=float(macro) if macro is not None else None,
                     per_class_f1={k: float(v) if v is not None else None for k, v in f1.items()})
        grid.append(point)
        if macro is not None:
            # Exact F1 and decimal grid distances: binary float noise must not select a tie.
            distance = abs(Fraction(str(t)) - Fraction(1, 4))
            key = (macro, -distance, -t)
            if best_key is None or key > best_key:
                best_key, best = key, point
    if best is None:
        raise ValueError("no defined validation macro-F1 at any grid threshold")
    return dict(task=task, split="val", images=len(images), box_match_iou=.5,
                discarded_border_candidates=sum(len(raw[i]) - sum(len(c.ranked) for c in cells) for i,cells in images.items()),
                objective="max defined-class mean box F1; tie nearest 0.25, then lower",
                threshold=best["threshold"], macro_f1=best["macro_f1"], grid=grid)


@contextmanager
def _atomic_text(path):
    # Keep an existing result intact on serialization or disk errors (Windows: close before replace).
    stream = NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False)
    tmp = Path(stream.name)
    try:
        with stream:
            yield stream
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _write_json(path, value):
    with _atomic_text(path) as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")


def _write_counts(path, report):
    records = []
    for name, c in report["per_class"].items():
        box = {k: v for k, v in c["box"].items() if k != "invariants"}
        presence = {"presence_"+k: v for k, v in c["presence"].items()}
        records.append(dict(class_id=c["class_id"], class_name=name, **box, **presence,
                            ap50=c["ap50"], ap50_95=c["ap50_95"]))
    with _atomic_text(path) as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def _run(args):
    contract = _read_json(ROOT / "ml/kontrak.json")
    task = args.task
    names, op = contract["models"][task], contract["operating_point"]
    if op["box_match_iou"] != .5:
        raise ValueError("this evaluator requires contract box_match_iou = 0.50")
    results = ROOT / "ml/results"
    calibrate = args.command == "calibrate"
    split = "val" if calibrate else args.split
    if not calibrate:
        lock = _read_json(results / "lock.json")
        try:
            threshold = _unit(lock["tasks"][task]["threshold"], f"lock.json: tasks.{task}.threshold")
        except (TypeError, KeyError) as exc:
            raise ValueError(f"lock.json: missing tasks.{task}.threshold") from exc
    gt, metadata = load_split(ROOT / contract["source"] / task, split, len(names))
    raw_path = contract["raw"].format(task=task, split=split)
    raw = _read_json(ROOT / raw_path)
    if calibrate:
        data = _calibration(task, names, gt, raw, op["thresholds"])
        output = results / f"{task}_calibration.json"
    else:
        data, rows = _evaluate(task, names, gt, raw, threshold, metadata, (task, split) == ("spills", "test"))
        base = f"{task}_{split}"
        errors, counts = results / f"{base}_errors.jsonl", results / f"{base}_per_class.csv"
        output = results / f"{base}_metrics.json"
        data.update(split=split, threshold_source=f"ml/results/lock.json:tasks.{task}.threshold",
                    files={"per_image": errors.name, "per_class": counts.name})
        with _atomic_text(errors) as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
        _write_counts(counts, data)
    data["raw"] = raw_path
    _write_json(output, data)
    print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("calibrate", help="select a shared threshold on validation only").add_argument("task", choices=TASKS)
    ev = subs.add_parser("evaluate", help="score using ml/results/lock.json; never recalibrate")
    ev.add_argument("task", choices=TASKS)
    ev.add_argument("split", choices=("val", "test"))
    args = parser.parse_args(argv)
    try:
        _run(args)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        parser.exit(2, f"score: {exc}\n")


if __name__ == "__main__":
    main()
