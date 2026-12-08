import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path, PureWindowsPath
import re
from shutil import which
from socket import SHUT_WR
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic
from urllib.parse import quote, unquote
import webbrowser

ROOT = Path(__file__).resolve().parent
FILES = {'/': ('index.html', 'text/html'), '/ui.mjs': ('ui.mjs', 'text/javascript'), '/engine.mjs': ('engine.mjs', 'text/javascript')}
MAX_VIDEO_BYTES = 128 * 1024 * 1024
PROCESSING = Lock()


class ProcessError(Exception):
    pass


class LocalApp(BaseHTTPRequestHandler):
    def do_POST(self):
        self.close_connection = True  # Rejections may leave unread bytes on this connection.
        try:
            length, name, detector, zones = self.process_headers()
            if not PROCESSING.acquire(blocking=False):
                raise ProcessError(409, 'Video lain sedang diproses. Tunggu sampai selesai, lalu coba lagi.')
            try:
                replay = self.process_video(length, name, detector, zones)
            finally:
                PROCESSING.release()
        except ProcessError as exc:
            status, error = exc.args
        except TimeoutError:
            status, error = 408, 'Unggahan MP4 terhenti. Pilih ulang video dan coba lagi.'
        except subprocess.TimeoutExpired:
            status, error = 504, 'Inferensi melebihi 15 menit. Coba klip MP4 yang lebih pendek.'
        except subprocess.CalledProcessError as exc:
            self.log_error('Exporter v1 (%s): %s', exc.returncode, exc.stderr[-4000:].decode('utf-8', 'replace'))
            status, error = 422, 'Ekspor v1 gagal. Lihat terminal untuk detail MP4, CUDA, atau artefak model.'
        except (OSError, ValueError) as exc:
            self.log_error('Pemrosesan lokal gagal: %s', exc)
            status, error = 500, 'Hasil lokal tidak tersedia. Periksa ruang disk, izin, dan pesan di terminal.'
        else:
            return self.send_json(200, replay)
        self.send_json(status, {'error': error})

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)
        try:
            self.connection.shutdown(SHUT_WR)
            # Windows may discard the response when closing with unread upload data.
            if status >= 400:
                deadline, left = monotonic() + .2, 1024 * 1024
                while left and (remaining := deadline - monotonic()) > 0:
                    self.connection.settimeout(remaining)
                    chunk = self.rfile.read1(min(left, 65536))
                    if not chunk:
                        break
                    left -= len(chunk)
        except OSError:
            pass

    def process_headers(self):
        if self.path != '/process':
            raise ProcessError(404, 'Gunakan POST /process.')
        values = self.headers.get_all
        host = values('Host', [])
        port = '' if self.server.server_port == 80 else f':{self.server.server_port}'
        if (self.client_address[0] != '127.0.0.1'
                or host not in ([f'127.0.0.1{port}'], [f'localhost{port}'])
                or values('Origin') != [f'http://{host[0]}']
                or values('Sec-Fetch-Site') not in (None, ['same-origin'])):
            raise ProcessError(403, 'Buka aplikasi dari alamat loopback yang dicetak di terminal.')
        if 'Transfer-Encoding' in self.headers:
            raise ProcessError(400, 'Kirim MP4 mentah dengan Content-Length, tanpa Transfer-Encoding.')
        if 'Expect' in self.headers:
            raise ProcessError(417, 'Kirim MP4 langsung tanpa header Expect.')
        content_length = values('Content-Length', [])
        if not content_length:
            raise ProcessError(411, 'Content-Length wajib diisi.')
        if len(content_length) != 1 or not re.fullmatch('[1-9][0-9]*', content_length[0]):
            raise ProcessError(400, 'Content-Length harus satu bilangan bulat positif.')
        if len(content_length[0]) > len(str(MAX_VIDEO_BYTES)) or int(content_length[0]) > MAX_VIDEO_BYTES:
            raise ProcessError(413, 'Ukuran MP4 melebihi 128 MiB. Pilih klip lebih kecil.')
        mime = [value.lower() for value in values('Content-Type', [])]
        if mime not in (['video/mp4'], ['application/octet-stream']) or 'Content-Encoding' in self.headers:
            raise ProcessError(415, 'Kirim berkas MP4 mentah, bukan formulir atau data terkompresi HTTP.')
        if self.headers.defects:
            raise ProcessError(400, 'Header unggahan MP4 tidak valid.')
        names = values('X-Video-Name', [])
        try:
            name = unquote(names[0], errors='strict') if len(names) == 1 and len(names[0]) <= 720 else ''
        except UnicodeError:
            name = ''
        if (not 4 < len(name.encode('utf-8')) <= 240 or name != name.strip()
                or not name.lower().endswith('.mp4') or quote(name, safe="!*'()") != names[0]
                or any(c in '<>:"/\\|?*' or ord(c) < 32 or 127 <= ord(c) <= 159 for c in name)
                or PureWindowsPath(name).is_reserved()):
            raise ProcessError(400, 'X-Video-Name harus berisi nama berkas .mp4 tanpa jalur, dikodekan encodeURIComponent.')
        detectors = values('X-Detector', [])
        detector = detectors[0].lower() if len(detectors) == 1 else 'v1'
        if len(detectors) > 1 or detector not in ('v1', 'wedetect', 'wedetect-spill'):
            raise ProcessError(400, 'X-Detector harus v1, wedetect, atau wedetect-spill.')
        zone_headers = values('X-Zones', [])
        zones = []
        if len(zone_headers) > 1 or (zone_headers and len(zone_headers[0]) > 16384):
            raise ProcessError(400, 'Header X-Zones tidak valid atau terlalu besar.')
        if zone_headers:
            try:
                zones = json.loads(zone_headers[0])
                if not isinstance(zones, list) or any(
                        not isinstance(poly, list) or len(poly) < 3 or any(
                            not isinstance(pt, list) or len(pt) != 2 or not all(
                                isinstance(v, (int, float)) and 0.0 <= v <= 1.0 for v in pt)
                            for pt in poly)
                        for poly in zones):
                    raise ValueError
            except ValueError as exc:
                raise ProcessError(400, 'X-Zones harus berupa JSON daftar poligon [0, 1].') from exc
        return int(content_length[0]), name, detector, zones

    def process_video(self, length, name, detector='v1', zones=()):
        self.connection.settimeout(30)
        remaining = min(length, 16)
        header = self.rfile.read(remaining)
        if len(header) != remaining:
            raise ProcessError(400, 'Unggahan MP4 terpotong. Coba kirim ulang.')
        ftyp_size = int.from_bytes(header[:4], 'big')
        if len(header) != 16 or header[4:8] != b'ftyp' or not 16 <= ftyp_size <= length or ftyp_size % 4:
            raise ProcessError(415, 'Header MP4 tidak valid. Ekspor ulang video sebagai MP4.')
        runtime = ROOT / 'ml/.venv/Scripts/python.exe'
        exporter_name = 'ml/export_video.py' if detector == 'v1' else 'ml/export_wedetect.py'
        exporter = ROOT / exporter_name
        if not runtime.is_file() or not exporter.is_file():
            raise ProcessError(503, f'Siapkan ml/.venv/Scripts/python.exe dan {exporter_name} di proyek ini.')
        if not which('ffmpeg') or not which('ffprobe'):
            raise ProcessError(503, 'Pastikan ffmpeg dan ffprobe tersedia di PATH, lalu jalankan ulang aplikasi.')
        with TemporaryDirectory(prefix='video-process-') as tmp:
            video, out = Path(tmp) / 'upload.mp4', Path(tmp) / 'replay.json'
            # Client name is metadata only, never a filesystem path or CLI argument.
            with video.open('xb') as f:
                f.write(header)
                remaining = length - len(header)
                while remaining:
                    chunk = self.rfile.read(min(remaining, 1024 * 1024))
                    if not chunk:
                        raise ProcessError(400, 'Unggahan MP4 terpotong. Coba kirim ulang.')
                    f.write(chunk)
                    remaining -= len(chunk)
            cmd = [runtime, '-B', exporter, '--video', video, '--out', out]
            if detector != 'v1':
                if zones:
                    zones_file = Path(tmp) / 'zones.json'
                    zones_file.write_text(json.dumps(zones), encoding='utf8')
                    cmd.extend(['--zones', zones_file])
                if detector == 'wedetect-spill':
                    cmd.append('--with-spill')
            env = dict(os.environ, TMPDIR=tmp, TEMP=tmp, TMP=tmp)
            subprocess.run(cmd, cwd=tmp, env=env, capture_output=True, timeout=900, check=True)
            replay = json.loads(out.read_bytes())
            if (not isinstance(replay, dict) or replay.get('version') != 1 or replay.get('video') != video.name
                    or not isinstance(replay.get('frames'), list) or not replay['frames']):
                raise ValueError('Exporter v1 menghasilkan JSON replay yang tidak valid')
            replay['video'] = name
        return replay

    def do_GET(self):
        target = FILES.get(self.path)
        if not target:
            self.send_error(404)
            return
        name, mime = target
        body = (ROOT / name).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'unsafe-inline'; media-src blob:; img-src 'self' blob: data:; object-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--test', action='store_true')
    presets = {
        'kopi': 'demo/v1/coffee_cleanup',
        'meja-01': 'demo/occupied/01_meja_terisi',
        'meja-02': 'demo/occupied/02_tamu_berdiri_cahaya_berubah',
        'wedetect': 'demo/occupied/01_meja_terisi',
        'cafe': 'ml/experiments/restaurant_v2/objects/sources/PlaceB_reduced',
        'restoran': 'demo/external/restaurant_cctv_sample',
        'alarm-120': 'demo/demo_uji_alarm_120s',
    }
    parser.add_argument('--demo', nargs='?', const='kopi', choices=presets,
                        help='Putar MP4, prediksi dan zona yang berpasangan (default: kopi)')
    parser.add_argument('--port', type=int, default=8769)
    args = parser.parse_args()
    if args.demo:
        base = presets[args.demo]
        reference = {
            'kopi': 'demo/verification/coffee_reference.json',
            'cafe': 'demo/wedetect/cafe_b_zone.json',
            'restoran': 'demo/external/restaurant_cctv_zone.json',
        }.get(args.demo, base + '.reference.json')
        predictions = {
            'wedetect': 'demo/wedetect/01_meja_terisi_wedetect.json',
            'cafe': 'demo/wedetect/cafe_b_wedetect.json',
            'restoran': 'demo/external/restaurant_cctv_wedetect_mode_b.json',
            'alarm-120': 'demo/wedetect/demo_uji_alarm_120s_wedetect.json',
        }.get(args.demo, base + '.json')
        demo_files = {
            '/demo/movie': (base + '.mp4', 'video/mp4'),
            '/demo/predictions': (predictions, 'application/json'),
            '/demo/reference': (reference, 'application/json'),
        }
        for file, _ in demo_files.values():
            if not (ROOT / file).is_file():
                parser.error(f'Bahan demo belum ada: {file}. Jalankan exporter terlebih dulu.')
        FILES.update(demo_files)
    with ThreadingHTTPServer(('127.0.0.1', 0 if args.test else args.port), LocalApp) as server:
        suffix = f'/#demo={args.demo}' if args.demo in ('wedetect', 'cafe', 'restoran', 'alarm-120') else ('/#demo' if args.demo else '')
        url = f'http://127.0.0.1:{server.server_port}{suffix}'
        print(url, flush=True)
        if not args.test:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
