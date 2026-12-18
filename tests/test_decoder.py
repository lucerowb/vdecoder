"""Unit tests for Vaulty File Decoder."""

import base64
import tempfile
import unittest
import zlib
from pathlib import Path

from vdecoder.cli import main as cli_main
from vdecoder.decoder import VaultyAnalyzer, VaultyDecoder
from vdecoder.signatures import decode_vaulty_filename, detect_media_type

FAKE_MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00isommp42" + b"\x00" * 100
FAKE_JPG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01" + b"\xab" * 64 + b"\xff\xd9"
FAKE_TS = (b"\x47\x40\x00\x10" + b"\x00" * 184) * 3


class TestSignatures(unittest.TestCase):
    def test_detect_media_types(self):
        self.assertEqual(detect_media_type(FAKE_MP4), ".mp4")
        self.assertEqual(detect_media_type(FAKE_JPG), ".jpg")
        self.assertEqual(detect_media_type(FAKE_TS), ".ts")
        self.assertIsNone(detect_media_type(b"\x01\x02\x03\x04\x05\x06"))

    def test_decode_vaulty_filename(self):
        self.assertEqual(decode_vaulty_filename(Path("sample_video.bXA0.11")), ("sample_video", ".mp4"))
        self.assertEqual(decode_vaulty_filename(Path("shot.anBn.22")), ("shot", ".jpg"))
        self.assertEqual(decode_vaulty_filename(Path("clip.dHM=.11")), ("clip", ".ts"))
        self.assertEqual(decode_vaulty_filename(Path("renamed.xyz")), ("renamed", None))


class TestVaultyDecoder(unittest.TestCase):
    def test_vaulty_32byte_header_and_renamed_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            header = bytes(range(32))
            src = tmp_path / "sample_video.custom_ext"
            src.write_bytes(header + FAKE_MP4)

            out_dir = tmp_path / "out"
            res = VaultyDecoder(src).decode(output_dir=out_dir)

            self.assertEqual(res.method, "vaulty_32byte")
            self.assertEqual(res.header_offset, 32)
            self.assertEqual(res.output, out_dir / "sample_video.mp4")
            self.assertEqual(res.output.read_bytes(), FAKE_MP4)

    def test_vaulty_b64_extension_name_restoration(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            header = b"\xaa" * 32
            src = tmp_path / "Screenshot_20200908.anBn.22"
            src.write_bytes(header + FAKE_JPG)

            res = VaultyDecoder(src).decode(output_dir=tmp_path / "out")
            self.assertEqual(res.output.name, "Screenshot_20200908.jpg")
            self.assertEqual(res.output.read_bytes(), FAKE_JPG)

    def test_classic_obscured_vdata(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "old_photo.vdata"
            src.write_bytes(b"obscured\x00\x01\x02\x03" + FAKE_JPG)

            res = VaultyDecoder(src).decode(output_dir=tmp_path / "out")
            self.assertEqual(res.method, "vaulty_obscured")
            self.assertEqual(res.header_offset, 12)
            self.assertEqual(res.output.name, "old_photo.jpg")
            self.assertEqual(res.output.read_bytes(), FAKE_JPG)

    def test_mpeg_ts_inside_bxa0(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "VID_ts.bXA0.11"
            src.write_bytes(b"\x11" * 32 + FAKE_TS)

            res = VaultyDecoder(src).decode(output_dir=tmp_path / "out")
            self.assertEqual(res.detected_ext, ".ts")
            self.assertEqual(res.output.name, "VID_ts.ts")
            self.assertEqual(res.output.read_bytes(), FAKE_TS)

    def test_base64_and_zlib_payloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            b64_src = tmp_path / "encoded.dat"
            b64_src.write_bytes(base64.b64encode(FAKE_JPG))
            res_b64 = VaultyDecoder(b64_src).decode(output_dir=tmp_path / "out")
            self.assertEqual(res_b64.output.read_bytes(), FAKE_JPG)
            self.assertEqual(res_b64.output.suffix, ".jpg")

            z_src = tmp_path / "compressed.dat"
            z_src.write_bytes(zlib.compress(FAKE_MP4))
            res_z = VaultyDecoder(z_src).decode(output_dir=tmp_path / "out")
            self.assertEqual(res_z.output.read_bytes(), FAKE_MP4)
            self.assertEqual(res_z.output.suffix, ".mp4")

    def test_cli_recursive_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            sub = tmp_path / "vault" / "album"
            sub.mkdir(parents=True)
            (sub / ".meta").write_bytes(b"\x00" * 32)
            (sub / "clip.bXA0.11").write_bytes(b"\x22" * 32 + FAKE_MP4)

            out_dir = tmp_path / "decoded"
            rc = cli_main([str(tmp_path / "vault"), "-o", str(out_dir)])
            self.assertEqual(rc, 0)
            self.assertTrue((out_dir / "album" / "clip.mp4").exists())
            self.assertFalse((out_dir / "album" / ".meta").exists())


if __name__ == "__main__":
    unittest.main()
