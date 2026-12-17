from __future__ import annotations

import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable, Dict

import customtkinter as ctk
from PIL import Image, ImageTk

from core.exam_loader import attach_image_to_exam, save_exam_set
from core.models import QUESTION_SPECS, ExamSet
from ui.ets_widgets import ETSHeaderBar


class EditorView(tk.Frame):
    """In-app editor for exam.txt content and Q3/Q4/Part 4 image attachments."""

    def __init__(
        self,
        master,
        exam_set: ExamSet,
        initial_volume: float,
        on_volume_change: Callable[[float], None],
        on_back: Callable[[], None],
    ) -> None:
        super().__init__(master, bg="#F5F7FA")
        self.exam_set = exam_set
        self.on_back = on_back
        self._q_boxes: Dict[int, ctk.CTkTextbox] = {}
        self._img_labels: Dict[str, tk.Label] = {}
        self._img_name_labels: Dict[str, ctk.CTkLabel] = {}
        self._photo_refs: Dict[str, ImageTk.PhotoImage] = {}

        self.header = ETSHeaderBar(
            self,
            title=f"문제 / 사진 편집기 — {exam_set.title}",
            initial_volume=initial_volume,
            on_volume_change=on_volume_change,
            left_button_text="← 홈으로",
            on_left_click=self.on_back,
        )
        self.header.pack(fill="x", side="top")

        # Top action bar
        top_bar = ctk.CTkFrame(self, fg_color="#FFFFFF", corner_radius=0, height=54)
        top_bar.pack(fill="x")
        top_bar.pack_propagate(False)

        ctk.CTkLabel(top_bar, text="시험 제목:", font=("Malgun Gothic", 12, "bold")).pack(side="left", padx=(20, 8))
        self.title_entry = ctk.CTkEntry(top_bar, width=320, height=34)
        self.title_entry.insert(0, exam_set.title)
        self.title_entry.pack(side="left", padx=(0, 14))

        ctk.CTkButton(
            top_bar,
            text="💾 저장 (exam.txt)",
            width=145,
            height=34,
            fg_color="#0D3478",
            hover_color="#17489E",
            command=self._save,
        ).pack(side="right", padx=(6, 20))

        ctk.CTkButton(
            top_bar,
            text="📝 메모장으로 열기",
            width=145,
            height=34,
            fg_color="#4B5563",
            hover_color="#374151",
            command=self._open_notepad,
        ).pack(side="right", padx=6)

        # Scrollable editor body
        scroll = ctk.CTkScrollableFrame(self, fg_color="#F5F7FA")
        scroll.pack(fill="both", expand=True, padx=20, pady=14)

        # Part 1 (Q1, Q2)
        self._add_section_header(scroll, "Part 1 — 영어 지문 읽기 (Q1 ~ Q2)")
        for q in (1, 2):
            self._add_text_field(scroll, f"Q{q} (준비 45초 / 답변 45초)", q, height=95)

        # Part 2 (Q3, Q4 with images)
        self._add_section_header(scroll, "Part 2 — 사진 묘사 (Q3 ~ Q4)")
        for q in (3, 4):
            self._add_image_field(scroll, f"Q{q} 사진 (준비 45초 / 답변 30초)", f"q{q}", exam_set.questions[q].image_filename)

        # Part 3 (Intro + Q5~7)
        self._add_section_header(scroll, "Part 3 — 일상 질문 답변 (Q5 ~ Q7)")
        ctk.CTkLabel(scroll, text="Part 3 상황 설명 (PART3_INTRO)", font=("Malgun Gothic", 12, "bold"), text_color="#1F2937").pack(anchor="w", padx=8, pady=(4, 2))
        self.p3_intro_box = ctk.CTkTextbox(scroll, height=70, border_width=1, border_color="#CBD5E1")
        self.p3_intro_box.insert("1.0", exam_set.part3_intro)
        self.p3_intro_box.pack(fill="x", padx=8, pady=(0, 10))
        for q in (5, 6, 7):
            spec = QUESTION_SPECS[q]
            self._add_text_field(scroll, f"Q{q} (준비 {spec.prep_seconds}초 / 답변 {spec.response_seconds}초)", q, height=65)

        # Part 4 (Info Image/Text + Q8~10)
        self._add_section_header(scroll, "Part 4 — 제공된 정보 활용 (Q8 ~ Q10, 자료 45초 분석 + Q10 2회 재생)")
        self._add_image_field(scroll, "Part 4 자료 이미지 (선택사항 — 이미지가 있으면 화면에 표시)", "part4", exam_set.part4_info_image)
        ctk.CTkLabel(scroll, text="Part 4 자료 텍스트 (이미지가 없거나 함께 표시할 때)", font=("Malgun Gothic", 12, "bold"), text_color="#1F2937").pack(anchor="w", padx=8, pady=(6, 2))
        self.p4_info_box = ctk.CTkTextbox(scroll, height=130, border_width=1, border_color="#CBD5E1")
        self.p4_info_box.insert("1.0", exam_set.part4_info_text)
        self.p4_info_box.pack(fill="x", padx=8, pady=(0, 10))
        for q in (8, 9, 10):
            spec = QUESTION_SPECS[q]
            extra = " · 질문 2회 재생" if q == 10 else ""
            self._add_text_field(scroll, f"Q{q} (음성 전용 · 준비 {spec.prep_seconds}초 / 답변 {spec.response_seconds}초{extra})", q, height=65)

        # Part 5 (Q11)
        self._add_section_header(scroll, "Part 5 — 자신의 의견 제시 (Q11, 원점수 5점)")
        self._add_text_field(scroll, "Q11 (준비 45초 / 답변 60초)", 11, height=90)

    def _add_section_header(self, parent, title: str) -> None:
        ctk.CTkLabel(
            parent,
            text=title,
            font=("Malgun Gothic", 14, "bold"),
            text_color="#0D3478",
        ).pack(anchor="w", padx=8, pady=(16, 6))

    def _add_text_field(self, parent, label: str, q_num: int, height: int = 80) -> None:
        ctk.CTkLabel(parent, text=label, font=("Malgun Gothic", 12, "bold"), text_color="#1F2937").pack(anchor="w", padx=8, pady=(4, 2))
        box = ctk.CTkTextbox(parent, height=height, border_width=1, border_color="#CBD5E1")
        box.insert("1.0", self.exam_set.questions[q_num].text)
        box.pack(fill="x", padx=8, pady=(0, 8))
        self._q_boxes[q_num] = box

    def _add_image_field(self, parent, label: str, slot: str, current_filename: str) -> None:
        card = ctk.CTkFrame(parent, fg_color="#FFFFFF", corner_radius=8, border_width=1, border_color="#CBD5E1")
        card.pack(fill="x", padx=8, pady=(4, 10))

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=8)

        ctk.CTkLabel(top, text=label, font=("Malgun Gothic", 12, "bold"), text_color="#1F2937").pack(side="left")
        name_lbl = ctk.CTkLabel(top, text=current_filename or "(첨부된 사진 없음)", font=("Malgun Gothic", 11), text_color="#4B5563")
        name_lbl.pack(side="left", padx=12)
        self._img_name_labels[slot] = name_lbl

        ctk.CTkButton(
            top,
            text="🖼 사진 첨부/변경",
            width=130,
            height=30,
            fg_color="#0F766E",
            hover_color="#0D9488",
            command=lambda s=slot: self._pick_image(s),
        ).pack(side="right")

        preview = tk.Label(card, bg="#FFFFFF", text="")
        preview.pack(pady=(0, 10))
        self._img_labels[slot] = preview
        self._refresh_preview(slot)

    def _pick_image(self, slot: str) -> None:
        path_str = filedialog.askopenfilename(
            title=f"{slot.upper()} 사진 선택",
            filetypes=[("Image Files", "*.png;*.jpg;*.jpeg;*.bmp;*.webp"), ("All Files", "*.*")],
        )
        if not path_str:
            return
        try:
            filename = attach_image_to_exam(self.exam_set, slot, Path(path_str))
            self._img_name_labels[slot].configure(text=filename)
            self._refresh_preview(slot)
        except Exception as exc:
            messagebox.showerror("사진 첨부 실패", str(exc))

    def _refresh_preview(self, slot: str) -> None:
        if slot == "q3":
            img_path = self.exam_set.get_question_image_path(3)
        elif slot == "q4":
            img_path = self.exam_set.get_question_image_path(4)
        else:
            img_path = self.exam_set.get_part4_image_path()

        lbl = self._img_labels[slot]
        if img_path and img_path.exists():
            try:
                img = Image.open(img_path)
                img.thumbnail((320, 180), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(img)
                self._photo_refs[slot] = photo
                lbl.config(image=photo, text="")
                return
            except Exception:
                pass
        lbl.config(image="", text="(미리보기 없음)")

    def _save(self) -> None:
        self.exam_set.title = self.title_entry.get().strip() or self.exam_set.folder_path.name
        for q_num, box in self._q_boxes.items():
            self.exam_set.questions[q_num].text = box.get("1.0", "end").strip()
        self.exam_set.part3_intro = self.p3_intro_box.get("1.0", "end").strip()
        self.exam_set.part4_info_text = self.p4_info_box.get("1.0", "end").strip()
        saved = save_exam_set(self.exam_set)
        messagebox.showinfo("저장 완료", f"문제 세트가 저장되었습니다:\n{saved}")

    def _open_notepad(self) -> None:
        self._save()
        txt_path = self.exam_set.folder_path / "exam.txt"
        if txt_path.exists():
            subprocess.Popen(["notepad.exe", str(txt_path)])
