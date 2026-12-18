"""Core Vaulty file analyzer and streaming decoder."""

import base64
import hashlib
import shutil
import string
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Optional

from .signatures import decode_vaulty_filename, detect_media_type, find_embedded_media

CHUNK_SIZE = 1024 * 1024  # 1 MB streaming buffer
HEAD_READ_SIZE = 4096

IGNORED_FILENAMES = {".DS_Store", ".meta", ".pathType1", "Thumbs.db", "desktop.ini"}


@dataclass
class DecodeResult:
    """Result metadata for a decoded Vaulty file."""

    source: Path
    output: Optional[Path]
    method: str
    detected_ext: Optional[str]
    header_offset: int
    bytes_written: int


class VaultyAnalyzer:
    """Inspects file headers without loading large files into memory."""

    def __init__(self, filepath: Path):
        self.filepath = Path(filepath)
        self.head: bytes = b""
        self.file_size: int = 0
        self.format_info: Dict[str, object] = {}

    def read_head(self, size: int = HEAD_READ_SIZE) -> bytes:
        """Read only the leading bytes and record file size."""
        self.file_size = self.filepath.stat().st_size
        with open(self.filepath, "rb") as f:
            self.head = f.read(size)
        return self.head

    def detect_format(self) -> Dict[str, object]:
        """Detect the encoding or container format from the file header."""
        if not self.head:
            self.read_head()

        head = self.head
        info: Dict[str, object] = {
            "file_size": self.file_size,
            "extension": self.filepath.suffix,
            "header_hex": head[:32].hex(),
            "best_match": "unknown",
            "header_offset": 0,
            "detected_ext": None,
        }

        embedded = find_embedded_media(head)
        if embedded is not None:
            offset, ext = embedded
            info["header_offset"] = offset
            info["detected_ext"] = ext
            if offset == 32:
                info["best_match"] = "vaulty_32byte"
            elif offset == 0:
                info["best_match"] = "plain_media"
            elif head.startswith(b"obscured"):
                info["best_match"] = "vaulty_obscured"
            else:
                info["best_match"] = "embedded_media"
            self.format_info = info
            return info

        if head.startswith(b"Salted__"):
            info["best_match"] = "openssl_salted"
        elif head.startswith(b"\x1f\x8b"):
            info["best_match"] = "gzip_compressed"
        elif len(head) >= 2 and head[0] == 0x78 and head[1] in (0x01, 0x9C, 0xDA):
            info["best_match"] = "zlib_compressed"
        elif self._looks_like_base64(head):
            info["best_match"] = "base64_encoded"

        self.format_info = info
        return info

    @staticmethod
    def _looks_like_base64(sample: bytes) -> bool:
        if not sample:
            return False
        b64_chars = set((string.ascii_letters + string.digits + "+/=\n\r\t").encode("ascii"))
        matches = sum(1 for b in sample[:256] if b in b64_chars)
        return (matches / min(len(sample), 256)) > 0.95


class VaultyDecoder:
    """Recovers media files from container-wrapped backups regardless of extension."""

    def __init__(self, filepath: Path):
        self.filepath = Path(filepath)
        self.analyzer = VaultyAnalyzer(self.filepath)

    def resolve_output_path(
        self,
        output_dir: Optional[Path] = None,
        detected_ext: Optional[str] = None,
        restore_ext: bool = True,
        add_decoded_suffix: bool = False,
        relative_to: Optional[Path] = None,
    ) -> Path:
        """Compute the destination path for a decoded file."""
        stem, b64_ext = decode_vaulty_filename(self.filepath)

        if restore_ext:
            ext = detected_ext or b64_ext or self.filepath.suffix or ".bin"
        else:
            ext = self.filepath.suffix or detected_ext or ".bin"

        if add_decoded_suffix:
            stem = f"{stem}_decoded"

        if output_dir is not None:
            base_dir = Path(output_dir)
            if relative_to is not None:
                try:
                    rel_parent = self.filepath.parent.relative_to(relative_to)
                    base_dir = base_dir / rel_parent
                except ValueError:
                    pass
        else:
            base_dir = self.filepath.parent

        candidate = base_dir / f"{stem}{ext}"
        if candidate.resolve() == self.filepath.resolve():
            candidate = base_dir / f"{stem}_decoded{ext}"
        return candidate

    def decode(
        self,
        output_path: Optional[Path] = None,
        output_dir: Optional[Path] = None,
        password: Optional[str] = None,
        restore_ext: bool = True,
        add_decoded_suffix: bool = False,
        deep_scan: bool = True,
        relative_to: Optional[Path] = None,
        overwrite: bool = True,
        progress_cb: Optional[Callable[[int, int], None]] = None,
    ) -> DecodeResult:
        """Decode the file and write the decoded output to disk."""
        info = self.analyzer.detect_format()
        best = str(info["best_match"])
        offset = int(info["header_offset"])
        detected_ext = info["detected_ext"]  # type: ignore[assignment]

        if best in ("vaulty_32byte", "vaulty_obscured", "embedded_media", "plain_media"):
            target = output_path or self.resolve_output_path(
                output_dir=output_dir,
                detected_ext=detected_ext if isinstance(detected_ext, str) else None,
                restore_ext=restore_ext,
                add_decoded_suffix=add_decoded_suffix,
                relative_to=relative_to,
            )
            target = self._prepare_target(target, overwrite)
            written = self._stream_from_offset(offset, target, progress_cb)
            return DecodeResult(
                source=self.filepath,
                output=target,
                method=best,
                detected_ext=detected_ext if isinstance(detected_ext, str) else None,
                header_offset=offset,
                bytes_written=written,
            )

        # In-memory strategies for compressed, base64, XOR, or encrypted payloads
        raw = self.filepath.read_bytes()
        decoded_bytes, method = self._decode_payload(raw, best, password, deep_scan)
        payload_ext = detect_media_type(decoded_bytes[:512])

        target = output_path or self.resolve_output_path(
            output_dir=output_dir,
            detected_ext=payload_ext,
            restore_ext=restore_ext,
            add_decoded_suffix=add_decoded_suffix,
            relative_to=relative_to,
        )
        target = self._prepare_target(target, overwrite)
        target.write_bytes(decoded_bytes)
        if progress_cb:
            progress_cb(len(raw), len(raw))

        return DecodeResult(
            source=self.filepath,
            output=target,
            method=method,
            detected_ext=payload_ext,
            header_offset=0,
            bytes_written=len(decoded_bytes),
        )

    @staticmethod
    def _prepare_target(target: Path, overwrite: bool) -> Path:
        target.parent.mkdir(parents=True, exist_ok=True)
        if overwrite or not target.exists():
            return target
        counter = 1
        while True:
            numbered = target.with_name(f"{target.stem}_{counter}{target.suffix}")
            if not numbered.exists():
                return numbered
            counter += 1

    def _stream_from_offset(
        self,
        offset: int,
        target: Path,
        progress_cb: Optional[Callable[[int, int], None]] = None,
    ) -> int:
        total = self.analyzer.file_size
        written = 0
        with open(self.filepath, "rb") as src, open(target, "wb") as dst:
            if offset > 0:
                src.seek(offset)
            if progress_cb is None:
                shutil.copyfileobj(src, dst, CHUNK_SIZE)
                written = max(0, total - offset)
            else:
                while True:
                    chunk = src.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    dst.write(chunk)
                    written += len(chunk)
                    progress_cb(offset + written, total)
        return written

    def _decode_payload(
        self,
        raw: bytes,
        best_match: str,
        password: Optional[str],
        deep_scan: bool,
    ) -> tuple:
        strategies = []
        if best_match == "gzip_compressed":
            strategies.append(("gzip", lambda: zlib.decompress(raw, 16 + 15)))
        elif best_match == "zlib_compressed":
            strategies.append(("zlib", lambda: self._decompress_zlib(raw)))
        elif best_match == "base64_encoded":
            strategies.append(("base64", lambda: self._decode_base64_bytes(raw)))
        elif best_match == "openssl_salted":
            strategies.append(("openssl_salted", lambda: self._decode_openssl(raw, password)))

        if deep_scan:
            strategies.extend([
                ("base64", lambda: self._decode_base64_bytes(raw)),
                ("gzip", lambda: zlib.decompress(raw, 16 + 15)),
                ("zlib", lambda: self._decompress_zlib(raw)),
                ("xor", lambda: self._try_xor_bytes(raw, password)),
                ("openssl_salted", lambda: self._decode_openssl(raw, password)),
            ])

        for name, fn in strategies:
            try:
                data = fn()
                if data:
                    return data, name
            except Exception:
                continue

        raise ValueError(f"Could not decode {self.filepath.name}: unrecognized format")

    @staticmethod
    def _decompress_zlib(raw: bytes) -> bytes:
        try:
            return zlib.decompress(raw)
        except zlib.error:
            return zlib.decompress(raw, -15)

    @staticmethod
    def _decode_base64_bytes(raw: bytes) -> bytes:
        decoded = base64.b64decode(raw, validate=False)
        if not decoded:
            raise ValueError("Empty base64 output")
        if decoded.startswith(b"\x1f\x8b"):
            return zlib.decompress(decoded, 16 + 15)
        if len(decoded) >= 2 and decoded[0] == 0x78 and decoded[1] in (0x01, 0x9C, 0xDA):
            return zlib.decompress(decoded)
        embedded = find_embedded_media(decoded[:512])
        if embedded is not None:
            return decoded[embedded[0]:]
        if detect_media_type(decoded[:512]) is not None:
            return decoded
        raise ValueError("Base64 output did not match a valid media format")

    def _try_xor_bytes(self, raw: bytes, password: Optional[str]) -> bytes:
        if not password:
            raise ValueError("Password required for XOR decoding")
        key = password.encode("utf-8")
        head = raw[:512]
        xored_head = bytes(b ^ key[i % len(key)] for i, b in enumerate(head))
        embedded = find_embedded_media(xored_head)
        if embedded is not None:
            offset = embedded[0]
            full = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))
            return full[offset:]
        raise ValueError("XOR decode did not match a valid media signature")

    def _decode_openssl(self, raw: bytes, password: Optional[str]) -> bytes:
        if not raw.startswith(b"Salted__") or len(raw) < 32:
            raise ValueError("Not OpenSSL Salted__ format")
        if not password:
            raise ValueError("Password required for OpenSSL decryption")
        try:
            from Crypto.Cipher import AES  # type: ignore[import-not-found]
            from Crypto.Protocol.KDF import PBKDF2  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "OpenSSL/AES decryption requires 'pycryptodome' (pip install pycryptodome)"
            ) from exc

        salt = raw[8:16]
        iv = raw[16:32]
        ciphertext = raw[32:]
        key = PBKDF2(password.encode("utf-8"), salt, dkLen=32, count=1000)
        decrypted = AES.new(key, AES.MODE_CBC, iv).decrypt(ciphertext)
        pad = decrypted[-1]
        if 1 <= pad <= 16 and decrypted.endswith(bytes([pad]) * pad):
            unpadded = decrypted[:-pad]
            if detect_media_type(unpadded[:512]) is not None:
                return unpadded
        raise ValueError("OpenSSL decryption failed with provided password")
