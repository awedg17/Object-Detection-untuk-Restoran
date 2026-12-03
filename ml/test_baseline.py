"""Uji pemetaan tanpa PyTorch, bobot atau data gambar."""
import unittest


class BaselineTest(unittest.TestCase):
    def test_mapper_coco_hanya_nama_yang_sah(self):
        from baseline import map_coco_ids

        objects = ['person', 'plate', 'bowl', 'cup', 'bag', 'phone']
        names = {0: 'person', 24: 'backpack', 26: 'handbag', 28: 'suitcase',
                 40: 'wine glass', 41: 'cup', 45: 'bowl', 67: 'cell phone',
                 80: 'plate', 81: 'liquid_spill'}
        expected = {0: 0, 24: 4, 26: 4, 41: 3, 45: 2, 67: 5}
        self.assertEqual(map_coco_ids(names, objects), expected)
        # ID dibaca dari nama checkpoint, bukan tabel angka kebetulan benar.
        self.assertEqual(map_coco_ids({k + 2: v for k, v in names.items()}, objects),
                         {k + 2: v for k, v in expected.items()})


    def test_hasil_hilang_bukan_kotak_kosong(self):
        from pathlib import Path
        from types import SimpleNamespace
        from baseline import collect_results

        path = Path('val.jpg').resolve()
        # Iterator kosong (mis. JPEG gagal dibaca), atau task tanpa boxes.
        with self.assertRaises(ValueError):
            collect_results([], {path: 'id1'}, {}, 0.001, 300)
        with self.assertRaises(ValueError):
            collect_results([SimpleNamespace(path=path, boxes=None)],
                            {path: 'id1'}, {}, 0.001, 300)


if __name__ == '__main__':
    unittest.main()
