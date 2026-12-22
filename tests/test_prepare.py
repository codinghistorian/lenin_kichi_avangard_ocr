"""Fail-closed checks for the image handoff. No original scans required."""
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from tools import prepare


class PreparationTests(unittest.TestCase):
    def test_request_scope(self):
        for source in prepare.PILOT:
            self.assertIsNotNone(prepare.valid_source(source))
        for bad in ("../seonbong/1932.02.08-2.jpg", "lenin_kichi/1952/1953-01-03-01.tif",
                    "seonbong/1932.02.08-2.jpg.extra", "seonbong/1932.02.08-2.jpg\n"):
            self.assertIsNone(prepare.valid_source(bad))
        with self.assertRaisesRegex(ValueError,"outside designated batch"):
            prepare.inspect("seonbong/1932.01.12-1.jpg", "release")

    def test_handoff_checks_length_and_digest(self):
        pixels = bytes(range(12))
        meta = dict(width=2, height=2, mode="RGB", source=prepare.PILOT[0], sha256='0'*64,
                    pixel_sha256=hashlib.sha256(pixels).hexdigest(),git_blob='1'*40)
        with tempfile.TemporaryDirectory() as temp, patch.object(prepare, "ROOT", Path(temp).resolve()):
            for invalid in (pixels[:-1], pixels+b'!', bytes(12)):
                with self.assertRaisesRegex(ValueError, "raster handoff"):
                    prepare.publish(meta,io.BytesIO(invalid))
            self.assertEqual(list(Path(temp).iterdir()),[])
            prepare.publish(meta,io.BytesIO(pixels))
            png = Path(temp) / meta["image"]
            with Image.open(png) as copy:
                self.assertEqual(copy.tobytes(), pixels)
                self.assertFalse(copy.info)
            png.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,"changed PNG"):
                prepare.publish(meta,io.BytesIO(pixels))
            self.assertEqual(png.read_bytes(),b'changed')

    def test_jpeg_unexpected_metadata_and_trailing_data(self):
        class Example:
            mode, format = "RGB", "JPEG"
            applist = [("APP0", b'JFIF\0'+bytes(9)), ("APP1", b'Exif\0\0'),
                       ("APP13",b'Photoshop 3.0\0'), ("APP1",b'http://ns.adobe.com/xap/1.0/\0'),
                       ("APP14",b'Adobe'+bytes(7))]

            def getexif(self):
                return {}
        ex = Example()
        with self.assertRaisesRegex(ValueError,"unexpected JPEG profile"):
            prepare.check_structure(b'\xff\xd8\xff\xd9tail', ex)
        ex.applist[1] = ("APP1", b'Exif\0\0https://example.invalid/')
        with self.assertRaisesRegex(ValueError,"unexpected metadata content"):
            prepare.check_structure(b'\xff\xd8\xff\xd9', ex)
