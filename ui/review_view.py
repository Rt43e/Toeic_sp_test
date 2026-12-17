from __future__ import annotations

import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Callable, Dict, Optional

import customtkinter as ctk

from audio.ai_merger import build_ai_grading_script, merge_recordings_for_ai
from audio.tts_manager import TTSManager
from core.models import QUESTION_SPECS, ExamSet
from core.scoring import calculate_scores
from ui.ets_widgets import ETSHeaderBar


class ReviewView(tk.Frame):
    """Post-exam review screen with individual playback, self-scoring (35->200), and AI-grading merged WAV."""

    def __init__(
        self,
        master,
        exam_set: ExamSet,
        session_dir: Path,
        tts_manager: TTSManager,
        player,
        on_back: Callable[[], None],
        auto_merge: bool = True,
    ) -> None:
        super().__init__(master, bg="#F5F7FA")
        self.exam_set = exam_set
        self.session_dir = Path(session_dir)
        self.tts_manager = tts_manager
        self.player = player
        self.on_back = on_back

        self.recorded_files: Dict[int, Path] = {}
        for q_num in range(1, 12):
            p = self.session_dir / f"Q{q_num:02d}.wav"
            if p.exists():
                self.recorded_files[q_num] = p

        self.merged_wav_path: Optional[Path] = self.session_dir / "full_exam_for_ai.wav"
        if not self.merged_wav_path.exists():
            self.merged_wav_path = None

        self.scores: Dict[int, int] = {q: 0 for q in range(1, 12)}
        self._score_value_labels: Dict[int, ctk.CTkLabel] = {}

        self.header = ETSHeaderBar(
            self,
            title="시험 결과 복습 & AI 채점용 오디오 생성",
            initial_volume=self.player.volume,
            on_volume_change=self.player.set_volume,
            left_button_text="← 홈으로",
            on_left_click=self._handle_back,
        )
        self.header.pack(fill="x", side="top")

        # ================= TOP BANNER: AI Grading Merged Audio =================
        ai_card = ctk.CTkFrame(self, fg_color="#EEF2FF", corner_radius=12, border_width=1, border_color="#C7D2FE")
        ai_card.pack(fill="x", padx=22, pady=(16, 10))

        ai_top = ctk.CTkFrame(ai_card, fg_color="transparent")
        ai_top.pack(fill="x", padx=16, pady=(12, 6))

        ctk.CTkLabel(
            ai_top,
            text="🤖 AI 채점용 단일 통합 오디오 (TTS 질문 안내 + 사용자 녹음본 자동 병합)",
            font=("Malgun Gothic", 14, "bold"),
            text_color="#1E1B4B",
        ).pack(side="left")

        self.ai_status_lbl = ctk.CTkLabel(
            ai_top,
            text="준비됨" if self.merged_wav_path else "생성 대기 중",
            font=("Malgun Gothic", 11, "bold"),
            text_color="#4338CA",
        )
        self.ai_status_lbl.pack(side="right")

        self.ai_progress = ctk.CTkProgressBar(ai_card, height=8, progress_color="#4F46E5", fg_color="#DBEAFE")
        self.ai_progress.set(1.0 if self.merged_wav_path else 0.0)
        self.ai_progress.pack(fill="x", padx=16, pady=(0, 10))

        ai_btns = ctk.CTkFrame(ai_card, fg_color="transparent")
        ai_btns.pack(fill="x", padx=16, pady=(0, 12))

        self.merge_btn = ctk.CTkButton(
            ai_btns,
            text="🎙 통합 오디오 생성 / 다시 만들기",
            height=34,
            fg_color="#4F46E5",
            hover_color="#4338CA",
            command=self._start_merge,
        )
        self.merge_btn.pack(side="left", padx=(0, 8))

        self.play_merged_btn = ctk.CTkButton(
            ai_btns,
            text="▶ 통합 오디오 듣기",
            height=34,
            fg_color="#0F766E",
            hover_color="#0D9488",
            state="normal" if self.merged_wav_path else "disabled",
            command=self._play_merged,
        )
        self.play_merged_btn.pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            ai_btns,
            text="■ 재생 정지",
            width=100,
            height=34,
            fg_color="#6B7280",
            hover_color="#4B5563",
            command=self.player.stop,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            ai_btns,
            text="📋 AI 채점 프롬프트 복사",
            height=34,
            fg_color="#1E40AF",
            hover_color="#1D4ED8",
            command=self._copy_ai_prompt,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            ai_btns,
            text="📦 AI 업로드 폴더 열기 (오디오+이미지)",
            height=34,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
            command=self._open_ai_pack_folder,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            ai_btns,
            text="📂 전체 녹음 폴더",
            width=125,
            height=34,
            fg_color="#374151",
            hover_color="#1F2937",
            command=self._open_folder,
        ).pack(side="right")

        # ================= MIDDLE: Individual Q1~Q11 Recordings & Self-Scoring =================
        scroll = ctk.CTkScrollableFrame(self, fg_color="#F5F7FA")
        scroll.pack(fill="both", expand=True, padx=22, pady=(0, 8))

        if not self.recorded_files:
            ctk.CTkLabel(
                scroll,
                text="이 세션에 저장된 문항별 녹음 파일이 없습니다.",
                font=("Malgun Gothic", 13),
                text_color="#6B7280",
            ).pack(pady=40)
        else:
            for q_num in sorted(self.recorded_files.keys()):
                self._add_question_row(scroll, q_num, self.recorded_files[q_num])

        # ================= BOTTOM: 35 -> 200 Score Summary =================
        score_bar = ctk.CTkFrame(self, fg_color="#FFFFFF", corner_radius=0, height=58, border_width=1, border_color="#DDE3EC")
        score_bar.pack(fill="x", side="bottom")
        score_bar.pack_propagate(False)

        self.score_summary_lbl = ctk.CTkLabel(
            score_bar,
            text="",
            font=("Malgun Gothic", 14, "bold"),
            text_color="#0D3478",
        )
        self.score_summary_lbl.pack(side="left", padx=24)

        ctk.CTkLabel(
            score_bar,
            text=f"저장 위치: {self.session_dir}",
            font=("Malgun Gothic", 10),
            text_color="#6B7280",
        ).pack(side="right", padx=24)

        self._update_score_summary()

        if auto_merge and self.recorded_files and self.merged_wav_path is None:
            self.after(250, self._start_merge)

    def _add_question_row(self, parent, q_num: int, wav_path: Path) -> None:
        spec = QUESTION_SPECS[q_num]
        qc = self.exam_set.questions.get(q_num)
        preview_text = (qc.text.replace("\n", " ")[:95] + "...") if qc and len(qc.text) > 95 else (qc.text if qc and qc.text else "(사진 묘사 문항)")

        row = ctk.CTkFrame(parent, fg_color="#FFFFFF", corner_radius=10, border_width=1, border_color="#E2E8F0")
        row.pack(fill="x", pady=5)

        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True, padx=14, pady=10)

        ctk.CTkLabel(
            left,
            text=f"Q{q_num}  |  Part {spec.part} ({spec.label_kr})  ·  최대 {spec.max_score}점",
            font=("Malgun Gothic", 12, "bold"),
            text_color="#111827",
        ).pack(anchor="w")

        ctk.CTkLabel(
            left,
            text=preview_text,
            font=("Segoe UI", 11),
            text_color="#4B5563",
        ).pack(anchor="w", pady=(2, 0))

        right = ctk.CTkFrame(row, fg_color="transparent")
        right.pack(side="right", padx=14, pady=10)

        ctk.CTkButton(
            right,
            text="▶ 내 답변 듣기",
            width=115,
            height=30,
            fg_color="#0D3478",
            hover_color="#17489E",
            command=lambda p=wav_path: self.player.play_file(p),
        ).pack(side="left", padx=(0, 12))

        val_lbl = ctk.CTkLabel(right, text=f"0 / {spec.max_score}점", width=62, font=("Malgun Gothic", 11, "bold"))
        val_lbl.pack(side="right")
        self._score_value_labels[q_num] = val_lbl

        slider = ctk.CTkSlider(
            right,
            from_=0,
            to=spec.max_score,
            number_of_steps=spec.max_score,
            width=110,
            command=lambda val, q=q_num, m=spec.max_score: self._on_score_change(q, int(round(val)), m),
        )
        slider.set(0)
        slider.pack(side="right", padx=(0, 6))

    def _on_score_change(self, q_num: int, val: int, max_s: int) -> None:
        self.scores[q_num] = val
        self._score_value_labels[q_num].configure(text=f"{val} / {max_s}점")
        self._update_score_summary()

    def _update_score_summary(self) -> None:
        res = calculate_scores(self.scores)
        self.score_summary_lbl.configure(
            text=f"자가 채점 원점수: {res.raw_score} / {res.max_raw_score}점   →   환산 점수: {res.scaled_score} / 200점   ({res.actfl_level})"
        )

    def _start_merge(self) -> None:
        if not self.recorded_files:
            messagebox.showinfo("녹음 없음", "병합할 녹음 파일이 없습니다.")
            return
        self.merge_btn.configure(state="disabled")
        self.play_merged_btn.configure(state="disabled")
        self.ai_progress.set(0.05)
        self.ai_status_lbl.configure(text="TTS 안내 음성 생성 및 병합 시작...")

        def _progress(cur: int, total: int, msg: str) -> None:
            frac = cur / max(1, total)
            self.after(0, lambda: self._set_merge_progress(frac, msg))

        def _worker() -> None:
            try:
                out_path = merge_recordings_for_ai(
                    exam_set=self.exam_set,
                    recorded_files=self.recorded_files,
                    output_dir=self.session_dir,
                    tts_manager=self.tts_manager,
                    on_progress=_progress,
                )
                self.merged_wav_path = out_path
                self.after(0, lambda: self._on_merge_done(out_path, None))
            except Exception as exc:
                self.after(0, lambda: self._on_merge_done(None, str(exc)))

        threading.Thread(target=_worker, daemon=True).start()

    def _set_merge_progress(self, frac: float, msg: str) -> None:
        self.ai_progress.set(frac)
        self.ai_status_lbl.configure(text=msg)

    def _on_merge_done(self, out_path: Optional[Path], err: Optional[str]) -> None:
        self.merge_btn.configure(state="normal")
        if err:
            self.ai_status_lbl.configure(text=f"병합 실패: {err}")
            messagebox.showerror("병합 오류", err)
            return
        self.ai_progress.set(1.0)
        self.ai_status_lbl.configure(text=f"✅ 완료: {out_path.name} (AI 채점에 바로 업로드 가능!)")
        self.play_merged_btn.configure(state="normal")

    def _play_merged(self) -> None:
        if self.merged_wav_path and self.merged_wav_path.exists():
            self.player.play_file(self.merged_wav_path)

    def _copy_ai_prompt(self) -> None:
        script_path = self.session_dir / "ai_grading_script.txt"
        if script_path.exists():
            text = script_path.read_text(encoding="utf-8")
        else:
            text = build_ai_grading_script(self.exam_set, self.recorded_files)
        self.clipboard_clear()
        self.clipboard_append(text)
        messagebox.showinfo(
            "복사 완료",
            "AI 채점 프롬프트와 출제 문항 원문이 클립보드에 복사되었습니다!\n"
            "'AI 업로드 폴더 열기'에서 Ctrl+A로 오디오+이미지를 한 번에 AI에 올린 뒤 붙여넣기 하세요.",
        )

    def _open_ai_pack_folder(self) -> None:
        pack_dir = self.session_dir / "ai_upload_pack"
        target = pack_dir if pack_dir.exists() else self.session_dir
        if target.exists():
            os.startfile(str(target))

    def _open_folder(self) -> None:
        if self.session_dir.exists():
            os.startfile(str(self.session_dir))

    def _handle_back(self) -> None:
        self.player.stop()
        self.on_back()
