"""Periksa pasangan MP4, prediksi, dan zona yang dilayani tiap preset lokal."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


class DemoPresets(unittest.TestCase):
    def test_selected_files(self):
        # Unique marker bytes test HTTP routing, not model predictions.
        with tempfile.TemporaryDirectory(prefix='.preset-test-', dir=ROOT) as tmp:
            root = Path(tmp)
            shutil.copyfile(ROOT / 'app.py', root / 'app.py')
            for key, stem in [(None, 'coffee_cleanup'), ('meja-01', '01_meja_terisi'),
                              ('meja-02', '02_tamu_berdiri_cahaya_berubah')]:
                with self.subTest(key=key):
                    base = ('demo/occupied/' if key else 'demo/v1/') + stem
                    paths = [base + '.mp4', base + '.json', base + '.reference.json' if key else 'demo/verification/coffee_reference.json']
                    for rel in paths:
                        path = root / rel
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(rel.encode())
                    cmd = [sys.executable, str(root / 'app.py'), '--test', '--demo'] + ([key] if key else [])
                    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as server:
                        try:
                            url = server.stdout.readline().strip()
                            if not url:
                                self.fail(server.stderr.read())
                            self.assertTrue(url.endswith('/#demo'), url)
                            for endpoint, rel in zip(['movie', 'predictions', 'reference'], paths):
                                with urlopen(url.split('/#')[0] + '/demo/' + endpoint, timeout=5) as response:
                                    self.assertEqual(response.read(), rel.encode())
                        finally:
                            server.terminate()


if __name__ == '__main__':
    unittest.main()
