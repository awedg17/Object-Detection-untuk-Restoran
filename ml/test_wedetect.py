import unittest

from ml.wedetect import compare_frame


class WeDetectCropTest(unittest.TestCase):
    def test_native_crop_remaps_then_deduplicates_per_class_and_keeps_full_frame_people(self):
        from PIL import Image
        frame = Image.new('RGB', (200, 100))
        frame.putpixel((50, 20), (255, 0, 0))
        person = dict(label='person', score=.8, box=[40, 10, 100, 95])
        plate = dict(label='plate', score=.5, box=[60, 30, 80, 50])
        other_plate = dict(label='plate', score=.5, box=[120, 42, 132, 54])
        calls = []

        def detect(image):
            calls.append(image.size)
            if image.size == frame.size:
                return [person, plate, other_plate]
            self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))
            return [dict(label=label, score=.9, box=box) for label, box in (
                ('plate', [10, 10, 30, 30]), ('bowl', [10, 10, 30, 30]),
                ('phone', [22, 21, 28, 25]), ('phone', [0, 55, 4, 60]),
                ('person', [2, 2, 7, 9]))]

        a, b, _, _ = compare_frame(frame, [[(.25, .20), (.75, .20), (.75, .80), (.45, .80), (.25, .60)]], detect)
        self.assertEqual(calls, [(200, 100), (100, 60)])
        self.assertEqual(a, [person, plate, other_plate])
        self.assertEqual([x for x in b if x['label'] == 'person'], [person])
        self.assertEqual([(x['label'], x['box'], x['score']) for x in b if x['label'] != 'person'], [
            ('plate', [60, 30, 80, 50], .9), ('bowl', [60, 30, 80, 50], .9),
            ('phone', [72, 41, 78, 45], .9), ('plate', [120, 42, 132, 54], .5)])

    def test_mode_a_never_calls_detector_on_crop(self):
        from PIL import Image
        frame = Image.new('RGB', (200, 100))

        def detect(image):
            self.assertIs(image, frame)
            return []

        a, b, _, _ = compare_frame(frame, [], detect)
        self.assertEqual((a, b), ([], []))
