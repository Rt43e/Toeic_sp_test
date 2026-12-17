from __future__ import annotations

import tkinter as tk
from pathlib import Path
from typing import Callable, Optional

import customtkinter as ctk
from PIL import Image, ImageTk

from core.models import EngineState, ExamMode, StepPhase
from ui.ets_widgets import (
    ETS_CREAM_BG,
    ETS_TEXT_DARK,
    ETS_WHITE_BG,
    ETSHeaderBar,
    ETSTimerBox,
)


class ExamView(tk.Frame):
    """ETS-authentic TOEIC Speaking exam screen matching the user's reference screenshots."""

    def __init__(
        self,
        master,
        mode: ExamMode,
        initial_volume: float,
        on_volume_change: Callable[[float], None],
        on_exit: Callable[[], None],
        on_toggle_pause: Callable[[], bool],
        on_skip: Callable[[], None],
        debug: bool = False,
        initial_crowd_volume: Optional[float] = None,
        on_crowd_volume_change: Optional[Callable[[float], None]] = None,
    ) -> None:
        super().__init__(master, bg=ETS_WHITE_BG)
        self.mode = mode
        self.debug = debug
        self._on_exit = on_exit
        self._on_toggle_pause = on_toggle_pause
        self._on_skip = on_skip
        self._current_image_path: Optional[Path] = None
        self._photo_ref: Optional[ImageTk.PhotoImage] = None
        self._show_p4_caption = False
        self._last_state: Optional[EngineState] = None

        # Top ETS gradient header
        self.header = ETSHeaderBar(
            self,
            title="",
            initial_volume=initial_volume,
            on_volume_change=on_volume_change,
            initial_crowd_volume=initial_crowd_volume,
            on_crowd_volume_change=on_crowd_volume_change,
            left_button_text="← 종료",
            on_left_click=self._on_exit,
        )
        self.header.pack(fill="x", side="top")

        # Main body container (switches between cream Directions & white Question screen)
        self.body = tk.Frame(self, bg=ETS_WHITE_BG)
        self.body.pack(fill="both", expand=True)

        # --- 1) Directions Screen (Cream #FBF2D5) ---
        self.directions_frame = tk.Frame(self.body, bg=ETS_CREAM_BG)
        self.dir_inner = tk.Frame(self.directions_frame, bg=ETS_CREAM_BG)
        self.dir_inner.place(relx=0.5, rely=0.45, anchor="center")

        self.dir_title_lbl = tk.Label(
            self.dir_inner,
            text="",
            bg=ETS_CREAM_BG,
            fg=ETS_TEXT_DARK,
            font=("Segoe UI", 22, "bold"),
            justify="center",
        )
        self.dir_title_lbl.pack(pady=(0, 32))

        self.dir_text_widget = tk.Text(
            self.dir_inner,
            bg=ETS_CREAM_BG,
            fg=ETS_TEXT_DARK,
            font=("Segoe UI", 16),
            wrap="word",
            bd=0,
            highlightthickness=0,
            width=66,
            height=6,
            spacing2=8,
            cursor="arrow",
        )
        self.dir_text_widget.tag_configure("bold", font=("Segoe UI", 16, "bold"))
        self.dir_text_widget.pack()

        # --- 2) Question Screen (Pure White #FFFFFF) ---
        self.question_frame = tk.Frame(self.body, bg=ETS_WHITE_BG)

        # Top subtle pause banner (hidden during normal exam flow for clean ETS look)
        self.status_banner = tk.Label(
            self.question_frame,
            text="",
            bg=ETS_WHITE_BG,
            fg="#374151",
            font=("Malgun Gothic", 11, "bold"),
        )

        # Center content area (passage / image / Part 4 info)
        self.content_area = tk.Frame(self.question_frame, bg=ETS_WHITE_BG)
        self.content_area.pack(fill="both", expand=True, padx=64, pady=(8, 8))

        self.sub_text_lbl = tk.Label(
            self.content_area,
            text="",
            bg=ETS_WHITE_BG,
            fg="#4B5563",
            font=("Segoe UI", 13, "italic"),
            wraplength=840,
            justify="left",
        )

        self.image_lbl = tk.Label(self.content_area, bg=ETS_WHITE_BG)

        self.main_text_lbl = tk.Label(
            self.content_area,
            text="",
            bg=ETS_WHITE_BG,
            fg=ETS_TEXT_DARK,
            font=("Segoe UI", 17),
            wraplength=860,
            justify="left",
        )

        self.p4_caption_lbl = tk.Label(
            self.content_area,
            text="",
            bg="#F3F4F6",
            fg="#1F2937",
            font=("Segoe UI", 12),
            wraplength=820,
            justify="left",
            padx=14,
            pady=8,
        )

        # Bottom ETS Timer Box + live mic bar
        self.bottom_timer_area = tk.Frame(self.question_frame, bg=ETS_WHITE_BG)
        self.bottom_timer_area.pack(side="bottom", pady=(6, 26))

        self.timer_box = ETSTimerBox(self.bottom_timer_area)
        self.timer_box.pack()

        # Live recording indicator + mic level bar (visible during RESPONSE TIME)
        self.rec_row = tk.Frame(self.bottom_timer_area, bg=ETS_WHITE_BG)
        self.rec_dot_lbl = tk.Label(
            self.rec_row,
            text="● REC",
            bg=ETS_WHITE_BG,
            fg="#DC2626",
            font=("Segoe UI", 10, "bold"),
        )
        self.rec_dot_lbl.pack(side="left", padx=(0, 8))

        self.mic_meter = ctk.CTkProgressBar(
            self.rec_row,
            width=155,
            height=8,
            progress_color="#DC2626",
            fg_color="#E5E7EB",
        )
        self.mic_meter.set(0.0)
        self.mic_meter.pack(side="left")

        # Iconic ETS "Stop Talking" centered overlay modal (shown after RESPONSE TIME ends)
        self.stop_talking_overlay = tk.Frame(
            self.question_frame,
            bg="#23478C",
            bd=0,
            highlightthickness=0,
        )
        tk.Label(
            self.stop_talking_overlay,
            text="Stop Talking",
            bg="#23478C",
            fg="#FFFFFF",
            font=("Segoe UI", 16, "normal"),
            pady=12,
        ).pack(fill="x")

        stop_inner = tk.Frame(
            self.stop_talking_overlay,
            bg="#DCE2EC",
            bd=2,
            relief="ridge",
            padx=34,
            pady=24,
        )
        stop_inner.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        tk.Label(
            stop_inner,
            text=(
                "Your response time has ended. Stop speaking now.\n\n"
                "You will automatically proceed to the next question after\n"
                "Your response has been saved.\n\n"
                "This may take several seconds."
            ),
            bg="#DCE2EC",
            fg="#111111",
            font=("Segoe UI", 11, "bold"),
            justify="center",
        ).pack()

        # Practice / Debug utility footer bar
        self.practice_bar = tk.Frame(self, bg="#F3F4F6", height=44, bd=0)
        if self.mode == ExamMode.PRACTICE or self.debug:
            self.practice_bar.pack(fill="x", side="bottom")
            self.practice_bar.pack_propagate(False)

            bar_label = "🛠 디버그 모드:" if (self.debug and self.mode != ExamMode.PRACTICE) else "연습 모드 컨트롤:"
            tk.Label(
                self.practice_bar,
                text=bar_label,
                bg="#F3F4F6",
                fg="#374151",
                font=("Malgun Gothic", 10, "bold"),
            ).pack(side="left", padx=(16, 10))

            if self.mode == ExamMode.PRACTICE or self.debug:
                self.pause_btn = ctk.CTkButton(
                    self.practice_bar,
                    text="⏸ 일시정지",
                    width=110,
                    height=30,
                    fg_color="#374151",
                    hover_color="#1F2937",
                    command=self._handle_pause,
                )
                self.pause_btn.pack(side="left", padx=6, pady=6)

                self.skip_btn = ctk.CTkButton(
                    self.practice_bar,
                    text="다음 ⏭",
                    width=110,
                    height=30,
                    fg_color="#1D4ED8",
                    hover_color="#1E40AF",
                    command=self._on_skip,
                )
                self.skip_btn.pack(side="left", padx=6, pady=6)

            if self.mode == ExamMode.PRACTICE or self.debug:
                self.caption_btn = ctk.CTkButton(
                    self.practice_bar,
                    text="Part 4 질문 자막 보기: OFF",
                    width=185,
                    height=30,
                    fg_color="#6B7280",
                    hover_color="#4B5563",
                    command=self._toggle_p4_caption,
                )
                self.caption_btn.pack(side="right", padx=16, pady=6)

    def _handle_pause(self) -> None:
        paused = self._on_toggle_pause()
        self.pause_btn.configure(text="▶ 계속하기" if paused else "⏸ 일시정지")

    def _toggle_p4_caption(self) -> None:
        self._show_p4_caption = not self._show_p4_caption
        self.caption_btn.configure(
            text=f"Part 4 질문 자막 보기: {'ON' if self._show_p4_caption else 'OFF'}"
        )
        if self._last_state:
            self.apply_state(self._last_state)

    def update_mic_level(self, level: float) -> None:
        try:
            self.mic_meter.set(max(0.0, min(1.0, level)))
        except Exception:
            pass

    def apply_state(self, state: EngineState) -> None:
        self._last_state = state
        self.header.set_title(state.header_text)

        if state.phase == StepPhase.DIRECTIONS:
            self.question_frame.pack_forget()
            self.directions_frame.pack(fill="both", expand=True)

            self.dir_title_lbl.config(text=state.directions_title)
            self.dir_text_widget.config(state="normal")
            self.dir_text_widget.delete("1.0", "end")
            self.dir_text_widget.insert("end", "Directions: ", "bold")
            self.dir_text_widget.insert("end", state.directions_body)
            self.dir_text_widget.config(state="disabled")
            return

        # Show White ETS Question Screen
        self.directions_frame.pack_forget()
        self.question_frame.pack(fill="both", expand=True)

        # Only show pause notice when paused (keep ETS screen clean otherwise)
        if state.is_paused:
            self.status_banner.config(text="⏸ 일시정지됨 — 계속하기 버튼을 누르세요")
            self.status_banner.pack(before=self.content_area, pady=(12, 4))
        else:
            self.status_banner.pack_forget()

        # Reset content widgets
        self.sub_text_lbl.pack_forget()
        self.image_lbl.pack_forget()
        self.main_text_lbl.pack_forget()
        self.p4_caption_lbl.pack_forget()

        if state.sub_text:
            self.sub_text_lbl.config(text=state.sub_text)
            self.sub_text_lbl.pack(pady=(6, 16))

        if state.image_path and state.image_path.exists():
            self._load_image(state.image_path, max_h=340 if state.main_text else 410)
            self.image_lbl.pack(pady=(8, 10))

        if state.main_text:
            font_size = 14 if state.part_num == 4 else 17
            self.main_text_lbl.config(text=state.main_text, font=("Segoe UI", font_size))
            self.main_text_lbl.pack(expand=not bool(state.image_path), pady=(10, 10))

        # Part 4 audio-only indicator / optional practice or debug caption
        if state.part_num == 4 and state.hidden_question_text:
            if (self.mode == ExamMode.PRACTICE or self.debug) and self._show_p4_caption:
                self.p4_caption_lbl.config(text=f"[질문 자막] {state.hidden_question_text}")
                self.p4_caption_lbl.pack(pady=(6, 4))

        # Timer box visibility (real exam only shows timer during READING / PREPARATION / RESPONSE)
        if state.phase in (StepPhase.DOC_READING, StepPhase.PREPARE, StepPhase.RESPOND):
            self.timer_box.pack()
            self.timer_box.update_timer(state.timer_label, state.remaining_seconds)
        else:
            self.timer_box.pack_forget()

        # Recording meter
        if state.is_recording:
            self.rec_row.pack(pady=(10, 0))
        else:
            self.rec_row.pack_forget()
            self.mic_meter.set(0.0)

        # ETS "Stop Talking" overlay modal
        if state.phase == StepPhase.STOP_TALKING:
            self.stop_talking_overlay.place(relx=0.5, rely=0.47, anchor="center", width=470)
            self.stop_talking_overlay.lift()
        else:
            self.stop_talking_overlay.place_forget()

    def _load_image(self, path: Path, max_w: int = 680, max_h: int = 390) -> None:
        if self._current_image_path == path and self._photo_ref is not None:
            return
        try:
            img = Image.open(path)
            img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
            self._photo_ref = ImageTk.PhotoImage(img)
            self.image_lbl.config(image=self._photo_ref)
            self._current_image_path = path
        except Exception:
            self.image_lbl.config(image="", text=f"[이미지를 불러올 수 없습니다: {path.name}]")
            self._current_image_path = None
