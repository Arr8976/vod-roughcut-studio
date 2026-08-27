from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Profile:
    name: str
    mode: str = "solo"  # solo | collab
    avg_shot_length: float = 3.8
    silence_tolerance: float = 0.8
    highlight_rms_threshold: float = 0.95
    speech_density_weight: float = 0.65
    laughter_sensitivity: float = 1.2
    custom_vocab: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Profile":
        known = {k: data[k] for k in cls.__dataclass_fields__ if k in data}
        return cls(**known)

    @classmethod
    def preset(cls, name: str, mode: str) -> "Profile":
        if mode == "collab":
            return cls(
                name=name,
                mode="collab",
                avg_shot_length=2.2,
                silence_tolerance=1.2,
                highlight_rms_threshold=1.10,
                speech_density_weight=0.50,
                laughter_sensitivity=1.35,
            )
        return cls(
            name=name,
            mode="solo",
            avg_shot_length=3.8,
            silence_tolerance=0.8,
            highlight_rms_threshold=0.95,
            speech_density_weight=0.65,
            laughter_sensitivity=1.20,
        )


@dataclass
class Marker:
    start_sec: float
    end_sec: float
    score: float = 0.0
    label: str = ""

    @property
    def duration(self) -> float:
        return max(0.0, self.end_sec - self.start_sec)


@dataclass
class SubtitleCue:
    start_sec: float
    end_sec: float
    text: str
    speaker: str = "메인"


@dataclass
class MediaInfo:
    path: str
    duration_sec: float
    fps: float
    width: int = 1920
    height: int = 1080


@dataclass
class JobOptions:
    video_path: str
    profile: Profile
    export_xml: bool = True
    export_fcpxml: bool = True
    export_srt: bool = True
    whisper_model: str = "small"
    language: str = "ko"


@dataclass
class JobResult:
    markers: list[Marker] = field(default_factory=list)
    cues: list[SubtitleCue] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    source_duration: float = 0.0
    timeline_duration: float = 0.0
