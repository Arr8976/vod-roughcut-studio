from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from xml.dom import minidom

from roughcut.ffmpeg_util import file_uri
from roughcut.models import Marker, MediaInfo


def _pretty(elem: ET.Element) -> str:
    raw = ET.tostring(elem, encoding="utf-8")
    parsed = minidom.parseString(raw)
    return parsed.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")


def timebase_for_fps(fps: float) -> tuple[int, str]:
    if abs(fps - 23.976) < 0.02 or abs(fps - 24) < 0.2:
        return 24, "TRUE" if fps < 24 else "FALSE"
    if abs(fps - 25) < 0.2:
        return 25, "FALSE"
    if abs(fps - 29.97) < 0.05 or abs(fps - 30) < 0.2:
        return 30, "TRUE" if fps < 30 else "FALSE"
    if abs(fps - 50) < 0.2:
        return 50, "FALSE"
    if abs(fps - 59.94) < 0.08:
        return 60, "TRUE"
    return 60, "FALSE"


def write_premiere_xml(
    markers: list[Marker],
    media: MediaInfo,
    output_path: str,
) -> str:
    fps = media.fps or 60.0
    timebase, ntsc = timebase_for_fps(fps)
    src = Path(media.path)
    vod_name = src.name
    uri = file_uri(media.path)
    total_src_frames = max(1, int(round(media.duration_sec * fps)))

    root = ET.Element("xmeml", version="4")
    project = ET.SubElement(root, "project")
    ET.SubElement(project, "name").text = f"Rough Cut - {src.stem}"
    children = ET.SubElement(project, "children")

    file_el = ET.SubElement(children, "file", id="vod-file-1")
    ET.SubElement(file_el, "name").text = vod_name
    ET.SubElement(file_el, "pathurl").text = uri
    rate = ET.SubElement(file_el, "rate")
    ET.SubElement(rate, "timebase").text = str(timebase)
    ET.SubElement(rate, "ntsc").text = ntsc
    ET.SubElement(file_el, "duration").text = str(total_src_frames)
    media_el = ET.SubElement(file_el, "media")

    video_el = ET.SubElement(media_el, "video")
    vsc = ET.SubElement(video_el, "samplecharacteristics")
    vr = ET.SubElement(vsc, "rate")
    ET.SubElement(vr, "timebase").text = str(timebase)
    ET.SubElement(vr, "ntsc").text = ntsc
    ET.SubElement(vsc, "width").text = str(media.width)
    ET.SubElement(vsc, "height").text = str(media.height)

    audio_el = ET.SubElement(media_el, "audio")
    asc = ET.SubElement(audio_el, "samplecharacteristics")
    ET.SubElement(asc, "depth").text = "16"
    ET.SubElement(asc, "samplerate").text = "48000"

    seq = ET.SubElement(children, "sequence", id="seq-rough")
    ET.SubElement(seq, "name").text = f"[Rough Cut] {src.stem}"
    seq_rate = ET.SubElement(seq, "rate")
    ET.SubElement(seq_rate, "timebase").text = str(timebase)
    ET.SubElement(seq_rate, "ntsc").text = ntsc
    seq_media = ET.SubElement(seq, "media")

    v = ET.SubElement(seq_media, "video")
    fmt = ET.SubElement(v, "format")
    fsc = ET.SubElement(fmt, "samplecharacteristics")
    fr = ET.SubElement(fsc, "rate")
    ET.SubElement(fr, "timebase").text = str(timebase)
    ET.SubElement(fr, "ntsc").text = ntsc
    ET.SubElement(fsc, "width").text = "1920"
    ET.SubElement(fsc, "height").text = "1080"
    v_track = ET.SubElement(v, "track")

    a = ET.SubElement(seq_media, "audio")
    a_track = ET.SubElement(a, "track")

    timeline = 0
    for i, marker in enumerate(markers, 1):
        in_f = int(round(marker.start_sec * fps))
        out_f = int(round(marker.end_sec * fps))
        dur_f = max(1, out_f - in_f)
        _clip(
            v_track,
            f"clip-v-{i}",
            f"Cut {i:02d}",
            timeline,
            dur_f,
            in_f,
            out_f,
            timebase,
            ntsc,
            total_src_frames,
        )
        _clip(
            a_track,
            f"clip-a-{i}",
            f"Cut {i:02d} A",
            timeline,
            dur_f,
            in_f,
            out_f,
            timebase,
            ntsc,
            total_src_frames,
        )
        timeline += dur_f

    ET.SubElement(seq, "duration").text = str(timeline)
    out = Path(output_path)
    out.write_text(_pretty(root), encoding="utf-8")
    return str(out)


def _clip(
    track: ET.Element,
    cid: str,
    name: str,
    start: int,
    dur: int,
    in_f: int,
    out_f: int,
    timebase: int,
    ntsc: str,
    file_duration: int,
) -> None:
    clip = ET.SubElement(track, "clipitem", id=cid)
    ET.SubElement(clip, "name").text = name
    ET.SubElement(clip, "duration").text = str(file_duration)
    rate = ET.SubElement(clip, "rate")
    ET.SubElement(rate, "timebase").text = str(timebase)
    ET.SubElement(rate, "ntsc").text = ntsc
    ET.SubElement(clip, "start").text = str(start)
    ET.SubElement(clip, "end").text = str(start + dur)
    ET.SubElement(clip, "in").text = str(in_f)
    ET.SubElement(clip, "out").text = str(out_f)
    ET.SubElement(clip, "file", id="vod-file-1")
