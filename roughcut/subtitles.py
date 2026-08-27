from __future__ import annotations

from pathlib import Path

from roughcut.models import Marker, SubtitleCue


def remap_to_sequence(markers: list[Marker], cues: list[SubtitleCue]) -> list[SubtitleCue]:
    remapped: list[SubtitleCue] = []
    seq = 0.0
    for marker in markers:
        max_end = max(0.20, marker.duration - 0.05)
        for cue in cues:
            if cue.start_sec >= marker.start_sec - 0.3 and cue.start_sec < marker.end_sec - 0.05:
                start = max(0.0, cue.start_sec - marker.start_sec)
                end = min(max_end, cue.end_sec - marker.start_sec)
                if end > start:
                    remapped.append(
                        SubtitleCue(
                            start_sec=round(seq + start, 3),
                            end_sec=round(seq + end, 3),
                            text=cue.text,
                            speaker=cue.speaker,
                        )
                    )
        seq += marker.duration
    return remapped


def srt_timestamp(sec: float) -> str:
    sec = max(0.0, sec)
    hours = int(sec // 3600)
    minutes = int((sec % 3600) // 60)
    seconds = int(sec % 60)
    millis = int(round((sec - int(sec)) * 1000))
    if millis >= 1000:
        seconds += 1
        millis = 0
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def write_srt(cues: list[SubtitleCue], path: str) -> str:
    out = Path(path)
    lines: list[str] = []
    for i, cue in enumerate(cues, 1):
        text = cue.text.strip()
        if not text:
            continue
        lines.append(str(i))
        lines.append(f"{srt_timestamp(cue.start_sec)} --> {srt_timestamp(cue.end_sec)}")
        lines.append(text)
        lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")
    return str(out)
