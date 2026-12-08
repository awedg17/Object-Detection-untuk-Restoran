"""Unit test untuk ml/export_wedetect.py tanpa memerlukan bobot atau GPU."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ml.export_wedetect import normalize_boxes, parse_zones


class ExportWeDetectTests(unittest.TestCase):
    def test_parse_zones_supports_reference_and_list_formats(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = root / 'ref.json'
            ref.write_text(json.dumps({
                'zone': {
                    'name': 'Meja 1',
                    'area': [[0.1, 0.2], [0.5, 0.2], [0.5, 0.6], [0.1, 0.6]],
                    'seat': [[0.0, 0.6], [0.6, 0.6], [0.6, 0.9], [0.0, 0.9]],
                    'floor': False,
                }
            }), encoding='utf8')
            self.assertEqual(len(parse_zones(ref)), 1)

            floor_only = root / 'floor.json'
            floor_only.write_text(json.dumps([
                {'name': 'Lantai', 'area': [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9]], 'floor': True}
            ]), encoding='utf8')
            self.assertEqual(parse_zones(floor_only), [])

    def test_normalize_boxes_clamps_and_drops_degenerate(self):
        rows = [
            {'label': 'plate', 'score': 0.85, 'box': [-10.0, 60.0, 320.0, 240.0]},
            {'label': 'cup', 'score': 0.40, 'box': [700.0, 10.0, 720.0, 50.0]},
        ]
        out = normalize_boxes(rows, 640, 480)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]['label'], 'plate')
        self.assertEqual(out[0]['box'], [0.0, 0.125, 0.5, 0.5])


if __name__ == '__main__':
    unittest.main()
