from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from roughcut.audio import extract_features_chunked
from roughcut.cutter import build_markers
from roughcut.exporters.fcpxml import write_fcpxml
from roughcut.exporters.xml import write_premiere_xml
from roughcut.ffmpeg_util import probe_media
from roughcut.models import JobOptions, JobResult
from roughcut.subtitles import remap_to_sequence, write_srt
from roughcut.transcribe import transcribe_markers

ProgressCb = Callable[[str, float, str], None]


def run_job(options: JobOptions, progress: ProgressCb | None = None) -> JobResult:
    def report(step: str, pct: float, msg: str) -> None:
        if progress:
            progress(step, pct, msg)

    report("probe", 0.02, "영상 정보 읽는 중")
    media = probe_media(options.video_path)
    profile = options.profile
    report("audio", 0.08, f"오디오 추출 시작 ({media.duration_sec:.0f}초)")
    features = extract_features_chunked(
        options.video_path,
        media.duration_sec,
        speech_weight=profile.speech_density_weight,
        laughter_sens=profile.laughter_sensitivity,
        progress=report,
    )
    report("cut", 0.62, "침묵 구간 절삭 중")
    markers = build_markers(
        features,
        profile,
        media.duration_sec,
        video_path=options.video_path,
    )
    if not markers:
        raise RuntimeError("남길 컷 구간을 찾지 못했습니다. 침묵 허용값을 낮춰 보세요.")

    cues = []
    if options.export_srt:
        try:
            report("stt", 0.70, "컷 구간 자막 인식 중")
            cues = transcribe_markers(
                options.video_path,
                markers,
                vocab=profile.custom_vocab,
                model_size=options.whisper_model,
                language=options.language,
                progress=report,
            )
        except Exception as exc:
            report("stt", 0.88, f"자막 건너뜀: {exc}")
            cues = []

    src = Path(options.video_path)
    stem = src.stem
    folder = src.parent
    outputs: list[str] = []
    seq_cues = remap_to_sequence(markers, cues) if cues else []

    if options.export_xml:
        report("export", 0.90, "Premiere XML 작성 중")
        outputs.append(write_premiere_xml(markers, media, str(folder / f"{stem}.xml")))
    if options.export_fcpxml:
        report("export", 0.93, "DaVinci FCPXML 작성 중")
        outputs.append(write_fcpxml(markers, media, str(folder / f"{stem}.fcpxml")))
    if options.export_srt and seq_cues:
        report("export", 0.96, "시퀀스 동기화 SRT 작성 중")
        outputs.append(write_srt(seq_cues, str(folder / f"{stem}_자막.srt")))

    timeline = sum(m.duration for m in markers)
    report("done", 1.0, f"완료: 원본 {media.duration_sec/60:.1f}분 → 가편집 {timeline/60:.1f}분")
    return JobResult(
        markers=markers,
        cues=seq_cues,
        outputs=outputs,
        source_duration=media.duration_sec,
        timeline_duration=timeline,
    )
