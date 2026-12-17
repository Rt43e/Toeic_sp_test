from __future__ import annotations

import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from typing import Optional

import numpy as np

from audio.ai_merger import merge_recordings_for_ai
from audio.crowd_noise import CrowdNoiseManager
from core.exam_loader import export_template, load_exam_set
from core.scoring import MAX_RAW_SCORE, calculate_scores, raw_to_scaled


class DummyWavTTS:
    """Offline mock TTS that writes short valid WAV files to test audio merging cleanly."""

    def __init__(self, tmp_dir: Path) -> None:
        self.tmp_dir = tmp_dir
        self.counter = 0
        self.calls: list[tuple[str, Optional[str]]] = []

    def synthesize(self, text: str, voice: Optional[str] = None) -> Optional[Path]:
        self.calls.append((text, voice))
        self.counter += 1
        out = self.tmp_dir / f"tts_{self.counter}.wav"
        samples = (np.sin(np.linspace(0, 20, 1600)) * 8000).astype(np.int16)
        with wave.open(str(out), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(samples.tobytes())
        return out


class TestScoringAndMerger(unittest.TestCase):
    def test_raw_to_scaled_boundaries(self) -> None:
        self.assertEqual(MAX_RAW_SCORE, 35)
        self.assertEqual(raw_to_scaled(0).scaled_score, 0)
        self.assertEqual(raw_to_scaled(35).scaled_score, 200)
        self.assertEqual(raw_to_scaled(35).toeic_level_code, "AH")

        full_scores = {q: (5 if q == 11 else 3) for q in range(1, 12)}
        self.assertEqual(calculate_scores(full_scores).scaled_score, 200)

    def test_merge_recordings_for_ai(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        try:
            exam_dir = tmp / "exam"
            export_template(exam_dir, title="Merge Test")
            (exam_dir / "q3.jpg").write_bytes(b"\xff\xd8\xff\xe0dummyjpg")
            (exam_dir / "q4.jpg").write_bytes(b"\xff\xd8\xff\xe0dummyjpg")
            exam = load_exam_set(exam_dir)

            sess_dir = tmp / "session"
            sess_dir.mkdir()
            recorded = {}
            for q in (1, 3, 11):
                p = sess_dir / f"Q{q:02d}.wav"
                samples = (np.sin(np.linspace(0, 40, 3200)) * 12000).astype(np.int16)
                with wave.open(str(p), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(16000)
                    wf.writeframes(samples.tobytes())
                recorded[q] = p

            tts = DummyWavTTS(tmp / "tts_cache")
            (tmp / "tts_cache").mkdir()
            out_wav = merge_recordings_for_ai(exam, recorded, sess_dir, tts)

            self.assertTrue(out_wav.exists())
            self.assertTrue((sess_dir / "ai_grading_script.txt").exists())
            pack_dir = sess_dir / "ai_upload_pack"
            self.assertTrue((pack_dir / "full_exam_for_ai.wav").exists())
            self.assertTrue((pack_dir / "Q03_photo.jpg").exists())
            self.assertTrue((pack_dir / "Q04_photo.jpg").exists())
            script_text = (sess_dir / "ai_grading_script.txt").read_text(encoding="utf-8")
            self.assertIn("Q03_photo.jpg", script_text)

            with wave.open(str(out_wav), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getframerate(), 16000)
                self.assertGreater(wf.getnframes(), 16000)

            # Verify Korean intro narration was synthesized for Q1, Q3, Q11
            ko_texts = [t for t, v in tts.calls if v and v.startswith("ko-")]
            self.assertTrue(any("큐 1" in t for t in ko_texts))
            self.assertTrue(any("큐 3" in t for t in ko_texts))
            self.assertTrue(any("큐 11" in t for t in ko_texts))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_crowd_noise_mixing_and_caching(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        try:
            tts = DummyWavTTS(tmp / "tts_cache")
            (tmp / "tts_cache").mkdir()
            mgr = CrowdNoiseManager(tmp / "crowd", tts)
            wav_path = mgr.get_crowd_audio(2, duration_seconds=65.0)
            self.assertIsNotNone(wav_path)
            assert wav_path is not None
            self.assertTrue(wav_path.exists())
            with wave.open(str(wav_path), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getframerate(), 16000)
                # Full 65-second continuous track (no short 10s loop!)
                self.assertEqual(wf.getnframes(), 65 * 16000)
            # Part 1 dynamic same-passage chorus works and fills duration
            dyn_wav = mgr.get_crowd_audio(1, question_text="Welcome to the museum tour.", duration_seconds=50.0)
            self.assertIsNotNone(dyn_wav)
            assert dyn_wav is not None
            self.assertTrue(dyn_wav.name.startswith("p1_dyn_"))
            with wave.open(str(dyn_wav), "rb") as wf:
                self.assertEqual(wf.getnframes(), 50 * 16000)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
