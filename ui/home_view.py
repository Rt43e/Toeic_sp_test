from __future__ import annotations

import os
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable, Dict, List, Optional

import customtkinter as ctk

from audio.recorder import MicRecorder
from audio.tts_manager import AVAILABLE_EN_VOICES, TTSManager
from core.exam_loader import (
    export_template,
    import_exam_source,
    list_exam_sets,
)
from core.models import PART_INFOS, ExamMode, ExamSet
from ui.ets_widgets import ETSHeaderBar


class HomeView(tk.Frame):
    """Main dashboard for selecting/editing exam sets, testing mic & TTS, and starting tests."""

    def __init__(
        self,
        master,
        exams_root: Path,
        recordings_root: Path,
        tts_manager: TTSManager,
        player,
        recorder: MicRecorder,
        crowd_noise_manager,
        on_start_exam: Callable[[ExamSet, ExamMode, List[int], bool, bool], None],
        on_open_editor: Callable[[ExamSet], None],
        on_open_review: Callable[[ExamSet, Path], None],
    ) -> None:
        super().__init__(master, bg="#F5F7FA")
        self.exams_root = Path(exams_root)
        self.recordings_root = Path(recordings_root)
        self.tts_manager = tts_manager
        self.player = player
        self.recorder = recorder
        self.crowd_noise_manager = crowd_noise_manager
        self.on_start_exam = on_start_exam
        self.on_open_editor = on_open_editor
        self.on_open_review = on_open_review

        self.exam_sets: List[ExamSet] = []
        self.selected_exam: Optional[ExamSet] = None
        self._mic_devices = MicRecorder.list_input_devices()
        self._monitoring = False
        self._crowd_previewing = False

        # Top ETS Header
        self.header = ETSHeaderBar(
            self,
            title="TOEIC Speaking Mock Test Studio",
            initial_volume=self.player.volume,
            on_volume_change=self.player.set_volume,
        )
        self.header.pack(fill="x", side="top")

        # Main two-column container
        container = tk.Frame(self, bg="#F5F7FA")
        container.pack(fill="both", expand=True, padx=28, pady=22)
        container.grid_columnconfigure(0, weight=5)
        container.grid_columnconfigure(1, weight=5)
        container.grid_rowconfigure(0, weight=1)

        # ================= LEFT CARD: Problem Sets (In / Out) =================
        left_card = ctk.CTkFrame(container, fg_color="#FFFFFF", corner_radius=12, border_width=1, border_color="#DDE3EC")
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        ctk.CTkLabel(
            left_card,
            text="1. 모의고사 문제 세트 (메모장 In / Out)",
            font=("Malgun Gothic", 16, "bold"),
            text_color="#111827",
        ).pack(anchor="w", padx=20, pady=(18, 6))

        ctk.CTkLabel(
            left_card,
            text="exam.txt 파일을 메모장에서 바로 수정하거나 사진(Q3, Q4, Part 4)을 첨부할 수 있습니다.",
            font=("Malgun Gothic", 11),
            text_color="#6B7280",
        ).pack(anchor="w", padx=20, pady=(0, 12))

        # Exam selector dropdown + refresh
        sel_row = ctk.CTkFrame(left_card, fg_color="transparent")
        sel_row.pack(fill="x", padx=20, pady=(0, 10))

        self.exam_var = tk.StringVar(value="")
        self.exam_dropdown = ctk.CTkOptionMenu(
            sel_row,
            variable=self.exam_var,
            values=["(없음)"],
            command=self._on_exam_selected,
            width=310,
            height=36,
            fg_color="#0D3478",
            button_color="#092454",
            button_hover_color="#17489E",
        )
        self.exam_dropdown.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            sel_row,
            text="↻ 새로고침",
            width=95,
            height=36,
            fg_color="#4B5563",
            hover_color="#374151",
            command=self.refresh_exam_sets,
        ).pack(side="right")

        # Exam summary / validation box
        self.exam_info_box = ctk.CTkTextbox(
            left_card,
            height=175,
            fg_color="#F8FAFC",
            text_color="#1F2937",
            border_width=1,
            border_color="#E2E8F0",
            font=("Malgun Gothic", 11),
        )
        self.exam_info_box.pack(fill="both", expand=True, padx=20, pady=(0, 12))
        self.exam_info_box.configure(state="disabled")

        # In / Out buttons grid
        io_grid = ctk.CTkFrame(left_card, fg_color="transparent")
        io_grid.pack(fill="x", padx=20, pady=(0, 14))
        io_grid.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            io_grid,
            text="📝 메모장으로 열기 (exam.txt)",
            height=36,
            fg_color="#1E40AF",
            hover_color="#1D4ED8",
            command=self._open_in_notepad,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6), pady=4)

        ctk.CTkButton(
            io_grid,
            text="🖼 문제 / 사진 편집기",
            height=36,
            fg_color="#0F766E",
            hover_color="#0D9488",
            command=self._open_editor,
        ).grid(row=0, column=1, sticky="ew", padx=(6, 0), pady=4)

        ctk.CTkButton(
            io_grid,
            text="📥 문제 불러오기 (폴더/txt)",
            height=36,
            fg_color="#374151",
            hover_color="#1F2937",
            command=self._import_exam,
        ).grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=4)

        ctk.CTkButton(
            io_grid,
            text="📤 새 템플릿 만들기 (Out)",
            height=36,
            fg_color="#374151",
            hover_color="#1F2937",
            command=self._create_template,
        ).grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=4)

        ctk.CTkButton(
            left_card,
            text="📂 최근 녹음 복습 / AI 채점 오디오 만들기",
            height=36,
            fg_color="#6D28D9",
            hover_color="#5B21B6",
            command=self._open_latest_recording,
        ).pack(fill="x", padx=20, pady=(0, 18))

        # ================= RIGHT CARD: Audio / TTS / Exam Mode =================
        right_card = ctk.CTkFrame(container, fg_color="#FFFFFF", corner_radius=12, border_width=1, border_color="#DDE3EC")
        right_card.grid(row=0, column=1, sticky="nsew", padx=(12, 0))

        ctk.CTkLabel(
            right_card,
            text="2. 시험 설정 · 마이크 & TTS 점검",
            font=("Malgun Gothic", 16, "bold"),
            text_color="#111827",
        ).pack(anchor="w", padx=20, pady=(18, 10))

        # Mode selector
        mode_frame = ctk.CTkFrame(right_card, fg_color="#F8FAFC", corner_radius=8)
        mode_frame.pack(fill="x", padx=20, pady=(0, 12))

        self.mode_var = tk.StringVar(value=ExamMode.REAL.value)
        ctk.CTkRadioButton(
            mode_frame,
            text="실전 모드 (ETS 동일 진행)",
            variable=self.mode_var,
            value=ExamMode.REAL.value,
            command=self._on_mode_change,
            font=("Malgun Gothic", 12, "bold"),
        ).pack(side="left", padx=14, pady=10)

        ctk.CTkRadioButton(
            mode_frame,
            text="연습 모드 (파트 선택 · 일시정지 · 건너뛰기)",
            variable=self.mode_var,
            value=ExamMode.PRACTICE.value,
            command=self._on_mode_change,
            font=("Malgun Gothic", 12, "bold"),
        ).pack(side="left", padx=14, pady=10)

        # Part selection checkboxes (for Practice mode)
        parts_frame = ctk.CTkFrame(right_card, fg_color="transparent")
        parts_frame.pack(fill="x", padx=20, pady=(0, 10))

        self.part_vars: Dict[int, tk.BooleanVar] = {}
        self.part_checks: List[ctk.CTkCheckBox] = []
        part_labels = {
            1: "Part 1 (Q1-2)",
            2: "Part 2 (Q3-4)",
            3: "Part 3 (Q5-7)",
            4: "Part 4 (Q8-10)",
            5: "Part 5 (Q11)",
        }
        for idx, p_num in enumerate((1, 2, 3, 4, 5)):
            var = tk.BooleanVar(value=True)
            self.part_vars[p_num] = var
            cb = ctk.CTkCheckBox(
                parts_frame,
                text=part_labels[p_num],
                variable=var,
                font=("Malgun Gothic", 11),
                width=105,
            )
            cb.grid(row=idx // 3, column=idx % 3, sticky="w", padx=(0, 10), pady=4)
            self.part_checks.append(cb)

        self.directions_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            right_card,
            text="파트 시작 시 영어 Directions 음성 듣기",
            variable=self.directions_var,
            font=("Malgun Gothic", 11),
        ).pack(anchor="w", padx=20, pady=(0, 12))

        # TTS Voice Selector
        tts_row = ctk.CTkFrame(right_card, fg_color="transparent")
        tts_row.pack(fill="x", padx=20, pady=(0, 10))
        ctk.CTkLabel(tts_row, text="영어 TTS 성우:", font=("Malgun Gothic", 12, "bold"), width=105, anchor="w").pack(side="left")

        self._voice_label_to_id = {label: vid for vid, label in AVAILABLE_EN_VOICES.items()}
        voice_labels = list(AVAILABLE_EN_VOICES.values())
        self.voice_var = tk.StringVar(value=voice_labels[0])
        ctk.CTkOptionMenu(
            tts_row,
            variable=self.voice_var,
            values=voice_labels,
            command=self._on_voice_selected,
            width=210,
            height=32,
        ).pack(side="left", padx=(0, 8), fill="x", expand=True)

        self.tts_test_btn = ctk.CTkButton(
            tts_row,
            text="🔊 테스트",
            width=85,
            height=32,
            fg_color="#374151",
            hover_color="#1F2937",
            command=self._test_tts,
        )
        self.tts_test_btn.pack(side="right")

        # Microphone Selector + live level test
        mic_row = ctk.CTkFrame(right_card, fg_color="transparent")
        mic_row.pack(fill="x", padx=20, pady=(4, 8))
        ctk.CTkLabel(mic_row, text="마이크 입력:", font=("Malgun Gothic", 12, "bold"), width=105, anchor="w").pack(side="left")

        mic_names = [name for _, name in self._mic_devices]
        self.mic_var = tk.StringVar(value=mic_names[0] if mic_names else "기본 마이크")
        ctk.CTkOptionMenu(
            mic_row,
            variable=self.mic_var,
            values=mic_names,
            command=self._on_mic_selected,
            width=210,
            height=32,
        ).pack(side="left", padx=(0, 8), fill="x", expand=True)

        self.mic_test_btn = ctk.CTkButton(
            mic_row,
            text="🎤 테스트",
            width=85,
            height=32,
            fg_color="#0F766E",
            hover_color="#0D9488",
            command=self._toggle_mic_test,
        )
        self.mic_test_btn.pack(side="right")

        meter_row = ctk.CTkFrame(right_card, fg_color="transparent")
        meter_row.pack(fill="x", padx=20, pady=(0, 12))
        ctk.CTkLabel(meter_row, text="입력 음량:", font=("Malgun Gothic", 11), text_color="#6B7280", width=105, anchor="w").pack(side="left")
        self.mic_meter = ctk.CTkProgressBar(meter_row, height=12, progress_color="#16A34A", fg_color="#E5E7EB")
        self.mic_meter.set(0.0)
        self.mic_meter.pack(side="left", fill="x", expand=True)

        # Test-center background crowd noise box
        crowd_box = ctk.CTkFrame(right_card, fg_color="#FFFBEB", corner_radius=8, border_width=1, border_color="#FDE68A")
        crowd_box.pack(fill="x", padx=20, pady=(0, 14))

        self.crowd_enabled_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            crowd_box,
            text="시험장 배경 소음 켜기 (답변 시 다른 수험생 동시 발화)",
            variable=self.crowd_enabled_var,
            font=("Malgun Gothic", 11, "bold"),
            text_color="#92400E",
            command=self._on_crowd_toggle,
        ).pack(anchor="w", padx=12, pady=(10, 6))

        crowd_ctrl = ctk.CTkFrame(crowd_box, fg_color="transparent")
        crowd_ctrl.pack(fill="x", padx=12, pady=(0, 10))

        self.crowd_vol_lbl = ctk.CTkLabel(
            crowd_ctrl,
            text=f"소음 크기: {int(self.player.crowd_volume * 100)}%",
            font=("Malgun Gothic", 11),
            text_color="#78350F",
            width=95,
            anchor="w",
        )
        self.crowd_vol_lbl.pack(side="left")

        self.crowd_slider = ctk.CTkSlider(
            crowd_ctrl,
            from_=0,
            to=100,
            number_of_steps=20,
            command=self._on_crowd_volume_slide,
        )
        self.crowd_slider.set(int(self.player.crowd_volume * 100))
        self.crowd_slider.pack(side="left", fill="x", expand=True, padx=(4, 8))

        self.crowd_preview_btn = ctk.CTkButton(
            crowd_ctrl,
            text="🔊 미리듣기",
            width=88,
            height=28,
            fg_color="#B45309",
            hover_color="#92400E",
            command=self._toggle_crowd_preview,
        )
        self.crowd_preview_btn.pack(side="right")

        # Pre-generate all TTS & crowd noise caches upfront
        cache_row = ctk.CTkFrame(right_card, fg_color="transparent")
        cache_row.pack(fill="x", padx=20, pady=(0, 6))

        self.precache_btn = ctk.CTkButton(
            cache_row,
            text="⚡ 사전 캐시 생성 (TTS + 배경소음 전체)",
            height=34,
            fg_color="#0F766E",
            hover_color="#0D9488",
            command=self._start_precache,
        )
        self.precache_btn.pack(fill="x")

        self.precache_status_lbl = ctk.CTkLabel(
            right_card,
            text="",
            font=("Malgun Gothic", 10),
            text_color="#4B5563",
        )
        self.precache_status_lbl.pack(anchor="w", padx=22, pady=(0, 4))

        self.precache_bar = ctk.CTkProgressBar(right_card, height=6, progress_color="#0F766E", fg_color="#E5E7EB")
        self.precache_bar.set(0.0)
        self.precache_bar.pack(fill="x", padx=20, pady=(0, 8))

        # Big Start Exam Button
        self.start_btn = ctk.CTkButton(
            right_card,
            text="▶  토익 스피킹 모의고사 시작",
            height=52,
            font=("Malgun Gothic", 16, "bold"),
            fg_color="#0D3478",
            hover_color="#17489E",
            corner_radius=10,
            command=self._start_exam,
        )
        self.start_btn.pack(fill="x", side="bottom", padx=20, pady=20)

        self._on_mode_change()
        self.refresh_exam_sets()

    def update_mic_level(self, level: float) -> None:
        try:
            self.mic_meter.set(max(0.0, min(1.0, level)))
        except Exception:
            pass

    def stop_monitoring(self) -> None:
        if self._monitoring:
            self._monitoring = False
            self.recorder.stop_monitor()
            self.mic_test_btn.configure(text="🎤 테스트", fg_color="#0F766E")
            self.mic_meter.set(0.0)
        if self._crowd_previewing:
            self._crowd_previewing = False
            self.player.stop_crowd_noise()
            self.crowd_preview_btn.configure(text="🔊 미리듣기", fg_color="#B45309")

    def _on_crowd_toggle(self) -> None:
        if not self.crowd_enabled_var.get() and self._crowd_previewing:
            self._crowd_previewing = False
            self.player.stop_crowd_noise()
            self.crowd_preview_btn.configure(text="🔊 미리듣기", fg_color="#B45309")

    def _on_crowd_volume_slide(self, value: float) -> None:
        pct = int(round(value))
        self.crowd_vol_lbl.configure(text=f"소음 크기: {pct}%")
        self.player.set_crowd_volume(pct / 100.0)

    def _toggle_crowd_preview(self) -> None:
        if self._crowd_previewing:
            self._crowd_previewing = False
            self.player.stop_crowd_noise()
            self.crowd_preview_btn.configure(text="🔊 미리듣기", fg_color="#B45309")
            return

        self.crowd_preview_btn.configure(state="disabled", text="생성 중...")

        def _worker() -> None:
            wav_path = self.crowd_noise_manager.get_crowd_audio(1)
            if wav_path:
                self.player.start_crowd_noise(wav_path)
                self._crowd_previewing = True
                self.after(0, lambda: self.crowd_preview_btn.configure(state="normal", text="■ 정지", fg_color="#DC2626"))
            else:
                self.after(0, lambda: self.crowd_preview_btn.configure(state="normal", text="🔊 미리듣기", fg_color="#B45309"))

        threading.Thread(target=_worker, daemon=True).start()

    def _start_precache(self) -> None:
        exam = self.selected_exam
        self.precache_btn.configure(state="disabled", text="⏳ 캐시 생성 중...")
        self.precache_bar.set(0.02)
        self.precache_status_lbl.configure(text="TTS 및 배경 소음 캐시 생성을 시작합니다...")

        def _update(done: int, total: int, msg: str) -> None:
            frac = done / max(1, total)
            self.after(0, lambda: (self.precache_bar.set(frac), self.precache_status_lbl.configure(text=msg)))

        def _worker() -> None:
            try:
                tasks: List[tuple[str, Callable[[], object]]] = []

                # 1. Exam cues & Part 1~5 Directions
                for cue in ("Begin preparing now.", "Begin speaking now.", "Begin reading the information now."):
                    tasks.append((f"안내 멘트 생성 중: {cue}", lambda c=cue: self.tts_manager.synthesize(c)))
                for p_num, p_info in PART_INFOS.items():
                    dir_txt = f"{p_info.header_title}. Directions. {p_info.directions}"
                    tasks.append((f"Part {p_num} Directions 생성 중...", lambda t=dir_txt: self.tts_manager.synthesize(t)))

                # 2. Selected exam questions TTS
                if exam is not None:
                    if exam.part3_intro.strip():
                        tasks.append(("Part 3 상황 설명 TTS 생성 중...", lambda t=exam.part3_intro.strip(): self.tts_manager.synthesize(t)))
                    for q_num in (1, 2, 5, 6, 7, 8, 9, 10, 11):
                        qc = exam.questions.get(q_num)
                        if qc and qc.text.strip():
                            tasks.append((f"Q{q_num} TTS 생성 중...", lambda t=qc.text.strip(): self.tts_manager.synthesize(t)))
                    # Part 1 dynamic same-passage crowd noise for Q1 & Q2
                    for q_num in (1, 2):
                        qc = exam.questions.get(q_num)
                        if qc and qc.text.strip():
                            tasks.append(
                                (f"Part 1 (Q{q_num}) 시험장 배경 소음 믹싱 중...", lambda t=qc.text.strip(): self.crowd_noise_manager.get_crowd_audio(1, question_text=t))
                            )

                # 3. Part 1~5 crowd noise pools (65s each)
                for p_num in (1, 2, 3, 4, 5):
                    tasks.append((f"Part {p_num} 배경 소음(65초) 생성 중...", lambda p=p_num: self.crowd_noise_manager.get_crowd_audio(p)))

                total = len(tasks)
                for idx, (label, fn) in enumerate(tasks, start=1):
                    _update(idx - 1, total, f"({idx}/{total}) {label}")
                    fn()

                self.after(
                    0,
                    lambda: (
                        self.precache_bar.set(1.0),
                        self.precache_status_lbl.configure(text=f"✅ 사전 캐시 생성 완료! (총 {total}개 항목 저장됨)"),
                        self.precache_btn.configure(state="normal", text="⚡ 사전 캐시 생성 (TTS + 배경소음 전체)"),
                    ),
                )
            except Exception as exc:
                self.after(
                    0,
                    lambda: (
                        self.precache_status_lbl.configure(text=f"오류 발생: {exc}"),
                        self.precache_btn.configure(state="normal", text="⚡ 사전 캐시 생성 (TTS + 배경소음 전체)"),
                    ),
                )

        threading.Thread(target=_worker, daemon=True).start()

    def refresh_exam_sets(self, select_folder: Optional[Path] = None) -> None:
        self.exam_sets = list_exam_sets(self.exams_root)
        if not self.exam_sets:
            self.selected_exam = None
            self.exam_dropdown.configure(values=["(문제 세트 없음)"])
            self.exam_var.set("(문제 세트 없음)")
            self._render_exam_summary()
            return

        labels = [f"{s.title}  [{s.folder_path.name}]" for s in self.exam_sets]
        self.exam_dropdown.configure(values=labels)

        chosen_idx = 0
        if select_folder is not None:
            for i, s in enumerate(self.exam_sets):
                if s.folder_path.resolve() == select_folder.resolve():
                    chosen_idx = i
                    break
        elif self.selected_exam is not None:
            for i, s in enumerate(self.exam_sets):
                if s.folder_path.resolve() == self.selected_exam.folder_path.resolve():
                    chosen_idx = i
                    break

        self.exam_var.set(labels[chosen_idx])
        self.selected_exam = self.exam_sets[chosen_idx]
        self._render_exam_summary()

    def _on_exam_selected(self, label: str) -> None:
        for s in self.exam_sets:
            if f"{s.title}  [{s.folder_path.name}]" == label:
                self.selected_exam = s
                break
        self._render_exam_summary()

    def _render_exam_summary(self) -> None:
        self.exam_info_box.configure(state="normal")
        self.exam_info_box.delete("1.0", "end")
        if self.selected_exam is None:
            self.exam_info_box.insert("end", "불러온 문제 세트가 없습니다. '새 템플릿 만들기'로 세트를 생성하세요.")
        else:
            s = self.selected_exam
            warnings = s.validate()
            status = "✅ 모든 문항과 이미지가 준비되었습니다!" if not warnings else f"⚠️ 확인 필요 ({len(warnings)}건)"
            lines = [
                f"제목: {s.title}",
                f"폴더: {s.folder_path}",
                f"상태: {status}",
                "",
                f"• Q3 사진: {s.questions[3].image_filename or '(없음)'}",
                f"• Q4 사진: {s.questions[4].image_filename or '(없음)'}",
                f"• Part 4 자료: {'이미지(' + s.part4_info_image + ')' if s.part4_info_image else ''} {'텍스트 있음' if s.part4_info_text else ''}".strip(),
            ]
            if warnings:
                lines.append("")
                for w in warnings:
                    lines.append(f"  - {w}")
            self.exam_info_box.insert("end", "\n".join(lines))
        self.exam_info_box.configure(state="disabled")

    def _on_mode_change(self) -> None:
        is_practice = self.mode_var.get() == ExamMode.PRACTICE.value
        for cb in self.part_checks:
            if is_practice:
                cb.configure(state="normal")
            else:
                cb.select()
                cb.configure(state="disabled")

    def _on_voice_selected(self, label: str) -> None:
        vid = self._voice_label_to_id.get(label)
        if vid:
            self.tts_manager.set_voice(vid)

    def _on_mic_selected(self, label: str) -> None:
        for idx, name in self._mic_devices:
            if name == label:
                self.recorder.set_device(idx)
                break
        if self._monitoring:
            self.recorder.start_monitor()

    def _toggle_mic_test(self) -> None:
        if self._monitoring:
            self.stop_monitoring()
        else:
            ok = self.recorder.start_monitor()
            if not ok:
                messagebox.showerror("마이크 오류", "마이크 장치를 열 수 없습니다. 연결 상태를 확인해 주세요.")
                return
            self._monitoring = True
            self.mic_test_btn.configure(text="■ 중지", fg_color="#DC2626")

    def _test_tts(self) -> None:
        self.tts_test_btn.configure(state="disabled", text="생성 중...")

        def _worker() -> None:
            path = self.tts_manager.synthesize("Welcome to the TOEIC Speaking test. This is a voice check.")
            if path:
                self.player.play_file(path)
            self.after(0, lambda: self.tts_test_btn.configure(state="normal", text="🔊 테스트"))

        threading.Thread(target=_worker, daemon=True).start()

    def _open_in_notepad(self) -> None:
        if not self.selected_exam:
            return
        txt_path = self.selected_exam.folder_path / "exam.txt"
        if txt_path.exists():
            subprocess.Popen(["notepad.exe", str(txt_path)])

    def _open_editor(self) -> None:
        if not self.selected_exam:
            return
        self.stop_monitoring()
        self.on_open_editor(self.selected_exam)

    def _import_exam(self) -> None:
        choice = messagebox.askyesnocancel(
            "문제 불러오기",
            "시험 세트 '폴더'(exam.txt + 사진 포함)를 불러오시겠습니까?\n\n"
            "• 예(Yes): 폴더 선택\n"
            "• 아니오(No): 단일 .txt 파일 선택",
        )
        if choice is None:
            return
        if choice:
            path_str = filedialog.askdirectory(title="시험 세트 폴더 선택")
        else:
            path_str = filedialog.askopenfilename(
                title="exam.txt 파일 선택",
                filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
            )
        if not path_str:
            return
        try:
            imported = import_exam_source(Path(path_str), self.exams_root)
            self.refresh_exam_sets(select_folder=imported.folder_path)
            messagebox.showinfo("불러오기 완료", f"'{imported.title}' 세트를 불러왔습니다!")
        except Exception as exc:
            messagebox.showerror("불러오기 실패", str(exc))

    def _create_template(self) -> None:
        dialog = ctk.CTkInputDialog(text="새 시험 세트의 이름을 입력하세요 (예: 실전 모의고사 02):", title="새 템플릿 만들기")
        title = dialog.get_input()
        if not title or not title.strip():
            return
        safe_dir = "".join(c if c.isalnum() or c in ("-", "_", " ") else "_" for c in title).strip().replace(" ", "_")
        target = self.exams_root / (safe_dir or "custom_test")
        idx = 2
        while target.exists():
            target = self.exams_root / f"{safe_dir}_{idx}"
            idx += 1
        txt_path = export_template(target, title=title.strip())
        self.refresh_exam_sets(select_folder=target)
        if messagebox.askyesno("템플릿 생성 완료", f"새 템플릿이 생성되었습니다:\n{txt_path}\n\n지금 메모장으로 열어 편집하시겠습니까?"):
            subprocess.Popen(["notepad.exe", str(txt_path)])

    def _open_latest_recording(self) -> None:
        if not self.selected_exam:
            return
        self.recordings_root.mkdir(parents=True, exist_ok=True)
        sessions = sorted([d for d in self.recordings_root.iterdir() if d.is_dir()], reverse=True)
        if not sessions:
            messagebox.showinfo("녹음 없음", "아직 저장된 시험 녹음 기록이 없습니다.")
            return
        self.stop_monitoring()
        self.on_open_review(self.selected_exam, sessions[0])

    def _start_exam(self) -> None:
        if not self.selected_exam:
            messagebox.showwarning("문제 세트 없음", "먼저 시험 세트를 선택해 주세요.")
            return
        mode = ExamMode(self.mode_var.get())
        selected_parts = [p for p, var in self.part_vars.items() if var.get()]
        if not selected_parts:
            messagebox.showwarning("파트 선택", "최소 1개 이상의 파트를 선택해 주세요.")
            return
        self.stop_monitoring()
        self.on_start_exam(
            self.selected_exam,
            mode,
            selected_parts,
            bool(self.directions_var.get()),
            bool(self.crowd_enabled_var.get()),
        )
