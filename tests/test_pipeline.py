from __future__ import annotations

import unittest

import numpy as np

from roughcut.audio import features_from_samples
from roughcut.cutter import build_markers
from roughcut.models import Marker, MediaInfo, Profile, SubtitleCue
from roughcut.subtitles import remap_to_sequence, srt_timestamp, write_srt
from roughcut.exporters.xml import write_premiere_xml
from roughcut.exporters.fcpxml import write_fcpxml


class CutterTests(unittest.TestCase):
    def test_silence_is_dropped(self) -> None:
        sr = 16_000
        speech = (np.random.RandomState(0).randn(sr * 6) * 0.2).astype(np.float32)
        silence = np.zeros(sr * 4, dtype=np.float32)
        speech2 = (np.random.RandomState(1).randn(sr * 5) * 0.2).astype(np.float32)
        samples = np.concatenate([speech, silence, speech2])
        feat = features_from_samples(samples)
        markers = build_markers(feat, Profile.preset("t", "solo"), duration_sec=len(samples) / sr)
        self.assertGreaterEqual(len(markers), 1)
        kept = sum(m.duration for m in markers)
        self.assertLess(kept, 14.5)

    def test_srt_remap_uses_sequence_time(self) -> None:
        markers = [Marker(10, 12), Marker(20, 21)]
        cues = [SubtitleCue(10.2, 11.5, "안녕"), SubtitleCue(20.1, 20.8, "테스트")]
        out = remap_to_sequence(markers, cues)
        self.assertEqual(len(out), 2)
        self.assertAlmostEqual(out[0].start_sec, 0.2, places=2)
        self.assertGreater(out[1].start_sec, 1.9)
        self.assertEqual(srt_timestamp(0), "00:00:00,000")

    def test_exporters_write_files(self) -> None:
        import tempfile
        from pathlib import Path

        markers = [Marker(1.0, 3.0, 1.2, "Cut 01"), Marker(8.0, 10.0, 0.8, "Cut 02")]
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "sample.mp4"
            video.write_bytes(b"not-a-real-video")
            media = MediaInfo(path=str(video), duration_sec=12.0, fps=60.0)
            xml_path = write_premiere_xml(markers, media, str(Path(tmp) / "sample.xml"))
            fcp_path = write_fcpxml(markers, media, str(Path(tmp) / "sample.fcpxml"))
            srt_path = write_srt(
                remap_to_sequence(markers, [SubtitleCue(1.1, 2.0, "hi")]),
                str(Path(tmp) / "sample_자막.srt"),
            )
            xml = Path(xml_path).read_text(encoding="utf-8")
            fcp = Path(fcp_path).read_text(encoding="utf-8")
            self.assertIn("xmeml", xml)
            self.assertIn("clipitem", xml)
            self.assertIn("fcpxml", fcp)
            self.assertIn("asset-clip", fcp)
            self.assertTrue(Path(srt_path).exists())


if __name__ == "__main__":
    unittest.main()
