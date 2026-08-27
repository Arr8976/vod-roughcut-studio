from __future__ import annotations

import numpy as np

from roughcut.config import SAMPLE_RATE, models_dir
from roughcut.ffmpeg_util import extract_pcm
from roughcut.models import Marker, SubtitleCue


def transcribe_markers(
    video_path: str,
    markers: list[Marker],
    vocab: str = "",
    model_size: str = "small",
    language: str = "ko",
    progress=None,
) -> list[SubtitleCue]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper가 없습니다. pip install faster-whisper 후 다시 시도하세요."
        ) from exc

    device, compute = _device()
    if progress:
        progress("stt", 0.72, f"Whisper 모델 준비 중 ({model_size}, {device})")
    model = WhisperModel(
        model_size,
        device=device,
        compute_type=compute,
        download_root=str(models_dir()),
    )
    prompt = _prompt(vocab)
    cues: list[SubtitleCue] = []
    total = max(1, len(markers))
    for i, marker in enumerate(markers, 1):
        if progress:
            progress("stt", 0.72 + 0.18 * (i / total), f"자막 인식 {i}/{total}")
        start = max(0.0, marker.start_sec - 1.5)
        dur = (marker.end_sec + 2.0) - start
        raw = extract_pcm(video_path, start_sec=start, duration_sec=dur)
        audio = np.frombuffer(raw, dtype=np.float32)
        if audio.size < SAMPLE_RATE * 0.4:
            continue
        segments, _ = model.transcribe(
            audio,
            language=language,
            vad_filter=True,
            initial_prompt=prompt or None,
            beam_size=1,
        )
        for seg in segments:
            text = (seg.text or "").strip()
            if not text:
                continue
            cues.append(
                SubtitleCue(
                    start_sec=start + float(seg.start),
                    end_sec=start + float(seg.end),
                    text=text,
                )
            )
    return cues


def _prompt(vocab: str) -> str:
    terms = [t.strip() for t in vocab.split(",") if t.strip()][:15]
    base = "다음은 한국어 인터넷 방송 대화 자막입니다."
    if terms:
        base += " 주요 키워드: " + ", ".join(terms) + "."
    return base + " 자연스러운 구어체로 정확히 전사합니다."


def _device() -> tuple[str, str]:
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:
        pass
    return "cpu", "int8"
