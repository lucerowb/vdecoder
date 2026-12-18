"""Tkinter GUI application for Vaulty File Decoder."""

import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Dict, List, Optional

from .decoder import IGNORED_FILENAMES, VaultyAnalyzer, VaultyDecoder


class VaultyGUI:
    """Thread-safe dark-themed GUI for decoding Vaulty files."""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("vdecoder — Media Recovery Tool")
        self.root.geometry("920x720")
        self.root.configure(bg="#1a1a2e")

        self.selected_files: List[Path] = []
        self.file_roots: Dict[Path, Optional[Path]] = {}
        self.output_folder: Optional[Path] = None
        self._cancel_event = threading.Event()
        self._worker: Optional[threading.Thread] = None

        self._create_widgets()

    def _create_widgets(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Dark.TFrame", background="#1a1a2e")
        style.configure("Dark.TLabelframe", background="#1a1a2e", foreground="#e0e0e0")
        style.configure("Dark.TLabelframe.Label", background="#1a1a2e", foreground="#e0e0e0")

        main_frame = ttk.Frame(self.root, style="Dark.TFrame")
        main_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        tk.Label(
            main_frame,
            text="vdecoder — Media Recovery Tool",
            font=("Arial", 18, "bold"),
            fg="#e94560",
            bg="#1a1a2e",
        ).pack(pady=(2, 12))

        # File selection
        file_frame = ttk.LabelFrame(main_frame, text=" Select Files ", padding=10, style="Dark.TLabelframe")
        file_frame.pack(fill=tk.X, pady=5)

        btn_frame = ttk.Frame(file_frame, style="Dark.TFrame")
        btn_frame.pack(fill=tk.X)

        self._make_btn(btn_frame, "Add Files", self._add_files, "#0f3460", "white").pack(side=tk.LEFT, padx=4)
        self._make_btn(btn_frame, "Add Folder", self._add_folder, "#0f3460", "white").pack(side=tk.LEFT, padx=4)
        self._make_btn(btn_frame, "Inspect", self._inspect_files, "#1f4068", "white").pack(side=tk.LEFT, padx=4)
        self._make_btn(btn_frame, "Clear All", self._clear_files, "#e94560", "white").pack(side=tk.LEFT, padx=4)
        self._make_btn(btn_frame, "Output Folder", self._select_output_folder, "#16213e", "#e94560").pack(
            side=tk.RIGHT, padx=4
        )

        self.output_label_var = tk.StringVar(value="Output: same folder as source file")
        tk.Label(
            file_frame,
            textvariable=self.output_label_var,
            fg="#a0a0c0",
            bg="#1a1a2e",
            font=("Arial", 9),
            anchor=tk.W,
        ).pack(fill=tk.X, pady=(6, 2))

        self.file_listbox = tk.Listbox(
            file_frame,
            height=7,
            bg="#16213e",
            fg="#e0e0e0",
            selectbackground="#0f3460",
            font=("Menlo", 10),
        )
        self.file_listbox.pack(fill=tk.X, pady=4)

        # Password
        pwd_frame = ttk.LabelFrame(main_frame, text=" Password (Optional) ", padding=10, style="Dark.TLabelframe")
        pwd_frame.pack(fill=tk.X, pady=5)

        pwd_row = ttk.Frame(pwd_frame, style="Dark.TFrame")
        pwd_row.pack(fill=tk.X)
        tk.Label(pwd_row, text="Password:", fg="#e0e0e0", bg="#1a1a2e", font=("Arial", 10)).pack(side=tk.LEFT)
        self.password_entry = tk.Entry(
            pwd_row, show="*", bg="#16213e", fg="#e0e0e0", insertbackground="#e0e0e0", font=("Arial", 11)
        )
        self.password_entry.pack(side=tk.LEFT, padx=8, fill=tk.X, expand=True)

        # Options
        opts_frame = ttk.LabelFrame(main_frame, text=" Options ", padding=10, style="Dark.TLabelframe")
        opts_frame.pack(fill=tk.X, pady=5)

        self.restore_ext_var = tk.BooleanVar(value=True)
        self.deep_scan_var = tk.BooleanVar(value=True)
        self.add_suffix_var = tk.BooleanVar(value=False)
        self.overwrite_var = tk.BooleanVar(value=True)

        for text, var in [
            ("Restore original file extension from content/header (works for renamed files)", self.restore_ext_var),
            ("Deep scan (fallback to base64, gzip, zlib, XOR, OpenSSL)", self.deep_scan_var),
            ("Append '_decoded' to output filename (e.g., video_decoded.mp4)", self.add_suffix_var),
            ("Overwrite existing output files (uncheck to auto-number)", self.overwrite_var),
        ]:
            tk.Checkbutton(
                opts_frame,
                text=text,
                variable=var,
                bg="#1a1a2e",
                fg="#e0e0e0",
                selectcolor="#16213e",
                activebackground="#1a1a2e",
                activeforeground="#e0e0e0",
                font=("Arial", 10),
            ).pack(anchor=tk.W)

        # Action buttons
        action_row = ttk.Frame(main_frame, style="Dark.TFrame")
        action_row.pack(fill=tk.X, pady=8)

        self.decode_btn = tk.Button(
            action_row,
            text="DECODE FILES",
            command=self._start_decode,
            bg="#e94560",
            fg="white",
            font=("Arial", 13, "bold"),
            relief=tk.RAISED,
            bd=2,
            activebackground="#c73652",
            activeforeground="white",
        )
        self.decode_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        self.cancel_btn = tk.Button(
            action_row,
            text="STOP",
            command=self._cancel_decode,
            bg="#333355",
            fg="white",
            font=("Arial", 12, "bold"),
            state=tk.DISABLED,
        )
        self.cancel_btn.pack(side=tk.RIGHT)

        self.progress = ttk.Progressbar(main_frame, mode="determinate")
        self.progress.pack(fill=tk.X, pady=4)

        # Log
        log_frame = ttk.LabelFrame(main_frame, text=" Output Log ", padding=6, style="Dark.TLabelframe")
        log_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            height=10,
            bg="#16213e",
            fg="#e0e0e0",
            font=("Menlo", 10),
            insertbackground="#e0e0e0",
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        self.status_var = tk.StringVar(value="Ready - Select files or a Vaulty folder to decode")
        tk.Label(
            main_frame,
            textvariable=self.status_var,
            bg="#0f3460",
            fg="#e0e0e0",
            font=("Arial", 9),
            anchor=tk.W,
            relief=tk.SUNKEN,
            padx=6,
            pady=3,
        ).pack(fill=tk.X, pady=(4, 0))

    @staticmethod
    def _make_btn(parent, text, command, bg, fg):
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            font=("Arial", 10, "bold"),
            relief=tk.RAISED,
            bd=2,
            padx=8,
            pady=3,
        )

    def _add_files(self):
        files = filedialog.askopenfilenames(
            title="Select Vaulty files",
            filetypes=[("All files", "*.*"), ("Vaulty files", "*.11 *.22 *.vdata *.vaulty *.vault")],
        )
        added = 0
        for f in files:
            p = Path(f)
            if p.name in IGNORED_FILENAMES or p in self.file_roots:
                continue
            self.selected_files.append(p)
            self.file_roots[p] = None
            self.file_listbox.insert(tk.END, str(p))
            added += 1
        self.status_var.set(f"Selected {len(self.selected_files)} file(s) (+{added})")

    def _add_folder(self):
        folder = filedialog.askdirectory(title="Select folder containing Vaulty files")
        if not folder:
            return
        base = Path(folder)
        added = 0
        for root_dir, _, files in os.walk(base):
            for name in sorted(files):
                if name in IGNORED_FILENAMES:
                    continue
                p = Path(root_dir) / name
                if p not in self.file_roots:
                    self.selected_files.append(p)
                    self.file_roots[p] = base
                    self.file_listbox.insert(tk.END, str(p))
                    added += 1
        self.status_var.set(f"Added {added} file(s) from {base.name} (total: {len(self.selected_files)})")

    def _clear_files(self):
        self.selected_files.clear()
        self.file_roots.clear()
        self.file_listbox.delete(0, tk.END)
        self.progress["value"] = 0
        self.status_var.set("Files cleared")

    def _select_output_folder(self):
        folder = filedialog.askdirectory(title="Select output folder")
        if folder:
            self.output_folder = Path(folder)
            self.output_label_var.set(f"Output: {self.output_folder}")
            self.status_var.set(f"Output folder set to {self.output_folder}")

    def _log(self, message: str):
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)

    def _log_async(self, message: str):
        self.root.after(0, lambda m=message: self._log(m))

    def _inspect_files(self):
        if not self.selected_files:
            messagebox.showinfo("Inspect", "Please add files or a folder first.")
            return
        self._log("=== Inspecting selected files ===")
        for p in self.selected_files[:50]:
            try:
                info = VaultyAnalyzer(p).detect_format()
                self._log(
                    f"{p.name} -> {info['best_match']} | offset={info['header_offset']} | "
                    f"ext={info['detected_ext']} | {info['file_size']} bytes"
                )
            except Exception as exc:
                self._log(f"{p.name} -> ERROR: {exc}")
        if len(self.selected_files) > 50:
            self._log(f"... ({len(self.selected_files) - 50} more files not shown)")

    def _start_decode(self):
        if not self.selected_files:
            messagebox.showwarning("Warning", "Please select files or a folder first.")
            return
        if self._worker and self._worker.is_alive():
            return

        self._cancel_event.clear()
        self.decode_btn.config(state=tk.DISABLED)
        self.cancel_btn.config(state=tk.NORMAL)
        self.progress["maximum"] = len(self.selected_files)
        self.progress["value"] = 0

        files_snapshot = list(self.selected_files)
        roots_snapshot = dict(self.file_roots)
        password = self.password_entry.get() or None
        options = {
            "output_dir": self.output_folder,
            "password": password,
            "restore_ext": self.restore_ext_var.get(),
            "deep_scan": self.deep_scan_var.get(),
            "add_decoded_suffix": self.add_suffix_var.get(),
            "overwrite": self.overwrite_var.get(),
        }

        self._worker = threading.Thread(
            target=self._decode_worker,
            args=(files_snapshot, roots_snapshot, options),
            daemon=True,
        )
        self._worker.start()

    def _cancel_decode(self):
        self._cancel_event.set()
        self.status_var.set("Stopping after current file...")

    def _decode_worker(self, files: List[Path], roots: Dict[Path, Optional[Path]], options: dict):
        ok_count = 0
        fail_count = 0
        total = len(files)

        self._log_async(f"=== Starting decode of {total} file(s) ===")
        for idx, filepath in enumerate(files, start=1):
            if self._cancel_event.is_set():
                self._log_async("Cancelled by user.")
                break
            try:
                decoder = VaultyDecoder(filepath)
                res = decoder.decode(
                    output_dir=options["output_dir"],
                    password=options["password"],
                    restore_ext=options["restore_ext"],
                    add_decoded_suffix=options["add_decoded_suffix"],
                    deep_scan=options["deep_scan"],
                    relative_to=roots.get(filepath),
                    overwrite=options["overwrite"],
                )
                ok_count += 1
                self._log_async(f"[OK] {filepath.name} -> {res.output} ({res.method}, offset={res.header_offset})")
            except Exception as exc:
                fail_count += 1
                self._log_async(f"[FAIL] {filepath.name}: {exc}")

            self.root.after(0, lambda v=idx, t=total: self._update_progress(v, t))

        self.root.after(0, lambda: self._finish_decode(ok_count, fail_count, total))

    def _update_progress(self, value: int, total: int):
        self.progress["value"] = value
        self.status_var.set(f"Processed {value}/{total} file(s)")

    def _finish_decode(self, ok_count: int, fail_count: int, total: int):
        self.decode_btn.config(state=tk.NORMAL)
        self.cancel_btn.config(state=tk.DISABLED)
        summary = f"Done: {ok_count} decoded, {fail_count} failed (out of {total})"
        self.status_var.set(summary)
        self._log(f"=== {summary} ===")

    def run(self):
        self.root.mainloop()
