from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from roughcut.models import MediaInfo


def ffmpeg_bin() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError(
            "ffmpeg를 찾을 수 없습니다. PATH에 ffmpeg를 넣거나 imageio-ffmpeg를 설치하세요."
        ) from exc


def _run_ffmpeg(args: list[str], capture: bool = True) -> subprocess.CompletedProcess:
    creation = 0
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        creation = subprocess.CREATE_NO_WINDOW
    return subprocess.run(
        args,
        capture_output=capture,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creation,
        check=False,
    )


def probe_media(path: str) -> MediaInfo:
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(path)

    ff = ffmpeg_bin()
    proc = _run_ffmpeg(
        [
            ff,
            "-hide_banner",
            "-i",
            str(src),
            "-f",
            "null",
            "-",
        ]
    )
    text = (proc.stderr or "") + (proc.stdout or "")
    duration = _parse_duration(text)
    fps = _parse_fps(text)
    width, height = _parse_size(text)
    return MediaInfo(
        path=str(src.resolve()),
        duration_sec=duration,
        fps=fps or 60.0,
        width=width or 1920,
        height=height or 1080,
    )


def _parse_duration(text: str) -> float:
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if not match:
        raise RuntimeError("영상 길이를 읽지 못했습니다. ffmpeg 출력을 확인하세요.")
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _parse_fps(text: str) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)\s*fps", text)
    if match:
        return float(match.group(1))
    match = re.search(r"(\d+(?:\.\d+)?)\s*tbr", text)
    if match:
        return float(match.group(1))
    return 60.0


def _parse_size(text: str) -> tuple[int, int]:
    match = re.search(r",\s*(\d{2,5})x(\d{2,5})", text)
    if not match:
        return 1920, 1080
    return int(match.group(1)), int(match.group(2))


def extract_pcm(
    path: str,
    start_sec: float = 0.0,
    duration_sec: float | None = None,
    sample_rate: int = 16_000,
) -> bytes:
    ff = ffmpeg_bin()
    args = [
        ff,
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{max(0.0, start_sec):.3f}",
        "-i",
        path,
    ]
    if duration_sec is not None:
        args.extend(["-t", f"{max(0.05, duration_sec):.3f}"])
    args.extend(
        [
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-f",
            "f32le",
            "pipe:1",
        ]
    )
    creation = 0
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        creation = subprocess.CREATE_NO_WINDOW
    proc = subprocess.run(
        args,
        capture_output=True,
        creationflags=creation,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"오디오 추출 실패: {err.strip() or proc.returncode}")
    return proc.stdout


def file_uri(path: str) -> str:
    from urllib.parse import quote

    posix = Path(path).resolve().as_posix()
    return "file://localhost/" + quote(posix, safe=":/")
