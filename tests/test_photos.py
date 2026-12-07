"""Pictures from RAW files' own JPEG previews (photos.py)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from doubletake import photos  # noqa: E402


class SonyArwTests(unittest.TestCase):
    """1.1.3c: Sony ARW files are TIFF-based like NEFs; their JPEG preview is used the same way
    (a friend's a7R V, Nick 2026-12-05: a full-size 9504 x 6336 preview)."""

    def test_an_arw_gets_pictures(self):
        if not photos.have_pillow():
            self.skipTest("Pillow is not installed")
        import tempfile, shutil
        from fakes import jpeg_bytes, nef_with_preview
        root = Path(tempfile.mkdtemp(prefix="doubletake-arw-"))
        self.addCleanup(shutil.rmtree, root, True)
        arw = root / "DSC06115.ARW"
        arw.write_bytes(nef_with_preview(jpeg_bytes(1500, 1000)))
        self.assertIsNotNone(photos.preview_jpeg(arw))
        made = photos.picture(arw, "thumb", root / "cache")
        self.assertIsNotNone(made)
        from doubletake import checks
        self.assertEqual(checks.check_container(arw, arw.name), (True, ""))


if __name__ == "__main__":
    unittest.main()


def _box(kind: bytes, payload: bytes) -> bytes:
    import struct
    return struct.pack(">I", 8 + len(payload)) + kind + payload


def fake_cr3(jpeg: bytes) -> bytes:
    """A CR3 cut to its bones: ftyp, a moov whose first trak points at a JPEG in mdat."""
    import struct
    ftyp = _box(b"ftyp", b"crx " + b"\x00\x00\x00\x01" + b"crx isom")
    def moov(offset):
        stsz = _box(b"stsz", b"\x00" * 4 + struct.pack(">II", len(jpeg), 1))
        co64 = _box(b"co64", b"\x00" * 4 + struct.pack(">IQ", 1, offset))
        trak = _box(b"trak", _box(b"mdia", _box(b"minf", _box(b"stbl", stsz + co64))))
        return _box(b"moov", trak)
    head = ftyp + moov(0)
    offset = len(head) + 8  # the JPEG starts right after mdat's header
    return ftyp + moov(offset) + _box(b"mdat", jpeg)


def fake_orf(jpeg: bytes) -> bytes:
    """An ORF cut to its bones: IIRO, IFD0 -> EXIF -> Olympus maker note -> CameraSettings ->
    the preview (offsets counted from the maker note's start)."""
    import struct
    entry = lambda tag, typ, n, value: struct.pack("<HHI", tag, typ, n) + value
    ifd = lambda entries: struct.pack("<H", len(entries)) + b"".join(entries) + b"\x00" * 4
    exif_at = 8 + len(ifd([b"x" * 12]))
    note_at = exif_at + len(ifd([b"x" * 12]))
    # maker note: header (12) + IFD with 0x2020 -> CameraSettings IFD, then the JPEG
    mn_ifd_len = len(ifd([b"x" * 12]))
    cs_rel = 12 + mn_ifd_len
    jpg_rel = cs_rel + len(ifd([b"x" * 12, b"x" * 12]))
    note = (b"OLYMPUS\x00II\x03\x00" + ifd([entry(0x2020, 13, 1, struct.pack("<I", cs_rel))])
            + ifd([entry(0x0101, 4, 1, struct.pack("<I", jpg_rel)), entry(0x0102, 4, 1, struct.pack("<I", len(jpeg)))])
            + jpeg)
    head = b"IIRO" + struct.pack("<I", 8)
    ifd0 = ifd([entry(0x8769, 4, 1, struct.pack("<I", exif_at))])
    exif = ifd([entry(0x927C, 7, len(note), struct.pack("<I", note_at))])
    return head + ifd0 + exif + note


class CanonOlympusTests(unittest.TestCase):
    """1.1.3c: Canon CR2 / CR3 and Olympus ORF pictures from the camera's own preview."""

    def setUp(self):
        if not photos.have_pillow():
            self.skipTest("Pillow is not installed")
        import tempfile, shutil
        self.root = Path(tempfile.mkdtemp(prefix="doubletake-raw-"))
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_cr3(self):
        from fakes import jpeg_bytes
        from doubletake import checks
        jpg = jpeg_bytes(1500, 1000)
        f = self.root / "IMG_0001.CR3"
        f.write_bytes(fake_cr3(jpg))
        self.assertEqual(photos.preview_jpeg(f), jpg)
        self.assertIsNotNone(photos.picture(f, "thumb", self.root / "c1"))
        self.assertEqual(checks.check_container(f, f.name), (True, ""))

    def test_orf(self):
        from fakes import jpeg_bytes
        from doubletake import checks
        jpg = jpeg_bytes(1500, 1000)
        f = self.root / "P1010001.ORF"
        f.write_bytes(fake_orf(jpg))
        self.assertEqual(photos.preview_jpeg(f), jpg)
        self.assertIsNotNone(photos.picture(f, "thumb", self.root / "c2"))
        self.assertEqual(checks.check_container(f, f.name), (True, ""))

    def test_cr2(self):
        from fakes import jpeg_bytes, nef_with_preview
        f = self.root / "IMG_0001.CR2"
        f.write_bytes(nef_with_preview(jpeg_bytes(1500, 1000)))
        self.assertIsNotNone(photos.picture(f, "thumb", self.root / "c3"))

    def test_a_trimmed_file_without_a_preview_is_no_picture(self):
        f = self.root / "IMG_0002.CR3"
        f.write_bytes(b"\x00\x00\x00\x18ftypcrx " + b"\x00" * 16)
        self.assertIsNone(photos.preview_jpeg(f))


class LosslessIsNotAPreviewTests(unittest.TestCase):
    """A CR2 keeps its sensor data as a lossless JPEG (SOF3), often the biggest "JPEG" in the
    file: never taken for the preview (a real EOS-1Ds Mark II file, Nick 2026-12-05)."""

    def test_sof3_skipped(self):
        import io, tempfile, os
        from doubletake import checks
        baseline = b"\xff\xd8\xff\xc0\x00\x11" + b"\x00" * 15 + b"\xff\xd9"
        lossless = b"\xff\xd8\xff\xc3\x00\x11" + b"\x00" * 200 + b"\xff\xd9"
        fh = io.BytesIO(baseline + lossless)
        self.assertTrue(checks._viewable_jpeg(fh, 0, len(baseline)))
        self.assertFalse(checks._viewable_jpeg(fh, len(baseline), len(lossless)))


class PanasonicTests(unittest.TestCase):
    """1.1.3c: Panasonic RW2 ("IIU"), the JPEG in tag 0x002E (a real DMC-GF5 file worked)."""

    def test_rw2(self):
        if not photos.have_pillow():
            self.skipTest("Pillow is not installed")
        import struct, tempfile, shutil
        from fakes import jpeg_bytes
        from doubletake import checks
        root = Path(tempfile.mkdtemp(prefix="doubletake-rw2-"))
        self.addCleanup(shutil.rmtree, root, True)
        jpg = jpeg_bytes(1500, 1000)
        ifd = struct.pack("<H", 2) + struct.pack("<HHII", 0x002E, 7, len(jpg), 8 + 2 + 24 + 4) \
            + struct.pack("<HHIHH", 0x0017, 3, 1, 160, 0) + b"\x00" * 4
        f = root / "P1000001.RW2"
        f.write_bytes(b"IIU\x00" + struct.pack("<I", 8) + ifd + jpg)
        self.assertEqual(photos.preview_jpeg(f), jpg)
        self.assertEqual(checks.check_container(f, f.name), (True, ""))
        self.assertEqual(photos.read_details(f).get("iso"), "ISO 160")


class FujiTests(unittest.TestCase):
    """1.1.3c: Fujifilm RAF, the JPEG found from the header (a real FinePix F700 file worked)."""

    def test_raf(self):
        if not photos.have_pillow():
            self.skipTest("Pillow is not installed")
        import struct, tempfile, shutil
        from fakes import jpeg_bytes
        from doubletake import checks
        root = Path(tempfile.mkdtemp(prefix="doubletake-raf-"))
        self.addCleanup(shutil.rmtree, root, True)
        jpg = jpeg_bytes(1500, 1000)
        head = b"FUJIFILMCCD-RAW 0201FF390101" + b"X-T5".ljust(32, b"\x00")
        head = head.ljust(84, b"\x00") + struct.pack(">II", 100, len(jpg))
        f = root / "DSCF0001.RAF"
        f.write_bytes(head.ljust(100, b"\x00") + jpg)
        self.assertEqual(photos.preview_jpeg(f), jpg)
        self.assertEqual(checks.check_container(f, f.name), (True, ""))
        self.assertIsNotNone(photos.picture(f, "thumb", root / "c"))
