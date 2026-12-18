"""Command-line interface for Vaulty File Decoder."""

import argparse
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from .decoder import IGNORED_FILENAMES, VaultyAnalyzer, VaultyDecoder


def collect_files(inputs: Iterable[Path], recursive: bool = True) -> List[Tuple[Path, Optional[Path]]]:
    """Expand files and directories into (file_path, base_dir_or_None) pairs."""
    collected: List[Tuple[Path, Optional[Path]]] = []
    seen = set()
    for item in inputs:
        p = Path(item)
        if p.is_file():
            if p.name not in IGNORED_FILENAMES and p not in seen:
                seen.add(p)
                collected.append((p, None))
        elif p.is_dir():
            iterator = p.rglob("*") if recursive else p.glob("*")
            for child in sorted(iterator):
                if child.is_file() and child.name not in IGNORED_FILENAMES and child not in seen:
                    seen.add(child)
                    collected.append((child, p))
        else:
            print(f"Warning: path not found: {p}", file=sys.stderr)
    return collected


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vdecoder",
        description="Recover media files from container-wrapped backups (works even if extensions were changed).",
    )
    parser.add_argument("inputs", nargs="*", help="Vaulty files or folders to decode")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output directory")
    parser.add_argument("-p", "--password", default=None, help="Optional password for encrypted files")
    parser.add_argument("--inspect", action="store_true", help="Inspect files without writing output")
    parser.add_argument("--no-recursive", action="store_true", help="Do not recurse into subfolders")
    parser.add_argument("--no-restore-ext", action="store_true", help="Keep current file extension")
    parser.add_argument("--add-suffix", action="store_true", help="Append _decoded to output filename")
    parser.add_argument("--no-overwrite", action="store_true", help="Auto-number instead of overwriting")
    parser.add_argument("--gui", action="store_true", help="Launch the graphical interface")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.gui or not args.inputs:
        from .gui import VaultyGUI

        VaultyGUI().run()
        return 0

    targets = collect_files([Path(i) for i in args.inputs], recursive=not args.no_recursive)
    if not targets:
        print("No decodable files found.", file=sys.stderr)
        return 1

    failures = 0
    for filepath, base_dir in targets:
        if args.inspect:
            info = VaultyAnalyzer(filepath).detect_format()
            print(
                f"{filepath} -> format={info['best_match']} "
                f"offset={info['header_offset']} ext={info['detected_ext']} "
                f"size={info['file_size']}"
            )
            continue

        decoder = VaultyDecoder(filepath)
        try:
            res = decoder.decode(
                output_dir=args.output,
                password=args.password,
                restore_ext=not args.no_restore_ext,
                add_decoded_suffix=args.add_suffix,
                relative_to=base_dir,
                overwrite=not args.no_overwrite,
            )
            print(f"[OK] {filepath.name} -> {res.output} ({res.method}, offset={res.header_offset})")
        except Exception as exc:
            failures += 1
            print(f"[FAIL] {filepath}: {exc}", file=sys.stderr)

    return 1 if failures else 0
