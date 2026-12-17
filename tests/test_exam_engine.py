from __future__ import annotations

import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from core.exam_engine import ExamEngine
from core.exam_loader import export_template, load_exam_set
from core.models import EngineState, ExamMode, PART4_READING_SECONDS, QUESTION_SPECS, StepPhase


class FakeTTS:
    def __init__(self) -> None:
        self.calls: List[str] = []

    def synthesize(self, text: str, voice: Optional[str] = None) -> Optional[Path]:
        self.calls.append(text)
        return None


class FakePlayer:
    def __init__(self) -> None:
        self.beeps: List[str] = []

    def play_beep(self, kind: str = "start") -> None:
        self.beeps.append(kind)

    def play_file(self, path: Path) -> bool:
        return True

    def is_playing(self) -> bool:
        return False

    def pause(self) -> None:
        pass

    def unpause(self) -> None:
        pass

    def stop(self) -> None:
        pass


class FakeRecorder:
    def __init__(self) -> None:
        self.is_recording = False
        self._path: Optional[Path] = None

    def start_recording(self, output_path: Path) -> bool:
        self.is_recording = True
        self._path = Path(output_path)
        return True

    def stop_recording(self) -> Optional[Path]:
        self.is_recording = False
        if self._path is None:
            return None
        self._path.parent.mkdir(parents=True, exist_ok=True)
        samples = np.zeros(1600, dtype=np.int16)
        with wave.open(str(self._path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(samples.tobytes())
        return self._path


class TestExamEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.exam_folder = self.tmp / "exam"
        export_template(self.exam_folder, title="Engine Test")
        self.exam_set = load_exam_set(self.exam_folder)
        self.rec_root = self.tmp / "recordings"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_full_11_question_flow_and_part4_rules(self) -> None:
        tts = FakeTTS()
        player = FakePlayer()
        recorder = FakeRecorder()
        transitions: List[Tuple[StepPhase, Optional[int], str, float]] = []
        finished_result: Dict[str, object] = {}

        def on_state(s: EngineState) -> None:
            entry = (s.phase, s.q_num, s.timer_label, s.total_seconds)
            if not transitions or transitions[-1] != entry:
                transitions.append(entry)

        def on_finished(sess_dir: Path, recorded: Dict[int, Path]) -> None:
            finished_result["dir"] = sess_dir
            finished_result["recorded"] = recorded

        engine = ExamEngine(
            exam_set=self.exam_set,
            recordings_root=self.rec_root,
            tts_manager=tts,
            player=player,
            recorder=recorder,
            on_state_change=on_state,
            on_finished=on_finished,
            mode=ExamMode.REAL,
            selected_parts=(1, 2, 3, 4, 5),
            play_directions_tts=False,
            play_cue_tts=False,
            time_scale=0.001,
        )
        engine.start()
        assert engine._thread is not None
        engine._thread.join(timeout=15)

        # Verify all 11 questions recorded
        recorded = finished_result.get("recorded")
        self.assertIsInstance(recorded, dict)
        self.assertEqual(sorted(recorded.keys()), list(range(1, 12)))

        # Verify Part 4 45s DOC_READING occurred before Q8
        doc_read_idx = next(
            i for i, t in enumerate(transitions)
            if t[0] == StepPhase.DOC_READING and t[3] == float(PART4_READING_SECONDS)
        )
        q8_idx = next(i for i, t in enumerate(transitions) if t[1] == 8)
        self.assertLess(doc_read_idx, q8_idx)

        # Verify Q10 TTS was called TWICE
        q10_text = self.exam_set.questions[10].text.strip()
        self.assertEqual(tts.calls.count(q10_text), 2)

        # Verify Q8 & Q9 TTS called ONCE
        q8_text = self.exam_set.questions[8].text.strip()
        q9_text = self.exam_set.questions[9].text.strip()
        self.assertEqual(tts.calls.count(q8_text), 1)
        self.assertEqual(tts.calls.count(q9_text), 1)

        # Verify exact prep & response durations for every question
        for q_num, spec in QUESTION_SPECS.items():
            prep_matches = [t for t in transitions if t[0] == StepPhase.PREPARE and t[1] == q_num]
            resp_matches = [t for t in transitions if t[0] == StepPhase.RESPOND and t[1] == q_num]
            self.assertEqual(prep_matches[0][3], float(spec.prep_seconds))
            self.assertEqual(resp_matches[0][3], float(spec.response_seconds))


if __name__ == "__main__":
    unittest.main()
