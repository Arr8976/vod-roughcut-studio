from __future__ import annotations

import numpy as np

from roughcut.audio import AudioFeatures
from roughcut.config import (
    FRAME_ENERGY_SEC,
    LEAD_IN_SEC,
    LEAD_OUT_BASE_SEC,
    MIN_MARKER_SEC,
    SAMPLE_RATE,
)
from roughcut.ffmpeg_util import extract_pcm
from roughcut.models import Marker, Profile


def build_markers(
    features: AudioFeatures,
    profile: Profile,
    duration_sec: float,
    video_path: str | None = None,
) -> list[Marker]:
    if len(features.fused) < 4:
        return [Marker(0.0, duration_sec, 0.0, "전체")]

    percentile = 70 if profile.mode == "solo" else 65
    fused_cut = float(np.percentile(features.fused, percentile))
    speech_cut = 0.32
    active = (features.fused >= fused_cut) | (features.speech >= speech_cut)

    regions = _active_regions(features.times, active, duration_sec)
    keep: list[Marker] = []
    for start, end in regions:
        if end - start < profile.silence_tolerance:
            continue
        keep.append(Marker(start, end, _peak(features, start, end)))

    keep = [_pad_marker(m, profile, duration_sec) for m in keep]
    if video_path:
        keep = [_snap_marker(m, video_path, duration_sec, profile) for m in keep]
    keep = [m for m in keep if m.duration >= MIN_MARKER_SEC]
    keep = _merge(keep, profile)
    keep = _split_long(keep, profile)
    keep = _anchors(keep, features, duration_sec, profile)
    keep.sort(key=lambda m: m.start_sec)
    for i, marker in enumerate(keep, 1):
        marker.label = marker.label or f"Cut {i:02d}"
    return keep


def _active_regions(
    times: np.ndarray, active: np.ndarray, duration_sec: float
) -> list[tuple[float, float]]:
    regions: list[tuple[float, float]] = []
    on = False
    start = 0.0
    for i, flag in enumerate(active):
        t = float(times[i])
        if flag and not on:
            on = True
            start = t
        elif not flag and on:
            on = False
            regions.append((start, t))
    if on:
        regions.append((start, duration_sec))
    if not regions:
        regions.append((0.0, duration_sec))
    return regions


def _peak(features: AudioFeatures, start: float, end: float) -> float:
    mask = (features.times >= start) & (features.times <= end)
    if not np.any(mask):
        return 0.0
    return float(np.max(features.fused[mask]))


def _pad_marker(marker: Marker, profile: Profile, duration_sec: float) -> Marker:
    lead_out = LEAD_OUT_BASE_SEC + (0.17 if marker.score >= 1.2 else 0.0)
    lead_out += profile.silence_tolerance * 0.08
    start = max(0.0, marker.start_sec - LEAD_IN_SEC)
    end = min(duration_sec, marker.end_sec + lead_out)
    return Marker(start, end, marker.score, marker.label)


def _snap_marker(
    marker: Marker, video_path: str, duration_sec: float, profile: Profile
) -> Marker:
    window = max(0.8, min(3.0, profile.silence_tolerance * 1.5))
    raw = extract_pcm(
        video_path,
        start_sec=max(0.0, marker.start_sec - window),
        duration_sec=(marker.end_sec - marker.start_sec) + window * 2,
    )
    samples = np.frombuffer(raw, dtype=np.float32)
    origin = max(0.0, marker.start_sec - window)
    start = _snap_edge(samples, origin, marker.start_sec, True)
    end = _snap_edge(samples, origin, marker.end_sec, False)
    start = max(0.0, start)
    end = min(duration_sec, max(start + MIN_MARKER_SEC, end))
    return Marker(start, end, marker.score, marker.label)


def _snap_edge(samples: np.ndarray, origin: float, t: float, is_start: bool) -> float:
    frame = int(SAMPLE_RATE * FRAME_ENERGY_SEC)
    if frame <= 0 or len(samples) < frame:
        return t
    rel = t - origin
    idx = int(rel * SAMPLE_RATE)
    span = int(SAMPLE_RATE * 1.6)
    if is_start:
        a = max(0, idx - span)
        b = min(len(samples), idx + int(SAMPLE_RATE * 0.2))
    else:
        a = max(0, idx - int(SAMPLE_RATE * 0.2))
        b = min(len(samples), idx + span)
    sl = samples[a:b]
    energies = [
        float(np.mean(sl[i : i + frame] ** 2))
        for i in range(0, max(0, len(sl) - frame), frame)
    ]
    if not energies:
        return t
    thresh = max(1e-8, float(np.percentile(energies, 20)))
    quiet = [i for i, e in enumerate(energies) if e <= thresh]
    if not quiet:
        return t
    chosen = quiet[0] if is_start else quiet[-1]
    snapped = origin + (a / SAMPLE_RATE) + chosen * FRAME_ENERGY_SEC
    return snapped if is_start else snapped + FRAME_ENERGY_SEC


def _merge(markers: list[Marker], profile: Profile) -> list[Marker]:
    if not markers:
        return []
    markers = sorted(markers, key=lambda m: m.start_sec)
    max_gap = max(1.0, min(2.5, profile.silence_tolerance * 1.4))
    max_dur = max(30.0, min(90.0, 65.0))
    out = [markers[0]]
    for cur in markers[1:]:
        prev = out[-1]
        gap = cur.start_sec - prev.end_sec
        merged_dur = cur.end_sec - prev.start_sec
        if gap <= max_gap and merged_dur <= max_dur:
            out[-1] = Marker(
                prev.start_sec,
                max(prev.end_sec, cur.end_sec),
                max(prev.score, cur.score),
                prev.label,
            )
        else:
            out.append(cur)
    return out


def _split_long(markers: list[Marker], profile: Profile) -> list[Marker]:
    limit = max(30.0, min(90.0, profile.avg_shot_length * 18.0))
    out: list[Marker] = []
    for marker in markers:
        if marker.duration <= limit:
            out.append(marker)
            continue
        t = marker.start_sec
        while t < marker.end_sec - MIN_MARKER_SEC:
            nxt = min(marker.end_sec, t + limit)
            out.append(Marker(t, nxt, marker.score, marker.label))
            t = nxt
    return out


def _anchors(
    markers: list[Marker],
    features: AudioFeatures,
    duration_sec: float,
    profile: Profile,
) -> list[Marker]:
    out = list(markers)
    if duration_sec > 180 and not any(m.start_sec < 180 for m in out):
        intro = _best_window(features, 0.0, min(180.0, duration_sec), 12.0)
        if intro:
            out.append(intro)
    if duration_sec > 300 and not any(m.start_sec > duration_sec - 300 for m in out):
        outro = _best_window(features, max(0.0, duration_sec - 300.0), duration_sec, 12.0)
        if outro:
            out.append(outro)
    return out


def _best_window(
    features: AudioFeatures, start: float, end: float, length: float
) -> Marker | None:
    mask = (features.times >= start) & (features.times <= end)
    if not np.any(mask):
        return None
    idx = int(np.argmax(features.fused[mask]))
    times = features.times[mask]
    center = float(times[idx])
    s = max(start, center - 2.0)
    e = min(end, s + length)
    if e - s < MIN_MARKER_SEC:
        return None
    return Marker(s, e, float(np.max(features.fused[mask])), "앵커")
