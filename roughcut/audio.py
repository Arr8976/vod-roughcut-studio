from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import butter, sosfilt

from roughcut.config import (
    BANDS,
    BAND_WEIGHTS,
    CHUNK_OVERLAP_SEC,
    CHUNK_SEC,
    HOP_SEC,
    SAMPLE_RATE,
    WINDOW_SEC,
)
from roughcut.ffmpeg_util import extract_pcm


@dataclass
class AudioFeatures:
    times: np.ndarray
    tension: np.ndarray
    speech: np.ndarray
    laughter: np.ndarray
    fused: np.ndarray


def _sos(low: float, high: float, sr: int) -> np.ndarray:
    nyq = sr / 2.0
    lo = max(1.0, low) / nyq
    hi = min(high, nyq - 10.0) / nyq
    if hi <= lo:
        hi = min(0.99, lo + 0.05)
    return butter(2, [lo, hi], btype="bandpass", output="sos")


def _sliding_rms(samples: np.ndarray, window: int, hop: int) -> np.ndarray:
    if len(samples) < window:
        rms = float(np.sqrt(np.mean(samples**2))) if len(samples) else 0.0
        return np.array([rms], dtype=np.float32)
    n = 1 + (len(samples) - window) // hop
    out = np.empty(n, dtype=np.float32)
    for i in range(n):
        sl = samples[i * hop : i * hop + window]
        out[i] = np.sqrt(np.mean(sl * sl) + 1e-12)
    return out


def _onset(rms: np.ndarray) -> np.ndarray:
    if len(rms) < 2:
        return np.zeros_like(rms)
    diff = np.diff(rms, prepend=rms[0])
    return np.maximum(0.0, diff).astype(np.float32)


def _speech_density(samples: np.ndarray, window: int, hop: int, thresh: float) -> np.ndarray:
    sub = max(1, int(SAMPLE_RATE * 0.04))
    n = 1 + max(0, (len(samples) - window) // hop)
    out = np.zeros(n, dtype=np.float32)
    for i in range(n):
        sl = samples[i * hop : i * hop + window]
        if len(sl) < sub:
            continue
        parts = len(sl) // sub
        active = 0
        for p in range(parts):
            chunk = sl[p * sub : (p + 1) * sub]
            if np.sqrt(np.mean(chunk * chunk) + 1e-12) > thresh * 0.6:
                active += 1
        out[i] = active / max(1, parts)
    return out


def features_from_samples(
    samples: np.ndarray,
    sr: int = SAMPLE_RATE,
    speech_weight: float = 0.65,
    laughter_sens: float = 1.2,
    time_offset: float = 0.0,
) -> AudioFeatures:
    window = int(sr * WINDOW_SEC)
    hop = int(sr * HOP_SEC)
    samples = samples.astype(np.float32, copy=False)
    if samples.size == 0:
        z = np.zeros(1, dtype=np.float32)
        return AudioFeatures(z, z, z, z, z)

    total = _sliding_rms(samples, window, hop)
    vocal = _sliding_rms(sosfilt(_sos(*BANDS["vocal"], sr), samples).astype(np.float32), window, hop)
    presence = _sliding_rms(
        sosfilt(_sos(*BANDS["presence"], sr), samples).astype(np.float32), window, hop
    )
    bass = _sliding_rms(sosfilt(_sos(*BANDS["bass"], sr), samples).astype(np.float32), window, hop)
    n = min(len(total), len(vocal), len(presence), len(bass))
    total, vocal, presence, bass = total[:n], vocal[:n], presence[:n], bass[:n]
    onset = _onset(total)
    w = BAND_WEIGHTS
    tension = (
        vocal * w["vocal"]
        + presence * w["presence"]
        + bass * w["bass"]
        + onset[:n] * w["onset"]
    ).astype(np.float32)

    voc_thresh = max(0.012, float(np.percentile(vocal, 35)) if n else 0.012)
    speech = _speech_density(samples, window, hop, voc_thresh)[:n]
    laughter = np.zeros(n, dtype=np.float32)
    for i in range(n):
        if vocal[i] > 1e-4:
            ratio = presence[i] / (vocal[i] + 1e-4)
            if 0.4 < ratio < 2.5 and vocal[i] > voc_thresh * 0.8:
                laughter[i] = min(3.0, ratio * (vocal[i] / voc_thresh))

    density = np.maximum(0.0, speech - 0.40) * speech_weight * 2.0
    laugh = laughter * laughter_sens * 0.8
    fused = (tension * 0.55 + density + laugh).astype(np.float32)
    times = (np.arange(n, dtype=np.float32) * HOP_SEC) + time_offset + WINDOW_SEC * 0.5
    return AudioFeatures(times, tension, speech, laughter, fused)


def extract_features_chunked(
    video_path: str,
    duration_sec: float,
    speech_weight: float,
    laughter_sens: float,
    progress=None,
) -> AudioFeatures:
    chunks: list[AudioFeatures] = []
    start = 0.0
    while start < duration_sec - 0.2:
        span = min(CHUNK_SEC, duration_sec - start)
        if progress:
            pct = min(0.55, 0.08 + 0.45 * (start / max(duration_sec, 1.0)))
            progress("audio", pct, f"오디오 분석 중 {start:.0f}s / {duration_sec:.0f}s")
        raw = extract_pcm(video_path, start_sec=start, duration_sec=span)
        samples = np.frombuffer(raw, dtype=np.float32)
        feat = features_from_samples(
            samples,
            speech_weight=speech_weight,
            laughter_sens=laughter_sens,
            time_offset=start,
        )
        chunks.append(feat)
        if start + span >= duration_sec:
            break
        start += CHUNK_SEC - CHUNK_OVERLAP_SEC

    if not chunks:
        z = np.zeros(1, dtype=np.float32)
        return AudioFeatures(z, z, z, z, z)
    return _concat_features(chunks)


def _concat_features(chunks: list[AudioFeatures]) -> AudioFeatures:
    times = np.concatenate([c.times for c in chunks])
    tension = np.concatenate([c.tension for c in chunks])
    speech = np.concatenate([c.speech for c in chunks])
    laughter = np.concatenate([c.laughter for c in chunks])
    fused = np.concatenate([c.fused for c in chunks])
    order = np.argsort(times)
    # keep last value for duplicate times from overlap
    uniq_t, uniq_idx = np.unique(times[order][::-1], return_index=True)
    idx = order[::-1][uniq_idx]
    sort = np.argsort(uniq_t)
    idx = idx[sort]
    return AudioFeatures(
        times=times[idx],
        tension=tension[idx],
        speech=speech[idx],
        laughter=laughter[idx],
        fused=fused[idx],
    )
