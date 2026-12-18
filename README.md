# vdecoder — Media Container Recovery Tool

A fast, zero-dependency Python GUI and CLI utility for recovering personal media files from container-wrapped backups (compatible with `vaultNotepadGallery` 32-byte header backups, legacy `obscured` `.vdata` files, and common standard encodings).

It inspects **file header magic bytes** rather than relying on file extensions, so it works even if you have renamed your files or changed their extensions.

## Features

- **Extension-independent detection:** Identifies MP4, MOV, 3GP, MPEG-TS, JPEG, PNG, GIF, WEBP, AVI, WAV, MKV, WebM, FLV, MP3, PDF, and ZIP from content signatures.
- **Original extension restoration:** Parses Vaulty's base64-encoded extension tokens (e.g., `sample_video.bXA0.11` -> `sample_video.mp4`, `photo.anBn.22` -> `photo.jpg`) and falls back to the content-detected extension if renamed.
- **Streaming low-memory decoding:** Streams large video files in 1 MB chunks so multi-hundred-megabyte files decode quickly with minimal RAM.
- **GUI & CLI:** Includes a dark-themed Tkinter desktop GUI and a recursive CLI with `--inspect` dry-run mode.
- **Zero required third-party dependencies:** Uses only the Python standard library (`pycryptodome` is optional for legacy OpenSSL `Salted__` payloads).

## Download & Run (Prebuilt Releases)

No Python installation is required if you download a prebuilt binary from the [Latest Releases](https://github.com/lucerowb/vdecoder/releases/latest) page (e.g., [v0.1.0](https://github.com/lucerowb/vdecoder/releases/tag/v0.1.0)):

| Platform | Archive | How to Run |
| --- | --- | --- |
| **macOS** | `vdecoder-macos.zip` | Unzip, then run `./vdecoder` in Terminal (or double-click). If macOS blocks an unsigned binary, run `xattr -d com.apple.quarantine vdecoder` and `chmod +x vdecoder`. |
| **Windows** | `vdecoder-windows-x86_64.zip` | Extract the `.zip` and double-click `vdecoder.exe` for the GUI, or run `vdecoder.exe <folder> -o <output>` in PowerShell/CMD. |
| **Linux** | `vdecoder-linux-x86_64.tar.gz` | Extract with `tar -xzf vdecoder-linux-x86_64.tar.gz`, make executable (`chmod +x vdecoder`), and run `./vdecoder`. |

You can pass any CLI flag below directly to the downloaded binary (for example, `./vdecoder /path/to/vaultNotepadGallery -o /path/to/decoded_output`).

## Requirements (Running from Source)

- Python 3.9 or newer (with `tkinter` for the GUI, included in standard Python installers on macOS/Windows).
- Optional: `pip install pycryptodome` if you need OpenSSL `Salted__` AES decryption.

## Usage

### Run directly from source

Launch the GUI:

```bash
python3 main.py
```

Decode a single file or an entire folder recursively via CLI:

```bash
python3 main.py /path/to/vaultNotepadGallery -o /path/to/decoded_output
```

Inspect files without writing anything:

```bash
python3 main.py --inspect /path/to/file_or_folder
```

### Install as a CLI package

```bash
pip install -e .
vdecoder /path/to/vault_files -o /path/to/output
```

### CLI Options

| Flag | Description |
| --- | --- |
| `-o`, `--output` | Output directory (preserves subfolder structure when given a folder) |
| `-p`, `--password` | Optional password for XOR or OpenSSL `Salted__` payloads |
| `--inspect` | Print detected format, header offset, and media extension without decoding |
| `--no-recursive` | Do not recurse into subfolders |
| `--no-restore-ext` | Keep the current file extension instead of restoring the media extension |
| `--add-suffix` | Append `_decoded` to the output filename |
| `--no-overwrite` | Auto-number output filenames instead of overwriting existing files |
| `--gui` | Launch the graphical interface |

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Legal Notice & Intended Use

- **Independent & Unofficial:** `vdecoder` is an independent open-source project. It is not affiliated with, endorsed by, sponsored by, or connected to Vaulty or any third-party software vendor. Any product or folder names mentioned are used solely for factual compatibility description.
- **Authorized Recovery Only:** This tool is intended strictly for recovering personal media files that **you own or have explicit legal authorization to access**. It does not include password-cracking dictionaries or DRM circumvention; any encrypted payload requires the user-supplied password.
- **No Warranty:** Provided "as is" under the MIT License without warranty of any kind. Always keep backups of your original files before processing.

## License

[MIT](LICENSE)
