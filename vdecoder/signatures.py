"""Media signature detection and Vaulty filename parsing."""

import base64
import struct
from pathlib import Path
from typing import Optional, Tuple

KNOWN_MEDIA_EXTENSIONS = {
    "mp4", "mov", "m4v", "3gp", "mkv", "webm", "avi", "flv", "ts", "wmv",
    "jpg", "jpeg", "png", "gif", "webp", "bmp", "heic", "heif",
    "mp3", "wav", "ogg", "flac", "aac", "m4a",
    "pdf", "zip", "txt",
}


def detect_media_type(data: bytes) -> Optional[str]:
    """Identify file extension from leading magic bytes, or None if unknown."""
    if len(data) < 4:
        return None

    # ISO Base Media File Format (MP4 / MOV / 3GP)
    if len(data) >= 12 and data[4:8] == b"ftyp":
        box_size = struct.unpack(">I", data[:4])[0]
        if 8 <= box_size <= 256:
            brand = data[8:12]
            if brand == b"qt  ":
                return ".mov"
            if brand[:3] in (b"3gp", b"3g2"):
                return ".3gp"
            return ".mp4"

    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"

    if len(data) >= 12 and data.startswith(b"RIFF"):
        sub = data[8:12]
        if sub == b"WEBP":
            return ".webp"
        if sub == b"AVI ":
            return ".avi"
        if sub == b"WAVE":
            return ".wav"

    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return ".webm" if b"webm" in data[:64].lower() else ".mkv"
    if data.startswith(b"FLV\x01"):
        return ".flv"
    if data.startswith(b"%PDF-"):
        return ".pdf"
    if data.startswith(b"PK\x03\x04"):
        return ".zip"
    if data.startswith(b"ID3"):
        return ".mp3"

    # MPEG-TS: 0x47 sync byte every 188 bytes
    if data[0] == 0x47:
        if len(data) >= 377 and data[188] == 0x47 and data[376] == 0x47:
            return ".ts"
        if 189 <= len(data) < 377 and data[188] == 0x47:
            return ".ts"

    return None


def find_embedded_media(head: bytes, max_scan: int = 512) -> Optional[Tuple[int, str]]:
    """Locate a media header inside leading bytes, returning (offset, ext)."""
    if len(head) >= 36:
        ext = detect_media_type(head[32:])
        if ext:
            return 32, ext

    ext0 = detect_media_type(head)
    if ext0:
        return 0, ext0

    limit = min(len(head), max_scan)
    start = 8 if head.startswith(b"obscured") else 1
    for offset in range(start, limit):
        if offset == 32:
            continue
        ext = detect_media_type(head[offset:])
        if ext:
            return offset, ext

    return None


def _try_b64_ext(token: str) -> Optional[str]:
    """Decode a Vaulty base64 extension token like 'bXA0' -> '.mp4'."""
    if not token or len(token) > 16:
        return None
    padded = token + ("=" * ((4 - len(token) % 4) % 4))
    try:
        raw = base64.b64decode(padded, validate=True).decode("ascii")
    except Exception:
        return None
    cleaned = raw.strip().lower().lstrip(".")
    if cleaned in KNOWN_MEDIA_EXTENSIONS:
        return f".{cleaned}"
    return None


def decode_vaulty_filename(filepath: Path) -> Tuple[str, Optional[str]]:
    """Extract clean base stem and any base64-encoded extension from a filename."""
    name = filepath.name
    parts = name.split(".")

    # Pattern: <base>.<b64_ext>.<numeric_type> (e.g. sample_video.bXA0.11)
    if len(parts) >= 3 and parts[-1].isdigit():
        ext = _try_b64_ext(parts[-2])
        if ext:
            return ".".join(parts[:-2]), ext

    # Pattern: <base>.<b64_ext>.<numeric_type>.<user_renamed_ext>
    if len(parts) >= 4 and parts[-2].isdigit():
        ext = _try_b64_ext(parts[-3])
        if ext:
            return ".".join(parts[:-3]), ext

    # Fallback: strip only the current suffix if present
    return filepath.stem if filepath.suffix else name, None
