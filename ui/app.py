from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Dict, List, Optional

import customtkinter as ctk

from audio.crowd_noise import CrowdNoiseManager
from audio.player import AudioPlayer
from audio.recorder import MicRecorder
from audio.tts_manager import TTSManager
from core.exam_engine import ExamEngine
from core.models import EngineState, ExamMode, ExamSet
from ui.editor_view import EditorView
from ui.exam_view import ExamView
from ui.home_view import HomeView
from ui.review_view import ReviewView


class ToeicSpeakingApp(ctk.CTk):
    """Main desktop application window managing navigation, audio devices, and exam lifecycle."""

    def __init__(self, project_root: Path, debug: bool = False) -> None:
        super().__init__()
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.project_root = Path(project_root)
        self.debug = debug
        self.exams_root = self.project_root / "exams"
        self.recordings_root = self.project_root / "recordings"
        self.cache_root = self.project_root / "cache"

        self.exams_root.mkdir(parents=True, exist_ok=True)
        self.recordings_root.mkdir(parents=True, exist_ok=True)
        self.cache_root.mkdir(parents=True, exist_ok=True)

        self.title("TOEIC Speaking Mock Test [DEBUG]" if self.debug else "TOEIC Speaking Mock Test")
        self.geometry("1120x740")
        self.minsize(960, 660)

        self.player = AudioPlayer(self.cache_root / "audio")
        self.tts_manager = TTSManager(self.cache_root / "tts")
        self.crowd_noise_manager = CrowdNoiseManager(self.cache_root / "crowd", self.tts_manager)
        self.recorder = MicRecorder(on_level=self._on_mic_level)

        self._current_view: Optional[tk.Frame] = None
        self._engine: Optional[ExamEngine] = None
        self._active_exam: Optional[ExamSet] = None

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.show_home()

    def _clear_view(self) -> None:
        if self._current_view is not None:
            self._current_view.destroy()
            self._current_view = None

    def _on_mic_level(self, level: float) -> None:
        view = self._current_view
        if isinstance(view, (HomeView, ExamView)):
            try:
                self.after(0, lambda v=view, lv=level: v.update_mic_level(lv))
            except Exception:
                pass

    def show_home(self) -> None:
        if self._engine is not None:
            self._engine.stop()
            self._engine = None
        self.player.stop()
        self.recorder.stop_monitor()
        self._clear_view()

        view = HomeView(
            self,
            exams_root=self.exams_root,
            recordings_root=self.recordings_root,
            tts_manager=self.tts_manager,
            player=self.player,
            recorder=self.recorder,
            crowd_noise_manager=self.crowd_noise_manager,
            on_start_exam=self.start_exam,
            on_open_editor=self.show_editor,
            on_open_review=lambda exam, sess: self.show_review(exam, sess, auto_merge=False),
        )
        view.pack(fill="both", expand=True)
        self._current_view = view

    def show_editor(self, exam_set: ExamSet) -> None:
        self._clear_view()
        view = EditorView(
            self,
            exam_set=exam_set,
            initial_volume=self.player.volume,
            on_volume_change=self.player.set_volume,
            on_back=self.show_home,
        )
        view.pack(fill="both", expand=True)
        self._current_view = view

    def start_exam(
        self,
        exam_set: ExamSet,
        mode: ExamMode,
        selected_parts: List[int],
        play_directions_tts: bool,
        crowd_noise_enabled: bool = False,
    ) -> None:
        self._active_exam = exam_set
        self._clear_view()

        exam_view = ExamView(
            self,
            mode=mode,
            initial_volume=self.player.volume,
            on_volume_change=self.player.set_volume,
            on_exit=self._confirm_exit_exam,
            on_toggle_pause=lambda: self._engine.toggle_pause() if self._engine else False,
            on_skip=lambda: self._engine.skip_step() if self._engine else None,
            debug=self.debug,
            initial_crowd_volume=self.player.crowd_volume if crowd_noise_enabled else None,
            on_crowd_volume_change=self.player.set_crowd_volume if crowd_noise_enabled else None,
        )
        exam_view.pack(fill="both", expand=True)
        self._current_view = exam_view

        def _on_state(state: EngineState) -> None:
            # Copy snapshot fields before scheduling on Tk main thread
            snap = EngineState(**state.__dict__)
            self.after(0, lambda s=snap: self._apply_exam_state(s))

        def _on_finished(session_dir: Path, recorded: Dict[int, Path]) -> None:
            self.after(0, lambda: self.show_review(exam_set, session_dir, auto_merge=True))

        self._engine = ExamEngine(
            exam_set=exam_set,
            recordings_root=self.recordings_root,
            tts_manager=self.tts_manager,
            player=self.player,
            recorder=self.recorder,
            on_state_change=_on_state,
            on_finished=_on_finished,
            mode=mode,
            selected_parts=selected_parts,
            play_directions_tts=play_directions_tts,
            debug=self.debug,
            crowd_noise_enabled=crowd_noise_enabled,
            crowd_noise_manager=self.crowd_noise_manager,
        )
        self._engine.start()

    def _apply_exam_state(self, state: EngineState) -> None:
        if isinstance(self._current_view, ExamView):
            self._current_view.apply_state(state)

    def _confirm_exit_exam(self) -> None:
        if messagebox.askyesno("시험 종료", "진행 중인 시험을 종료하고 홈으로 돌아가시겠습니까?"):
            self.show_home()

    def show_review(self, exam_set: ExamSet, session_dir: Path, auto_merge: bool = True) -> None:
        if self._engine is not None:
            self._engine.stop()
            self._engine = None
        self.player.stop()
        self._clear_view()

        view = ReviewView(
            self,
            exam_set=exam_set,
            session_dir=session_dir,
            tts_manager=self.tts_manager,
            player=self.player,
            on_back=self.show_home,
            auto_merge=auto_merge,
        )
        view.pack(fill="both", expand=True)
        self._current_view = view

    def _on_close(self) -> None:
        if self._engine is not None:
            self._engine.stop()
        self.recorder.stop_monitor()
        self.player.close()
        self.destroy()
