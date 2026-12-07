"""Checks on a file once it has landed on the tablet."""

from __future__ import annotations

import hashlib
import os
import struct
from pathlib import Path

_BUF = 4 * 1024 * 1024

_TIFF_LIKE = {".nef", ".nrw", ".tif", ".tiff", ".dng", ".arw", ".cr2", ".pef", ".3fr"}
# Olympus / OM System ORF: TIFF laid out as usual, with its own two-letter mark in place of 42.
_ORF_MARKS = (b"IIRO", b"IIRS", b"MMOR")
# Panasonic / Leica RW2 (and RWL): TIFF with "U" in place of 42; the JPEG is tag 0x002E.
_RW2_MARKS = (b"IIU\x00",)
_JPEG = {".jpg", ".jpeg"}
_QUICKTIME = {".mov", ".mp4"}


def sha256_file(path: os.PathLike, limit: int | None = None) -> str:
    """SHA-256 of a file, or of its first `limit` bytes."""
    h = hashlib.sha256()
    remaining = limit
    with open(path, "rb") as fh:
        while True:
            want = _BUF if remaining is None else min(_BUF, remaining)
            if want == 0:
                break
            block = fh.read(want)
            if not block:
                break
            h.update(block)
            if remaining is not None:
                remaining -= len(block)
    return h.hexdigest()


def check_container(path: os.PathLike, name: str) -> tuple[bool | None, str]:
    """Does the file start the way its type should?

    Returns (True/False, reason), or (None, "") for types we have no check for.
    """
    ext = Path(name).suffix.lower()
    try:
        with open(path, "rb") as fh:
            head = fh.read(16)
    except OSError as exc:
        return False, f"could not reopen the file: {exc}"
    if ext in _TIFF_LIKE:
        ok = head[:4] in (b"II*\x00", b"MM\x00*")
        return ok, "" if ok else "does not start like a RAW file"
    if ext == ".orf":
        ok = head[:4] in _ORF_MARKS
        return ok, "" if ok else "does not start like an Olympus RAW file"
    if ext in (".rw2", ".rwl"):
        ok = head[:4] in _RW2_MARKS
        return ok, "" if ok else "does not start like a Panasonic RAW file"
    if ext == ".raf":
        ok = head[:15] == b"FUJIFILMCCD-RAW"
        return ok, "" if ok else "does not start like a Fujifilm RAW file"
    if ext == ".cr3":
        ok = head[4:12] == b"ftypcrx "
        return ok, "" if ok else "does not start like a Canon CR3 file"
    if ext in _JPEG:
        ok = head[:2] == b"\xff\xd8"
        return ok, "" if ok else "does not start like a JPEG"
    if ext in _QUICKTIME:
        ok = head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip")
        return ok, "" if ok else "does not start like a video file"
    return None, ""


def _ifds(fh, bo: str, first: int, fsize: int):
    """Every IFD in the file, the sub-IFDs included, at most 32."""
    queue, seen = [first], set()
    while queue and len(seen) < 32:
        offset = queue.pop(0)
        if offset in seen or offset <= 0 or offset + 2 > fsize:
            continue
        seen.add(offset)
        tags, next_ifd = _read_ifd(fh, bo, offset, fsize)
        if next_ifd:
            queue.append(next_ifd)
        if 0x014A in tags:  # SubIFDs
            queue.extend(_longs(fh, bo, tags[0x014A], fsize))
        yield tags


def _one(fh, bo, tags, tag, fsize, default=None):
    if tag not in tags:
        return default
    values = _longs(fh, bo, tags[tag], fsize)
    return values[0] if values else default


def _open_tiff(fh):
    head = fh.read(8)
    if head[:4] in (b"II*\x00", b"IIRO", b"IIRS", b"IIU\x00"):
        bo = "<"
    elif head[:4] in (b"MM\x00*", b"MMOR"):
        bo = ">"
    else:
        return None, 0
    return bo, struct.unpack(bo + "I", head[4:8])[0]


def raf_jpeg(path: os.PathLike) -> tuple[int, int] | None:
    """Fujifilm RAF: a header of its own, with the JPEG's place at bytes 84-91 (big-endian
    offset and length). The JPEG carries the photo's EXIF too."""
    try:
        fsize = os.path.getsize(path)
        with open(path, "rb") as fh:
            head = fh.read(92)
            if head[:15] != b"FUJIFILMCCD-RAW" or len(head) < 92:
                return None
            start, length = struct.unpack(">II", head[84:92])
            if start < 92 or length < 4 or start + length > fsize:
                return None
            return (start, length) if _viewable_jpeg(fh, start, length) else None
    except (OSError, struct.error):
        return None


def find_embedded_jpeg(path: os.PathLike) -> tuple[int, int] | None:
    """Locate the largest JPEG preview inside a TIFF-based RAW file (NEF, DNG).

    Nikon keeps it behind JPEGInterchangeFormat; many DNGs (Insta360, phones, Adobe's
    converter) keep it as a one-strip JPEG image of its own. Returns (offset, length), or
    None if no readable preview was found. The viewer uses it to show photos without
    decoding RAW data.
    """
    try:
        fsize = os.path.getsize(path)
        with open(path, "rb") as fh:
            bo, first = _open_tiff(fh)
            if bo is None:
                return None
            best: tuple[int, int] | None = None
            for tags in list(_ifds(fh, bo, first, fsize)):
                found = []
                if 0x002E in tags:  # Panasonic's JpgFromRaw: the JPEG stored as one block
                    typ, n, value = tags[0x002E]
                    if typ == 7 and n > 2:
                        found.append((struct.unpack(bo + "I", value)[0], n))
                if 0x0201 in tags and 0x0202 in tags:  # JPEG offset and length
                    start = _longs(fh, bo, tags[0x0201], fsize)
                    length = _longs(fh, bo, tags[0x0202], fsize)
                    if start and length:
                        found.append((start[0], length[0]))
                # A preview stored as a JPEG image: baseline JPEG (6 or 7), RGB or YCbCr.
                # Not the RAW data itself, which is lossless JPEG with a CFA or linear layout.
                if (_one(fh, bo, tags, 0x0103, fsize) in (6, 7)
                        and _one(fh, bo, tags, 0x0106, fsize, 6) in (2, 6)
                        and 0x0111 in tags and 0x0117 in tags):
                    starts = _longs(fh, bo, tags[0x0111], fsize)
                    lengths = _longs(fh, bo, tags[0x0117], fsize)
                    if len(starts) == 1 and len(lengths) == 1:
                        found.append((starts[0], lengths[0]))
                for start, length in found:
                    if start + length <= fsize and length > 2 and (best is None or length > best[1]) \
                            and _viewable_jpeg(fh, start, length):
                        best = (start, length)
            olympus = _olympus_preview(fh, bo, first, fsize)
            if olympus and (best is None or olympus[1] > best[1]):
                best = olympus
            return best
    except (OSError, struct.error):
        return None


def _viewable_jpeg(fh, start: int, length: int) -> bool:
    """A JPEG a picture can be made from: not lossless. Canon's CR2 also keeps its sensor data as
    a "JPEG", lossless (SOF3), that is not a picture at all. Unclear cases count as pictures,
    as before (Pillow decides when it opens one)."""
    fh.seek(start)
    data = fh.read(min(length, 65536))
    if data[:2] != b"\xff\xd8":
        return False
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return True
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            return True
        if 0xC3 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return False  # lossless or arithmetic: sensor data, not a preview
        if marker == 0xD8 or 0xD0 <= marker <= 0xD7 or marker == 0x01:
            i += 2
            continue
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return True


def _olympus_preview(fh, bo: str, first: int, fsize: int):
    """Olympus keeps its big preview in its maker note: the CameraSettings IFD (0x2020),
    PreviewImageStart / Length (0x0101 / 0x0102), counted from the maker note's start in the
    newer "OLYMPUS\0II" form, from the file's start in the older "OLYMP\0" form."""
    tags, _ = _read_ifd(fh, bo, first, fsize)
    exif_at = _longs(fh, bo, tags[0x8769], fsize) if 0x8769 in tags else []
    if not exif_at:
        return None
    exif, _ = _read_ifd(fh, bo, exif_at[0], fsize)
    if 0x927C not in exif:
        return None
    typ, n, value = exif[0x927C]
    note = struct.unpack(bo + "I", value)[0]
    if n < 16 or note + n > fsize:
        return None
    fh.seek(note)
    head = fh.read(12)
    if head[:8] == b"OLYMPUS\x00":
        mbo = "<" if head[8:10] == b"II" else ">"
        base, ifd = note, note + 12
    elif head[:6] == b"OLYMP\x00":
        mbo, base, ifd = bo, 0, note + 8
    else:
        return None
    mtags, _ = _read_ifd(fh, mbo, ifd, fsize)
    if 0x2020 not in mtags:
        return None
    where = struct.unpack(mbo + "I", mtags[0x2020][2])[0]
    cs, _ = _read_ifd(fh, mbo, base + where, fsize)
    start = _one(fh, mbo, cs, 0x0101, fsize)
    length = _one(fh, mbo, cs, 0x0102, fsize)
    if not start or not length:
        return None
    start += base
    if start + length > fsize:
        return None
    return (start, length) if _viewable_jpeg(fh, start, length) else None


# ----- Canon CR3 (an ISO media file, like a video) ------------------------------------------

_CANON_UUID = bytes.fromhex("85c0b687820f11e08111f4ce462b6a48")
_PRVW_UUID = bytes.fromhex("eaf42b5e1c984b88b9fbb7dc406e4d16")


def _boxes(fh, start: int, end: int):
    """(type, payload start, box end) for each box between start and end."""
    pos = start
    while pos + 8 <= end:
        fh.seek(pos)
        head = fh.read(16)
        if len(head) < 8:
            return
        size, kind = struct.unpack(">I4s", head[:8])
        payload = pos + 8
        if size == 1 and len(head) >= 16:
            size = struct.unpack(">Q", head[8:16])[0]
            payload = pos + 16
        elif size == 0:
            size = end - pos
        if size < 8 or pos + size > end:
            return
        yield kind, payload, pos + size
        pos += size


def cr3_parts(path: os.PathLike) -> dict:
    """Where things are in a CR3: "jpeg" (offset, length) of the full-size JPEG Canon keeps as
    the first track, "prvw" of the 1620-pixel one, and "cmt1" / "cmt2" (offset, length) of the
    TIFF-style records (the camera; the exposure)."""
    out: dict = {}
    try:
        fsize = os.path.getsize(path)
        with open(path, "rb") as fh:
            for kind, start, end in _boxes(fh, 0, fsize):
                if kind == b"moov":
                    traks = 0
                    for k2, s2, e2 in _boxes(fh, start, end):
                        if k2 == b"uuid":
                            fh.seek(s2)
                            if fh.read(16) == _CANON_UUID:
                                for k3, s3, e3 in _boxes(fh, s2 + 16, e2):
                                    if k3 in (b"CMT1", b"CMT2"):
                                        out[k3.decode().lower()] = (s3, e3 - s3)
                        elif k2 == b"trak":
                            traks += 1
                            if traks == 1:
                                found = _first_sample(fh, s2, e2)
                                if found:
                                    out["jpeg"] = found
                elif kind == b"uuid":
                    fh.seek(start)
                    if fh.read(16) == _PRVW_UUID:
                        fh.seek(start + 16)
                        chunk = fh.read(min(end - start - 16, 64))
                        at = chunk.find(b"\xff\xd8\xff")
                        if at >= 0:
                            out["prvw"] = (start + 16 + at, end - (start + 16 + at))
            jpeg = out.get("jpeg")
            if jpeg:
                fh.seek(jpeg[0])
                if jpeg[0] + jpeg[1] > fsize or fh.read(2) != b"\xff\xd8":
                    del out["jpeg"]
    except (OSError, struct.error):
        pass
    return out


def _first_sample(fh, start: int, end: int):
    """(offset, length) of a track's first sample, from its stsz and stco/co64 boxes."""
    for path in ((b"mdia",), (b"minf",), (b"stbl",)):
        for kind, s, e in _boxes(fh, start, end):
            if kind == path[0]:
                start, end = s, e
                break
        else:
            return None
    size = offset = None
    for kind, s, e in _boxes(fh, start, end):
        fh.seek(s)
        if kind == b"stsz":
            data = fh.read(16)
            size = struct.unpack(">I", data[4:8])[0]
            if size == 0 and struct.unpack(">I", data[8:12])[0] > 0:
                size = struct.unpack(">I", data[12:16])[0]
        elif kind == b"co64":
            data = fh.read(16)
            if struct.unpack(">I", data[4:8])[0] > 0:
                offset = struct.unpack(">Q", data[8:16])[0]
        elif kind == b"stco":
            data = fh.read(12)
            if struct.unpack(">I", data[4:8])[0] > 0:
                offset = struct.unpack(">I", data[8:12])[0]
    return (offset, size) if offset and size else None


def find_rgb_preview(path: os.PathLike):
    """An uncompressed 8-bit RGB preview inside a DNG, as (width, height, [(offset, length)]),
    or None. Some cameras store only this kind, with no JPEG at all. The largest is chosen."""
    try:
        fsize = os.path.getsize(path)
        with open(path, "rb") as fh:
            bo, first = _open_tiff(fh)
            if bo is None:
                return None
            best = None
            for tags in list(_ifds(fh, bo, first, fsize)):
                if (_one(fh, bo, tags, 0x0103, fsize, 1) != 1 or _one(fh, bo, tags, 0x0106, fsize) != 2
                        or _one(fh, bo, tags, 0x0115, fsize, 1) != 3 or _one(fh, bo, tags, 0x011C, fsize, 1) != 1):
                    continue
                bits = _longs(fh, bo, tags[0x0102], fsize) if 0x0102 in tags else [8]
                if any(b != 8 for b in bits):
                    continue
                width, height = _one(fh, bo, tags, 0x0100, fsize, 0), _one(fh, bo, tags, 0x0101, fsize, 0)
                starts = _longs(fh, bo, tags[0x0111], fsize) if 0x0111 in tags else []
                lengths = _longs(fh, bo, tags[0x0117], fsize) if 0x0117 in tags else []
                if not (width and height and starts and len(starts) == len(lengths)):
                    continue
                if sum(lengths) < width * height * 3 or any(a + b > fsize for a, b in zip(starts, lengths)):
                    continue
                if width * height > 40_000_000:
                    continue
                if best is None or width * height > best[0] * best[1]:
                    best = (width, height, list(zip(starts, lengths)))
            return best
    except (OSError, struct.error):
        return None


def _read_ifd(fh, bo: str, offset: int, fsize: int):
    fh.seek(offset)
    raw = fh.read(2)
    if len(raw) < 2:
        return {}, 0
    count = struct.unpack(bo + "H", raw)[0]
    if count == 0 or count > 2000 or offset + 2 + count * 12 + 4 > fsize + 4:
        return {}, 0
    data = fh.read(count * 12 + 4)
    tags = {}
    for i in range(count):
        entry = data[i * 12 : (i + 1) * 12]
        if len(entry) < 12:
            break
        tag, typ, n = struct.unpack(bo + "HHI", entry[:8])
        tags[tag] = (typ, n, entry[8:12])
    tail = data[count * 12 : count * 12 + 4]
    next_ifd = struct.unpack(bo + "I", tail)[0] if len(tail) == 4 else 0
    return tags, next_ifd


def _longs(fh, bo: str, entry, fsize: int) -> list[int]:
    typ, n, value = entry
    unit = {3: 2, 4: 4, 13: 4}.get(typ)
    if unit is None or n == 0 or n > 64:
        return []
    fmt = bo + ("H" if unit == 2 else "I") * n
    if unit * n <= 4:
        return list(struct.unpack(bo + ("H" if unit == 2 else "I") * n, value[: unit * n]))
    where = struct.unpack(bo + "I", value)[0]
    if where + unit * n > fsize:
        return []
    fh.seek(where)
    return list(struct.unpack(fmt, fh.read(unit * n)))
