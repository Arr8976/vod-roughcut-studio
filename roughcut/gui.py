from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from roughcut.db import ProfileStore
from roughcut.models import JobOptions, Profile
from roughcut.pipeline import run_job

BG = "#111826"
PANEL = "#1a2332"
FG = "#e8eef7"
MUTED = "#93a4bb"
ACCENT = "#3b9eff"


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("VOD Roughcut Studio")
        self.geometry("920x640")
        self.minsize(820, 560)
        self.configure(bg=BG)
        self.store = ProfileStore()
        self.video_path = tk.StringVar()
        self.profile_name = tk.StringVar()
        self.mode = tk.StringVar(value="solo")
        self.export_xml = tk.BooleanVar(value=True)
        self.export_fcpxml = tk.BooleanVar(value=True)
        self.export_srt = tk.BooleanVar(value=True)
        self.whisper_model = tk.StringVar(value="small")
        self.busy = False
        self._style()
        self._build()
        self.refresh_profiles()

    def _style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=FG, font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=PANEL, foreground=FG, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=PANEL, foreground=FG, padding=(16, 8))
        style.map("TNotebook.Tab", background=[("selected", ACCENT)])
        style.configure("TButton", background=ACCENT, foreground="#071018", padding=8)
        style.configure("TCheckbutton", background=PANEL, foreground=FG)
        style.configure("TRadiobutton", background=PANEL, foreground=FG)
        style.configure("TEntry", fieldbackground="#0d1320", foreground=FG)
        style.configure("TCombobox", fieldbackground="#0d1320", foreground=FG)
        style.configure("Horizontal.TProgressbar", troughcolor="#0d1320", background=ACCENT)

    def _build(self) -> None:
        pad = ttk.Frame(self)
        pad.pack(fill="both", expand=True, padx=16, pady=16)
        ttk.Label(pad, text="VOD Roughcut Studio", font=("Segoe UI", 18, "bold")).pack(anchor="w")
        ttk.Label(
            pad,
            text="다시보기 파일을 넣으면 Premiere / DaVinci용 가편집 소스(XML, SRT)를 만듭니다. 영상은 PC 밖으로 나가지 않습니다.",
        ).pack(anchor="w", pady=(4, 12))

        nb = ttk.Notebook(pad)
        nb.pack(fill="both", expand=True)
        self.scan_tab = ttk.Frame(nb, style="Card.TFrame")
        self.profile_tab = ttk.Frame(nb, style="Card.TFrame")
        nb.add(self.scan_tab, text="가편집")
        nb.add(self.profile_tab, text="프로필")
        self._build_scan()
        self._build_profile()

    def _build_scan(self) -> None:
        root = self.scan_tab
        inner = ttk.Frame(root, style="Card.TFrame")
        inner.pack(fill="both", expand=True, padx=16, pady=16)

        row = ttk.Frame(inner, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="다시보기 파일", style="Card.TLabel").pack(anchor="w")
        file_row = ttk.Frame(row, style="Card.TFrame")
        file_row.pack(fill="x", pady=6)
        ttk.Entry(file_row, textvariable=self.video_path).pack(side="left", fill="x", expand=True)
        ttk.Button(file_row, text="선택", command=self.pick_file).pack(side="left", padx=(8, 0))

        opts = ttk.Frame(inner, style="Card.TFrame")
        opts.pack(fill="x", pady=12)
        ttk.Label(opts, text="프로필", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        self.profile_combo = ttk.Combobox(opts, textvariable=self.profile_name, state="readonly", width=28)
        self.profile_combo.grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.profile_combo.bind("<<ComboboxSelected>>", lambda _e: self._load_profile_fields(self.profile_name.get()))
        ttk.Label(opts, text="모드", style="Card.TLabel").grid(row=0, column=1, sticky="w", padx=(24, 0))
        mode = ttk.Frame(opts, style="Card.TFrame")
        mode.grid(row=1, column=1, sticky="w", padx=(24, 0), pady=(4, 0))
        ttk.Radiobutton(mode, text="솔로", variable=self.mode, value="solo").pack(side="left")
        ttk.Radiobutton(mode, text="합방", variable=self.mode, value="collab").pack(side="left", padx=(12, 0))

        ttk.Label(opts, text="자막 모델", style="Card.TLabel").grid(row=0, column=2, sticky="w", padx=(24, 0))
        ttk.Combobox(
            opts,
            textvariable=self.whisper_model,
            values=("small", "medium", "large-v3-turbo"),
            state="readonly",
            width=18,
        ).grid(row=1, column=2, sticky="w", padx=(24, 0), pady=(4, 0))

        checks = ttk.Frame(inner, style="Card.TFrame")
        checks.pack(fill="x", pady=(4, 12))
        ttk.Checkbutton(checks, text="Premiere XML", variable=self.export_xml).pack(side="left")
        ttk.Checkbutton(checks, text="DaVinci FCPXML", variable=self.export_fcpxml).pack(side="left", padx=12)
        ttk.Checkbutton(checks, text="시퀀스 SRT", variable=self.export_srt).pack(side="left")

        ttk.Label(
            inner,
            text="편집기에서 미디어가 오프라인으로 나오면, XML과 영상 파일명이 같은 폴더에 있는지 확인하세요.",
            style="Muted.TLabel",
        ).pack(anchor="w")

        btns = ttk.Frame(inner, style="Card.TFrame")
        btns.pack(fill="x", pady=12)
        self.start_btn = ttk.Button(btns, text="가편집 시작", command=self.start_job)
        self.start_btn.pack(side="left")
        ttk.Button(btns, text="결과 폴더 열기", command=self.open_folder).pack(side="left", padx=8)

        self.progress = ttk.Progressbar(inner, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(8, 6))
        self.status = ttk.Label(inner, text="대기 중", style="Muted.TLabel")
        self.status.pack(anchor="w")
        self.log = tk.Text(inner, height=12, bg="#0d1320", fg=FG, insertbackground=FG, relief="flat")
        self.log.pack(fill="both", expand=True, pady=(8, 0))

    def _build_profile(self) -> None:
        inner = ttk.Frame(self.profile_tab, style="Card.TFrame")
        inner.pack(fill="both", expand=True, padx=16, pady=16)
        self.p_name = tk.StringVar()
        self.p_asl = tk.DoubleVar(value=3.8)
        self.p_sil = tk.DoubleVar(value=0.8)
        self.p_thr = tk.DoubleVar(value=0.95)
        self.p_vocab = tk.StringVar()

        ttk.Label(inner, text="프로필 이름", style="Card.TLabel").pack(anchor="w")
        ttk.Entry(inner, textvariable=self.p_name).pack(fill="x", pady=(4, 10))
        self._slider(inner, "평균 샷 길이 (초)", self.p_asl, 1.2, 6.0)
        self._slider(inner, "침묵 허용 (초)", self.p_sil, 0.3, 2.5)
        self._slider(inner, "에너지 문턱", self.p_thr, 0.5, 1.5)
        ttk.Label(inner, text="자막 키워드 (쉼표 구분)", style="Card.TLabel").pack(anchor="w", pady=(8, 0))
        ttk.Entry(inner, textvariable=self.p_vocab).pack(fill="x", pady=(4, 12))

        row = ttk.Frame(inner, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="솔로 프리셋", command=lambda: self.load_preset("solo")).pack(side="left")
        ttk.Button(row, text="합방 프리셋", command=lambda: self.load_preset("collab")).pack(side="left", padx=8)
        ttk.Button(row, text="저장", command=self.save_profile).pack(side="left", padx=8)
        ttk.Button(row, text="삭제", command=self.delete_profile).pack(side="left")
        ttk.Label(
            inner,
            text="유튜브 링크 분석은 넣지 않았습니다. 로컬 숫자만 저장합니다.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=12)

    def _slider(self, parent, label: str, var: tk.DoubleVar, lo: float, hi: float) -> None:
        ttk.Label(parent, text=label, style="Card.TLabel").pack(anchor="w")
        ttk.Scale(parent, from_=lo, to=hi, variable=var, orient="horizontal").pack(fill="x", pady=(2, 8))

    def pick_file(self) -> None:
        path = filedialog.askopenfilename(
            title="다시보기 영상 선택",
            filetypes=[
                ("Video", "*.mp4 *.mkv *.mov *.avi *.webm *.ts"),
                ("All", "*.*"),
            ],
        )
        if path:
            self.video_path.set(path)

    def refresh_profiles(self) -> None:
        names = self.store.list_names()
        self.profile_combo["values"] = names
        if names and not self.profile_name.get():
            self.profile_name.set(names[0])
            self._load_profile_fields(names[0])

    def _load_profile_fields(self, name: str) -> None:
        prof = self.store.get(name)
        if not prof:
            return
        self.p_name.set(prof.name)
        self.p_asl.set(prof.avg_shot_length)
        self.p_sil.set(prof.silence_tolerance)
        self.p_thr.set(prof.highlight_rms_threshold)
        self.p_vocab.set(prof.custom_vocab)
        self.mode.set(prof.mode)

    def load_preset(self, mode: str) -> None:
        name = self.p_name.get().strip() or ("합방 기본" if mode == "collab" else "솔로 기본")
        prof = Profile.preset(name, mode)
        self.p_name.set(prof.name)
        self.p_asl.set(prof.avg_shot_length)
        self.p_sil.set(prof.silence_tolerance)
        self.p_thr.set(prof.highlight_rms_threshold)
        self.mode.set(mode)

    def save_profile(self) -> None:
        name = self.p_name.get().strip()
        if not name:
            messagebox.showwarning("프로필", "이름을 입력하세요.")
            return
        prof = Profile(
            name=name,
            mode=self.mode.get(),
            avg_shot_length=float(self.p_asl.get()),
            silence_tolerance=float(self.p_sil.get()),
            highlight_rms_threshold=float(self.p_thr.get()),
            speech_density_weight=0.50 if self.mode.get() == "collab" else 0.65,
            laughter_sensitivity=1.35 if self.mode.get() == "collab" else 1.20,
            custom_vocab=self.p_vocab.get().strip(),
        )
        self.store.save(prof)
        self.refresh_profiles()
        self.profile_name.set(name)
        messagebox.showinfo("프로필", f"'{name}' 저장됨")

    def delete_profile(self) -> None:
        name = self.p_name.get().strip()
        if not name:
            return
        self.store.delete(name)
        self.refresh_profiles()

    def start_job(self) -> None:
        if self.busy:
            return
        path = self.video_path.get().strip()
        if not path or not Path(path).exists():
            messagebox.showwarning("가편집", "다시보기 파일을 선택하세요.")
            return
        prof = self.store.get(self.profile_name.get()) or Profile.preset("솔로 기본", self.mode.get())
        prof.mode = self.mode.get()
        self.busy = True
        self.start_btn.configure(state="disabled")
        self.log.delete("1.0", "end")
        options = JobOptions(
            video_path=path,
            profile=prof,
            export_xml=self.export_xml.get(),
            export_fcpxml=self.export_fcpxml.get(),
            export_srt=self.export_srt.get(),
            whisper_model=self.whisper_model.get(),
        )
        threading.Thread(target=self._run, args=(options,), daemon=True).start()

    def _run(self, options: JobOptions) -> None:
        try:
            result = run_job(options, progress=self._on_progress)
            files = "\n".join(result.outputs) or "(저장된 파일 없음)"
            self._log(
                f"원본 {result.source_duration/60:.1f}분 → 가편집 {result.timeline_duration/60:.1f}분, 컷 {len(result.markers)}개\n{files}"
            )
        except Exception as exc:
            self._log(f"오류: {exc}")
            self.after(0, lambda: messagebox.showerror("가편집 실패", str(exc)))
        finally:
            self.busy = False
            self.after(0, lambda: self.start_btn.configure(state="normal"))

    def _on_progress(self, step: str, pct: float, msg: str) -> None:
        self.after(0, lambda: self._apply_progress(pct, msg))

    def _apply_progress(self, pct: float, msg: str) -> None:
        self.progress["value"] = max(0, min(100, pct * 100))
        self.status.configure(text=msg)
        self._log(msg)

    def _log(self, msg: str) -> None:
        self.log.insert("end", msg + "\n")
        self.log.see("end")

    def open_folder(self) -> None:
        path = self.video_path.get().strip()
        folder = str(Path(path).parent) if path else os.getcwd()
        if sys.platform == "win32":
            os.startfile(folder)  # noqa: S606
        else:
            subprocess.Popen(["xdg-open", folder])


def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
