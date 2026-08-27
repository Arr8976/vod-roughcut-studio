from __future__ import annotations

import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from xml.dom import minidom

from roughcut.ffmpeg_util import file_uri
from roughcut.models import Marker, MediaInfo


def _pretty(elem: ET.Element) -> str:
    raw = ET.tostring(elem, encoding="utf-8")
    return minidom.parseString(raw).toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")


def _frames(sec: float, fps: float) -> int:
    return max(0, int(round(sec * fps)))


def _fcpx_time(frames: int, fps: float) -> str:
    # integer frame duration as rational seconds
    frac = Fraction(frames, int(round(fps))) if abs(fps - round(fps)) < 0.01 else Fraction(frames / fps).limit_denominator(100_000)
    if frac.denominator == 1:
        return f"{frac.numerator}s"
    return f"{frac.numerator}/{frac.denominator}s"


def write_fcpxml(
    markers: list[Marker],
    media: MediaInfo,
    output_path: str,
) -> str:
    fps = media.fps or 60.0
    fps_i = int(round(fps))
    frame_dur = f"1/{fps_i}s"
    src = Path(media.path)
    uri = file_uri(media.path)
    src_frames = max(1, _frames(media.duration_sec, fps))

    root = ET.Element("fcpxml", version="1.9")
    resources = ET.SubElement(root, "resources")
    ET.SubElement(
        resources,
        "format",
        id="r1",
        name=f"FFVideoFormat1080p{fps_i}",
        frameDuration=frame_dur,
        width="1920",
        height="1080",
        colorSpace="1-1-1 (Rec. 709)",
    )
    asset = ET.SubElement(
        resources,
        "asset",
        id="r2",
        name=src.name,
        start="0s",
        duration=_fcpx_time(src_frames, fps),
        hasVideo="1",
        hasAudio="1",
        format="r1",
        audioSources="1",
        audioChannels="2",
        audioRate="48000",
    )
    ET.SubElement(asset, "media-rep", kind="original-media", src=uri)

    library = ET.SubElement(root, "library")
    event = ET.SubElement(library, "event", name="Rough Cut")
    project = ET.SubElement(event, "project", name=f"[Rough Cut] {src.stem}")
    sequence = ET.SubElement(
        project,
        "sequence",
        format="r1",
        tcStart="0s",
        tcFormat="NDF",
        audioLayout="stereo",
        audioRate="48k",
    )
    spine = ET.SubElement(sequence, "spine")
    offset = 0
    for i, marker in enumerate(markers, 1):
        in_f = _frames(marker.start_sec, fps)
        dur_f = max(1, _frames(marker.end_sec, fps) - in_f)
        ET.SubElement(
            spine,
            "asset-clip",
            ref="r2",
            name=f"Cut {i:02d}",
            offset=_fcpx_time(offset, fps),
            start=_fcpx_time(in_f, fps),
            duration=_fcpx_time(dur_f, fps),
            audioRole="dialogue",
        )
        offset += dur_f

    out = Path(output_path)
    xml = _pretty(root)
    if xml.startswith("<?xml"):
        body = xml.split("\n", 1)[1]
        xml = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n' + body
    out.write_text(xml, encoding="utf-8")
    return str(out)
