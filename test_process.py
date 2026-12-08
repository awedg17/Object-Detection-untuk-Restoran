"""Exercise POST /process through loopback HTTP without requiring CUDA."""
from contextlib import closing
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from socket import SHUT_WR
from threading import Thread
import unittest

from app import LocalApp


class ProcessHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), LocalApp)
        thread = Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(cls.server.shutdown)
        cls.host = f'127.0.0.1:{cls.server.server_port}'

    def post(self, body=b'not an MP4 file!', overrides=None, extra=(), truncated=False):
        headers = {'Host': self.host, 'Origin': f'http://{self.host}',
                   'Content-Length': str(len(body)), 'Content-Type': 'video/mp4',
                   'X-Video-Name': 'probe.mp4'}
        headers.update(overrides or {})
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)) as conn:
            conn.putrequest('POST', '/process', skip_host=True)
            for key, value in (*headers.items(), *extra):
                if value is not None:
                    conn.putheader(key, value)
            conn.endheaders(body)
            if truncated:
                conn.sock.shutdown(SHUT_WR)
            with conn.getresponse() as response:
                return response.status, response.headers, response.read()

    def assert_rejected(self, expected, **request):
        status, headers, body = self.post(**request)
        self.assertEqual(status, expected, body)
        self.assertEqual(headers.get_content_type(), 'application/json')
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertNotIn('Access-Control-Allow-Origin', headers)
        self.assertTrue(json.loads(body)['error'].strip())

    def test_rejects_cross_origin(self):
        self.assert_rejected(403, overrides={'Origin': 'https://example.invalid'})

    def test_rejects_missing_or_ambiguous_headers(self):
        for status, overrides, extra in [
            (403, {'Origin': None}, ()),
            (403, {'Host': 'example.invalid'}, ()),
            (403, {'Origin': 'http://127.0.0.1:1'}, ()),
            (403, {'Sec-Fetch-Site': 'cross-site'}, ()),
            (403, {}, (('Origin', f'http://{self.host}'),)),
            (411, {'Content-Length': None}, ()),
            (400, {'Content-Length': '+16'}, ()),
            (400, {'Content-Length': '0'}, ()),
            (400, {}, (('Content-Length', '16'),)),
            (400, {'Transfer-Encoding': 'chunked'}, ()),
            (413, {'Content-Length': str(128 * 1024 * 1024 + 1)}, ()),
            (415, {'Content-Type': 'multipart/form-data'}, ()),
            (415, {'Content-Encoding': 'gzip'}, ()),
            (417, {'Expect': '100-continue'}, ()),
        ]:
            with self.subTest(overrides=overrides, extra=extra):
                self.assert_rejected(status, overrides=overrides, extra=extra)

    def test_rejects_invalid_names(self):
        for name in [None, '../probe.mp4', '..%2Fprobe.mp4', 'dir%5Cprobe.mp4',
                     'C%3Aprobe.mp4', 'probe%00.mp4', '%FF.mp4', 'probe%.mp4', 'probe.mov']:
            with self.subTest(name=name):
                self.assert_rejected(400, overrides={'X-Video-Name': name})

    def test_rejects_truncated_body(self):
        self.assert_rejected(400, body=b'', overrides={'Content-Length': '64'}, truncated=True)

    def test_rejects_non_mp4_for_both_media_types(self):
        for mime in ('video/mp4', 'application/octet-stream'):
            with self.subTest(mime=mime):
                self.assert_rejected(415, overrides={'Content-Type': mime})

    def test_rejects_invalid_detector_or_zones_headers(self):
        for overrides in (
            {'X-Detector': 'unknown'},
            {'X-Zones': 'not-json'},
            {'X-Zones': json.dumps([[[0.1, 0.2], [1.5, 0.2], [0.5, 0.5]]])},
        ):
            with self.subTest(overrides=overrides):
                self.assert_rejected(400, overrides=overrides)


if __name__ == '__main__':
    unittest.main()
