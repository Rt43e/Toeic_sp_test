from __future__ import annotations

import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from core.models import (
    PART4_READING_SECONDS,
    PART_INFOS,
    QUESTION_SPECS,
    EngineState,
    ExamMode,
    ExamSet,
    StepPhase,
)


class ExamEngine:
    """Runs the official TOEIC Speaking exam flow on a background worker thread."""

    def __init__(
        self,
        exam_set: ExamSet,
        recordings_root: Path,
        tts_manager,
        player,
        recorder,
        on_state_change: Callable[[EngineState], None],
        on_finished: Callable[[Path, Dict[int, Path]], None],
        mode: ExamMode = ExamMode.REAL,
        selected_parts: Sequence[int] = (1, 2, 3, 4, 5),
        play_directions_tts: bool = True,
        play_cue_tts: bool = True,
        time_scale: float = 1.0,
        debug: bool = False,
        crowd_noise_enabled: bool = False,
        crowd_noise_manager=None,
    ) -> None:
        self.exam_set = exam_set
        self.recordings_root = Path(recordings_root)
        self.tts_manager = tts_manager
        self.player = player
        self.recorder = recorder
        self.on_state_change = on_state_change
        self.on_finished = on_finished
        self.mode = mode
        self.selected_parts = sorted(set(p for p in selected_parts if p in PART_INFOS))
        self.play_directions_tts = play_directions_tts
        self.play_cue_tts = play_cue_tts
        self.time_scale = max(0.001, float(time_scale))
        self.debug = debug
        self.crowd_noise_enabled = crowd_noise_enabled
        self.crowd_noise_manager = crowd_noise_manager

        self._stop_event = threading.Event()
        self._skip_event = threading.Event()
        self._pause_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self.session_dir: Optional[Path] = None
        self.recorded_files: Dict[int, Path] = {}
        self.state = EngineState()

    def start(self) -> None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_title = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in self.exam_set.folder_path.name)
        self.session_dir = self.recordings_root / f"{timestamp}_{safe_title}"
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.recorded_files = {}

        self._stop_event.clear()
        self._skip_event.clear()
        self._pause_event.clear()

        if self.crowd_noise_enabled and self.crowd_noise_manager is not None:
            p1_texts = [
                self.exam_set.questions[q].text.strip()
                for q in (1, 2)
                if q in self.exam_set.questions and self.exam_set.questions[q].text.strip()
            ]
            self.crowd_noise_manager.prefetch_parts_async(list(self.selected_parts), part1_texts=p1_texts)

        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._skip_event.set()
        self._pause_event.clear()
        try:
            self.player.stop()
        except Exception:
            pass
        try:
            if self.recorder.is_recording:
                self.recorder.stop_recording()
        except Exception:
            pass

    def toggle_pause(self) -> bool:
        if self.mode != ExamMode.PRACTICE and not self.debug:
            return False
        if self._pause_event.is_set():
            self._pause_event.clear()
            self.state.is_paused = False
        else:
            self._pause_event.set()
            self.state.is_paused = True
        self._emit()
        return self.state.is_paused

    def skip_step(self) -> None:
        if self.mode != ExamMode.PRACTICE and not self.debug:
            return
        self._skip_event.set()
        try:
            self.player.stop()
        except Exception:
            pass

    def _emit(self) -> None:
        try:
            self.on_state_change(self.state)
        except Exception:
            pass

    def _wait_if_paused(self) -> bool:
        while self._pause_event.is_set() and not self._stop_event.is_set():
            time.sleep(0.05)
        return self._stop_event.is_set()

    def _sleep_interruptible(self, seconds: float) -> bool:
        """Sleep for `seconds * time_scale`, returning True if stopped or skipped."""
        end_at = time.monotonic() + (seconds * self.time_scale)
        while time.monotonic() < end_at:
            if self._stop_event.is_set() or self._skip_event.is_set():
                return True
            if self._pause_event.is_set():
                pause_start = time.monotonic()
                while self._pause_event.is_set() and not self._stop_event.is_set():
                    time.sleep(0.05)
                end_at += time.monotonic() - pause_start
            time.sleep(0.03)
        return self._stop_event.is_set() or self._skip_event.is_set()

    def _play_tts_blocking(self, text: str, voice: Optional[str] = None) -> bool:
        """Synthesize & play text, returning True if stopped or skipped."""
        if not text.strip() or self._stop_event.is_set() or self._skip_event.is_set():
            return self._stop_event.is_set() or self._skip_event.is_set()
        audio_path = self.tts_manager.synthesize(text, voice=voice)
        if not audio_path:
            return self._sleep_interruptible(1.2)
        self.player.play_file(audio_path)
        while self.player.is_playing():
            if self._stop_event.is_set() or self._skip_event.is_set():
                self.player.stop()
                return True
            if self._pause_event.is_set():
                self.player.pause()
                while self._pause_event.is_set() and not self._stop_event.is_set():
                    time.sleep(0.05)
                if not self._stop_event.is_set():
                    self.player.unpause()
            time.sleep(0.04)
        return self._stop_event.is_set() or self._skip_event.is_set()

    def _countdown(
        self,
        seconds: int,
        label: str,
        recording_path: Optional[Path] = None,
        crowd_part_num: Optional[int] = None,
        crowd_question_text: str = "",
    ) -> None:
        self.state.timer_label = label
        self.state.total_seconds = float(seconds)
        self.state.remaining_seconds = float(seconds)
        self.state.is_recording = recording_path is not None
        self._emit()

        if recording_path is not None:
            self.recorder.start_recording(recording_path)

        # Start crowd noise NON-BLOCKING so the timer ALWAYS ticks down immediately!
        crowd_cancel = threading.Event()
        crowd_active = False
        if (
            crowd_part_num is not None
            and self.crowd_noise_enabled
            and self.crowd_noise_manager is not None
        ):
            instant_wav = self.crowd_noise_manager.get_existing_crowd_audio(
                crowd_part_num,
                question_text=crowd_question_text,
            )
            if instant_wav:
                crowd_active = self.player.start_crowd_noise(instant_wav)
            else:
                # Build in background and fade in as soon as ready (never freezing timer!)
                def _start_when_ready() -> None:
                    wav = self.crowd_noise_manager.get_crowd_audio(
                        crowd_part_num,
                        question_text=crowd_question_text,
                    )
                    if wav and not crowd_cancel.is_set() and not self._stop_event.is_set():
                        self.player.start_crowd_noise(wav)

                threading.Thread(target=_start_when_ready, daemon=True).start()
                crowd_active = True

        remaining = float(seconds)
        last_tick = time.monotonic()
        try:
            while remaining > 0:
                if self._stop_event.is_set() or self._skip_event.is_set():
                    break
                if self._pause_event.is_set():
                    if crowd_active:
                        self.player.pause_crowd_noise()
                    while self._pause_event.is_set() and not self._stop_event.is_set():
                        time.sleep(0.05)
                    if crowd_active and not self._stop_event.is_set():
                        self.player.unpause_crowd_noise()
                    last_tick = time.monotonic()
                    continue
                now = time.monotonic()
                dt = (now - last_tick) / self.time_scale
                last_tick = now
                remaining = max(0.0, remaining - dt)
                self.state.remaining_seconds = remaining
                self._emit()
                time.sleep(0.05)
        finally:
            crowd_cancel.set()
            if crowd_active:
                self.player.stop_crowd_noise()
            if recording_path is not None:
                saved = self.recorder.stop_recording()
                self.state.is_recording = False
                if saved and saved.exists() and self.state.q_num is not None:
                    self.recorded_files[self.state.q_num] = saved
                self._emit()

    def _run(self) -> None:
        try:
            for part_num in self.selected_parts:
                if self._stop_event.is_set():
                    break
                self._run_part(part_num)

            if not self._stop_event.is_set():
                self.state = EngineState(
                    phase=StepPhase.FINISHED,
                    header_text="Test Complete",
                    status_note="시험이 완료되었습니다.",
                )
                self._emit()
                if self.session_dir is not None:
                    self.on_finished(self.session_dir, dict(self.recorded_files))
        except Exception as exc:
            self.state.status_note = f"오류 발생: {exc}"
            self._emit()

    def _run_part(self, part_num: int) -> None:
        part_info = PART_INFOS[part_num]

        # 1. Directions Screen (Cream ETS background)
        self._skip_event.clear()
        self.state = EngineState(
            phase=StepPhase.DIRECTIONS,
            part_num=part_num,
            q_num=None,
            header_text="",
            directions_title=part_info.header_title,
            directions_body=part_info.directions,
            status_note=f"{part_info.korean_name} 안내를 듣고 있습니다...",
        )
        self._emit()
        if self.play_directions_tts:
            self._play_tts_blocking(f"{part_info.header_title}. Directions. {part_info.directions}")
            self._sleep_interruptible(0.8)
        else:
            self._sleep_interruptible(2.0)

        if self._stop_event.is_set():
            return

        # 2. Part 3 Scenario Intro
        if part_num == 3 and self.exam_set.part3_intro.strip():
            self._skip_event.clear()
            self.state = EngineState(
                phase=StepPhase.PART3_INTRO,
                part_num=3,
                q_num=None,
                header_text="Questions 5-7 of 11",
                main_text=self.exam_set.part3_intro.strip(),
                status_note="Part 3 상황 설명을 듣고 있습니다...",
            )
            self._emit()
            self._play_tts_blocking(self.exam_set.part3_intro.strip())
            self._sleep_interruptible(0.6)

        if self._stop_event.is_set():
            return

        # 3. Part 4 Document Reading Time (45s separate before Q8)
        if part_num == 4:
            self._skip_event.clear()
            p4_img = self.exam_set.get_part4_image_path()
            p4_txt = self.exam_set.part4_info_text.strip()
            self.state = EngineState(
                phase=StepPhase.DOC_READING,
                part_num=4,
                q_num=None,
                header_text="Questions 8-10 of 11",
                main_text=p4_txt,
                image_path=p4_img,
                timer_label="READING TIME",
                remaining_seconds=float(PART4_READING_SECONDS),
                total_seconds=float(PART4_READING_SECONDS),
                status_note="45초 동안 제공된 자료를 분석하세요.",
            )
            self._emit()
            if self.play_cue_tts:
                self._play_tts_blocking("Begin reading the information now.")
            self.player.play_beep("start")
            self._countdown(PART4_READING_SECONDS, "READING TIME")
            if not self._stop_event.is_set():
                self.player.play_beep("end")
                self._sleep_interruptible(0.5)

        # 4. Run each question in the part
        for q_num in part_info.question_numbers:
            if self._stop_event.is_set():
                break
            self._run_question(q_num)

    def _run_question(self, q_num: int) -> None:
        spec = QUESTION_SPECS[q_num]
        qc = self.exam_set.questions.get(q_num)
        q_text = qc.text.strip() if qc else ""

        # Determine screen content by part
        main_text = ""
        sub_text = ""
        image_path: Optional[Path] = None
        hidden_q_text = ""

        if spec.part == 1:
            main_text = q_text
        elif spec.part == 2:
            image_path = self.exam_set.get_question_image_path(q_num)
        elif spec.part == 3:
            sub_text = self.exam_set.part3_intro.strip()
            main_text = f"Question {q_num}: {q_text}" if q_text else f"Question {q_num}"
        elif spec.part == 4:
            # Document stays on screen; question is AUDIO ONLY
            image_path = self.exam_set.get_part4_image_path()
            main_text = self.exam_set.part4_info_text.strip()
            hidden_q_text = q_text
        elif spec.part == 5:
            main_text = q_text

        header_text = f"Question {q_num} of 11"

        # Phase A: Question TTS playback (Q5~Q11)
        if spec.tts_plays > 0 and q_text:
            self._skip_event.clear()
            for play_idx in range(1, spec.tts_plays + 1):
                if self._stop_event.is_set() or self._skip_event.is_set():
                    break
                repeat_note = (
                    f"질문을 듣고 있습니다... ({play_idx}/{spec.tts_plays}회)"
                    if spec.tts_plays > 1
                    else "질문을 듣고 있습니다..."
                )
                self.state = EngineState(
                    phase=StepPhase.TTS_PLAYING,
                    part_num=spec.part,
                    q_num=q_num,
                    header_text=header_text,
                    main_text=main_text,
                    sub_text=sub_text,
                    image_path=image_path,
                    timer_label="LISTEN",
                    remaining_seconds=0.0,
                    total_seconds=0.0,
                    status_note=repeat_note,
                    hidden_question_text=hidden_q_text,
                    tts_repeat_index=play_idx,
                    tts_repeat_total=spec.tts_plays,
                )
                self._emit()
                self._play_tts_blocking(q_text)
                if play_idx < spec.tts_plays and not self._stop_event.is_set() and not self._skip_event.is_set():
                    self._sleep_interruptible(1.0)

        if self._stop_event.is_set():
            return

        # Phase B: Preparation Time
        self._skip_event.clear()
        self.state = EngineState(
            phase=StepPhase.PREPARE,
            part_num=spec.part,
            q_num=q_num,
            header_text=header_text,
            main_text=main_text,
            sub_text=sub_text,
            image_path=image_path,
            timer_label="PREPARATION TIME",
            remaining_seconds=float(spec.prep_seconds),
            total_seconds=float(spec.prep_seconds),
            status_note=f"준비 시간 ({spec.prep_seconds}초)",
            hidden_question_text=hidden_q_text,
        )
        self._emit()
        if self.play_cue_tts and spec.prep_seconds >= 10:
            self._play_tts_blocking("Begin preparing now.")
        self.player.play_beep("start")
        self._countdown(spec.prep_seconds, "PREPARATION TIME")

        if self._stop_event.is_set():
            return

        # Phase C: Response Time (Auto Mic Recording)
        self._skip_event.clear()
        rec_path = (self.session_dir / f"Q{q_num:02d}.wav") if self.session_dir else None
        self.state = EngineState(
            phase=StepPhase.RESPOND,
            part_num=spec.part,
            q_num=q_num,
            header_text=header_text,
            main_text=main_text,
            sub_text=sub_text,
            image_path=image_path,
            timer_label="RESPONSE TIME",
            remaining_seconds=float(spec.response_seconds),
            total_seconds=float(spec.response_seconds),
            is_recording=True,
            status_note=f"녹음 중... ({spec.response_seconds}초)",
            hidden_question_text=hidden_q_text,
        )
        self._emit()
        if self.play_cue_tts and spec.prep_seconds >= 10:
            self._play_tts_blocking("Begin speaking now.")
        self.player.play_beep("start")
        self._countdown(
            spec.response_seconds,
            "RESPONSE TIME",
            recording_path=rec_path,
            crowd_part_num=spec.part,
            crowd_question_text=q_text if spec.part == 1 else "",
        )

        if not self._stop_event.is_set():
            self.player.play_beep("end")
            self._skip_event.clear()
            self.state = EngineState(
                phase=StepPhase.STOP_TALKING,
                part_num=spec.part,
                q_num=q_num,
                header_text=header_text,
                main_text=main_text,
                sub_text=sub_text,
                image_path=image_path,
                is_recording=False,
                hidden_question_text=hidden_q_text,
            )
            self._emit()
            self._sleep_interruptible(2.2)
