from pathlib import Path
from urllib.request import urlopen
import subprocess, sys, time
root = Path(__file__).resolve().parent
p = subprocess.Popen([sys.executable, str(root / 'app.py'), '--test'], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
try:
    address = p.stdout.readline().strip()
    assert address.startswith('http://127.0.0.1:'), f'launcher missing: {p.stderr.read()}'
    for path, needle in [('/', b'Import MP4'),('/ui.mjs', b'validateDetections'),('/engine.mjs', b'createEngine')]:
        with urlopen(address+path, timeout=3) as r:
            assert needle in r.read(), path
    print('PASS: launcher serves dashboard and real JS modules')
finally:
    p.terminate()
    p.wait(timeout=5)
