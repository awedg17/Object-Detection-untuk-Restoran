"""Uji eksportir v1 dengan video asli dalam paket. Tidak membuat video/GT baru."""
import subprocess
import unittest
from contextlib import closing
from fractions import Fraction
from itertools import islice
from pathlib import Path

if __package__:
    from . import export_video as ev
else:
    import export_video as ev

ML = Path(__file__).resolve().parent
DATA = ML / 'work/v1/data'
COFFEE = DATA / 'events/spill/coffee_cleanup.mp4'
VFR = DATA / 'events/caviar/LeftBag.mp4'


class ExportTests(unittest.TestCase):
    def test_real_vfr_pts_and_pixels(self):
        media = ev.probe_video(VFR)
        self.assertEqual(media.time_base, Fraction(1, 12800))
        with closing(ev.sample_frames(VFR, media)) as frames:
            first = list(islice(frames, 4))
        # Probe independen: PTS frame #7 = 6656 (0,52 s), bukan 0,50 s atau 7/fps.
        self.assertEqual([(i, pts) for i, pts, _ in first], [(0, 0), (7, 6656), (19, 12800), (32, 19456)])
        raw7 = subprocess.check_output(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(VFR),
            '-map', '0:v:0', '-vf', r'select=eq(n\,7)', '-frames:v', '1',
            '-pix_fmt', 'bgr24', '-f', 'rawvideo', 'pipe:1'])
        self.assertEqual(first[1][2].tobytes(), raw7, 'PTS harus menunjuk piksel frame yang sama')

    def test_locked_inputs_and_exact_predict_kwargs(self):
        lock = ev.checked_lock()
        self.assertEqual(ev.predict_kwargs(lock), dict(imgsz=640, conf=.001, iou=.7, max_det=300,
            augment=False, rect=False, device=0, half=False, batch=4, verbose=False, save=False))
        self.assertEqual([lock['tasks'][task]['threshold'] for task in ('objects', 'spills')], [.35, .15])
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            other = Path(tmp) / 'lock.json'
            other.write_bytes((ML / 'results/lock.json').read_bytes() + b' ')
            with self.assertRaisesRegex(ValueError, 'SHA-256 lock'):
                ev.checked_lock(other)
        expected = ['person', 'plate', 'bowl', 'cup', 'bag', 'phone']
        ev.check_names(dict(enumerate(expected)), expected)
        for wrong in [dict(enumerate(expected[::-1])), dict(enumerate(expected, 1))]:
            with self.assertRaisesRegex(ValueError, 'kelas'):
                ev.check_names(wrong, expected)

    def test_postprocess_frozen_candidates(self):
        import json
        data = json.loads((ML / 'results/objects_val.json').read_text())
        rows = [r for group in data.values() for r in group]
        pos = next(r for r in rows if r[1] >= .35 and r[4] > r[2] and r[5] > r[3])
        low = next(r for r in rows if r[1] < .35 and r[4] > r[2] and r[5] > r[3])
        edge = next(r for r in rows if r[4] == r[2] or r[5] == r[3])
        names = ['person', 'plate', 'bowl', 'cup', 'bag', 'phone']
        boxes, trace = ev.postprocess([low, edge, pos], names, pos[1])  # batas inklusif
        self.assertEqual(boxes, [dict(label=names[pos[0]], box=pos[2:], score=pos[1])])
        self.assertEqual((trace['kept'], trace['discarded_border']), ([2], [1]))
        self.assertEqual(ev.postprocess([low, edge], names, .35)[0], [])
        for bad in [[*low[:2], .5, 0, .5, 1], [*low[:2], 1, 1, 0, 1], [*low[:2], 0, 0, float('nan'), 1],
                    [99, *low[1:]], [low[0], float('inf'), *low[2:]]]:
            with self.subTest(row=bad), self.assertRaises(ValueError):
                ev.postprocess([bad], names, .35)

    def test_cli_refuses_existing_and_frozen_outputs(self):
        import sys
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / 'existing.json'
            out.write_bytes(b'pertahankan')
            side = Path(tmp) / 'taken.trace.json'
            side.write_bytes(b'jangan ganti')
            for dest, error in [(out, 'sudah ada'), (Path(tmp) / 'taken.json', 'sudah ada'),
                                (DATA / 'jangan-dibuat-export.json', 'beku')]:
                run = subprocess.run([sys.executable, '-B', str(ML / 'export_video.py'),
                    '--video', str(COFFEE), '--out', str(dest)], capture_output=True, text=True)
                self.assertNotEqual(run.returncode, 0, 'CLI wajib menolak output terlarang')
                self.assertIn(error, run.stderr)
            self.assertEqual(out.read_bytes(), b'pertahankan')
            self.assertEqual(side.read_bytes(), b'jangan ganti')
            self.assertFalse((DATA / 'jangan-dibuat-export.json').exists())
            self.assertFalse((Path(tmp) / 'taken.json').exists())

    def test_demo_trace_reconstructs_every_observed_frame(self):
        import hashlib
        import json
        from collections import Counter
        folder = ML.parent / 'demo/v1'
        target = folder / 'coffee_cleanup.json'
        self.assertTrue(target.is_file(), 'Jalankan eksportir pada MP4 asli dahulu')
        replay = json.loads(target.read_bytes())
        trace = json.loads((folder / 'coffee_cleanup.trace.json').read_bytes())
        video = folder / 'coffee_cleanup.mp4'
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        self.assertEqual(sha(video), sha(COFFEE))
        self.assertEqual(trace['video_sha256'], sha(video))
        self.assertEqual(trace['replay_sha256'], sha(target))
        self.assertEqual(trace['lock_sha256'], sha(ML / 'results/lock.json'))
        conf = json.loads((ML / 'results/lock.json').read_bytes())
        names = json.loads((ML / 'kontrak.json').read_bytes())['models']
        self.assertEqual(trace['exporter_sha256'], sha(ML / 'export_video.py'))
        self.assertEqual(trace['predict_kwargs'], ev.predict_kwargs(conf))
        self.assertEqual(trace['models'], conf['tasks'])
        self.assertEqual(trace['class_names'], names)
        self.assertEqual(set(replay), {'version', 'video', 'frames'})
        self.assertEqual((replay['version'], replay['video']), (1, video.name))
        pts = json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
            '-show_entries','frame=pts:stream=time_base','-of','json',str(video)]))
        tb = Fraction(pts['streams'][0]['time_base'])
        first = {}
        for i, f in enumerate(pts['frames']):
            first.setdefault(int(f['pts'] * tb * 2), (i, f['pts']))
        self.assertEqual(len(first), 64)
        self.assertEqual([(f['frame_index'], f['pts']) for f in trace['samples']], list(first.values()))
        counts = Counter({label: 0 for ns in names.values() for label in ns})
        for frame, sample in zip(replay['frames'], trace['samples'], strict=True):
            self.assertEqual(frame['t'], float(sample['pts'] * tb))
            boxes = []
            for task, labels in names.items():
                part = sample['tasks'][task]
                kept, border = [], []
                for i, (c, s, x1, y1, x2, y2) in enumerate(part['raw']):
                    self.assertTrue(0 <= s <= 1 and 0 <= x1 <= x2 <= 1 and 0 <= y1 <= y2 <= 1)
                    self.assertIn(c, range(len(labels)))
                    if x1 == x2 or y1 == y2:
                        self.assertTrue((x1 == x2 and x1 in (0, 1)) or (y1 == y2 and y1 in (0, 1)))
                        border.append(i)
                    elif s >= conf['tasks'][task]['threshold']:
                        kept.append(i)
                        counts[labels[c]] += 1
                        boxes.append(dict(label=labels[c], score=s, box=[x1, y1, x2, y2]))
                self.assertEqual((kept, border), (part['kept'], part['discarded_border']))
            self.assertEqual(frame, dict(t=frame['t'], boxes=boxes))  # termasuk []
        self.assertEqual(dict(counts), trace['counts']['boxes_by_label'])
        self.assertEqual(trace['counts']['empty_samples'], sum(not f['boxes'] for f in replay['frames']))
        self.assertEqual(trace['counts']['samples'], len(first))
        self.assertEqual(sum(counts.values()), trace['counts']['boxes'])
        self.assertGreater(sum(counts.values()), 0)


if __name__ == '__main__':
    unittest.main()
