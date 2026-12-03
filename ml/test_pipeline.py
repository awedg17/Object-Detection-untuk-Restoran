import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Pipeline(unittest.TestCase):
    def test_test_inference_refuses_absent_or_mismatched_lock(self):
        import tempfile
        from pipeline import verify_lock, digest
        from pathlib import Path
        with tempfile.TemporaryDirectory() as t:
            d=Path(t); weights=d/'best.pt'; lock=d/'lock.json'; weights.write_bytes(b'weights')
            with self.assertRaisesRegex(ValueError,'lock'): verify_lock('objects', weights, lock)
            lock.write_text(json.dumps({'tasks':{'objects':{'sha256':'wrong','threshold':0.2}}}),encoding='utf8')
            with self.assertRaisesRegex(ValueError,'lock'): verify_lock('objects', weights, lock)
            self.assertNotEqual(digest(weights),'wrong')

    def test_full_run_refuses_missing_smoke_or_existing_run(self):
        import tempfile
        from pipeline import fit_preflight
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); dst=d/'objects'; receipt=d/'smoke.json'
            with self.assertRaisesRegex(ValueError,'smoke'): fit_preflight(dst,receipt)
            receipt.write_text(json.dumps({'reload_ok':True,'batches':2}),encoding='utf8')
            fit_preflight(dst,receipt); dst.mkdir()
            with self.assertRaises(FileExistsError): fit_preflight(dst,receipt)

    def test_training_spec_cannot_route_to_holdout(self):
        from pipeline import train_spec
        for name, ntrain, nval in [('objects',297,92),('spills',244,93)]:
            path, spec = train_spec(name)
            self.assertTrue(path.is_file())
            self.assertNotIn('test', spec)
            self.assertEqual(len(list((Path(spec['path'])/spec['train']).glob('*.jpg'))), ntrain)
            self.assertEqual(len(list((Path(spec['path'])/spec['val']).glob('*.jpg'))), nval)

    def test_audit_selects_only_real_training_examples(self):
        p = subprocess.run([sys.executable, '-B', str(HERE/'pipeline.py'), 'audit'], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads((HERE/'results'/'audit.json').read_text(encoding='utf8'))
        self.assertEqual(data['verified_assets'], 1847)
        self.assertEqual(data['decoded'], {'objects': 449, 'spills': 357})
        self.assertEqual(set(x['class'] for x in data['examples']), {'person','plate','bowl','cup','bag','phone','liquid_spill','negative_spill','smallest_phone'})
        self.assertTrue(all('/train/' in x['file'] for x in data['examples']))
        self.assertTrue((HERE/'results'/'train_labels.jpg').is_file())


if __name__ == '__main__':
    unittest.main()
