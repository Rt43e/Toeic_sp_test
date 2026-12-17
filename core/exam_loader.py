from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from core.models import ExamSet, QuestionContent

# Supports [Q1], [q1], Q1., q1., Q1:, q1:
_BRACKET_Q_RE = re.compile(r"^\s*\[\s*q(\d{1,2})\s*\]\s*(.*)$", re.IGNORECASE)
_INLINE_Q_RE = re.compile(r"^\s*q(\d{1,2})\s*[\.\:\)]\s*(.*)$", re.IGNORECASE)
_SECTION_RE = re.compile(r"^\s*\[\s*([a-zA-Z0-9_ ]+)\s*\]\s*$")
_IMAGE_RE = re.compile(r"^\s*(?:IMAGE|IMG|사진)\s*:\s*(.+?)\s*$", re.IGNORECASE)
_TITLE_RE = re.compile(r"^\s*(?:TITLE|제목)\s*:\s*(.+?)\s*$", re.IGNORECASE)
_TEXT_LABEL_RE = re.compile(r"^\s*TEXT\s*:\s*(.*)$", re.IGNORECASE)


def _ensure_all_questions(questions: Dict[int, QuestionContent]) -> Dict[int, QuestionContent]:
    for q_num in range(1, 12):
        questions.setdefault(q_num, QuestionContent(q_num=q_num))
    return questions


def parse_exam_text(raw_text: str, folder_path: Path) -> ExamSet:
    """Parse exam.txt content into an ExamSet.

    Accepts both structured `[Q1]` sections and casual Notepad shorthand like `q1. Read this...`.
    """
    title = folder_path.name
    questions: Dict[int, QuestionContent] = _ensure_all_questions({})
    part3_intro_lines: List[str] = []
    part4_info_lines: List[str] = []
    part4_info_image = ""

    current_section: Optional[str] = None  # "Q1".."Q11", "PART3_INTRO", "PART4_INFO"
    current_q_num: Optional[int] = None

    for raw_line in raw_text.splitlines():
        stripped = raw_line.strip()

        # Skip full-line comments
        if stripped.startswith("#"):
            continue

        # Check TITLE:
        m_title = _TITLE_RE.match(raw_line)
        if m_title and current_section is None:
            title = m_title.group(1).strip()
            continue

        # Check [Q1]..[Q11]
        m_bq = _BRACKET_Q_RE.match(raw_line)
        if m_bq:
            q_num = int(m_bq.group(1))
            if 1 <= q_num <= 11:
                current_section = f"Q{q_num}"
                current_q_num = q_num
                remainder = m_bq.group(2).strip()
                if remainder:
                    _append_to_question(questions[q_num], remainder)
                continue

        # Check [PART3_INTRO] / [PART4_INFO]
        m_sec = _SECTION_RE.match(raw_line)
        if m_sec:
            sec_key = m_sec.group(1).strip().upper().replace(" ", "_")
            if sec_key in ("PART3_INTRO", "PART3", "P3_INTRO"):
                current_section = "PART3_INTRO"
                current_q_num = None
                continue
            if sec_key in ("PART4_INFO", "PART4", "P4_INFO", "PART4_DATA"):
                current_section = "PART4_INFO"
                current_q_num = None
                continue

        # Check casual Notepad shorthand: "q1. Hello..." or "Q8: Hi..."
        m_iq = _INLINE_Q_RE.match(raw_line)
        if m_iq:
            q_num = int(m_iq.group(1))
            if 1 <= q_num <= 11:
                current_section = f"Q{q_num}"
                current_q_num = q_num
                remainder = m_iq.group(2).strip()
                if remainder:
                    _append_to_question(questions[q_num], remainder)
                continue

        # Route line to active section
        if current_section == "PART3_INTRO":
            part3_intro_lines.append(raw_line.rstrip())
        elif current_section == "PART4_INFO":
            m_img = _IMAGE_RE.match(raw_line)
            if m_img:
                part4_info_image = m_img.group(1).strip()
                continue
            m_txt = _TEXT_LABEL_RE.match(raw_line)
            if m_txt:
                if m_txt.group(1).strip():
                    part4_info_lines.append(m_txt.group(1).strip())
                continue
            part4_info_lines.append(raw_line.rstrip())
        elif current_q_num is not None:
            _append_to_question(questions[current_q_num], raw_line.rstrip())

    # Trim leading/trailing blank lines
    for qc in questions.values():
        qc.text = qc.text.strip()

    return ExamSet(
        title=title,
        folder_path=folder_path,
        questions=questions,
        part3_intro="\n".join(part3_intro_lines).strip(),
        part4_info_text="\n".join(part4_info_lines).strip(),
        part4_info_image=part4_info_image,
    )


def _append_to_question(qc: QuestionContent, line: str) -> None:
    m_img = _IMAGE_RE.match(line)
    if m_img:
        qc.image_filename = m_img.group(1).strip()
        return
    if qc.text:
        qc.text += "\n" + line
    else:
        qc.text = line


def load_exam_set(folder_path: Path) -> ExamSet:
    folder = Path(folder_path)
    txt_path = folder / "exam.txt"
    if not txt_path.exists():
        # Fallback: look for any .txt file in folder
        txts = sorted(folder.glob("*.txt"))
        if not txts:
            raise FileNotFoundError(f"시험 문제 파일(exam.txt)을 찾을 수 없습니다: {folder}")
        txt_path = txts[0]
    raw_text = txt_path.read_text(encoding="utf-8-sig")
    return parse_exam_text(raw_text, folder)


def serialize_exam_set(exam_set: ExamSet) -> str:
    lines: List[str] = [
        "# TOEIC Speaking Mock Test File",
        "# 메모장으로 자유롭게 수정할 수 있습니다. [Q1]~[Q11] 또는 Q1. 형식 모두 지원됩니다.",
        f"TITLE: {exam_set.title}",
        "",
    ]
    for q_num in (1, 2):
        qc = exam_set.questions.get(q_num, QuestionContent(q_num))
        lines.extend([f"[Q{q_num}]", qc.text.strip(), ""])

    for q_num in (3, 4):
        qc = exam_set.questions.get(q_num, QuestionContent(q_num))
        lines.append(f"[Q{q_num}]")
        if qc.image_filename:
            lines.append(f"IMAGE: {qc.image_filename}")
        if qc.text.strip():
            lines.append(qc.text.strip())
        lines.append("")

    lines.extend([
        "[PART3_INTRO]",
        exam_set.part3_intro.strip(),
        "",
    ])
    for q_num in (5, 6, 7):
        qc = exam_set.questions.get(q_num, QuestionContent(q_num))
        lines.extend([f"[Q{q_num}]", qc.text.strip(), ""])

    lines.append("[PART4_INFO]")
    if exam_set.part4_info_image:
        lines.append(f"IMAGE: {exam_set.part4_info_image}")
    if exam_set.part4_info_text.strip():
        lines.append("TEXT:")
        lines.append(exam_set.part4_info_text.strip())
    lines.append("")

    for q_num in (8, 9, 10):
        qc = exam_set.questions.get(q_num, QuestionContent(q_num))
        lines.extend([f"[Q{q_num}]", qc.text.strip(), ""])

    q11 = exam_set.questions.get(11, QuestionContent(11))
    lines.extend(["[Q11]", q11.text.strip(), ""])

    return "\n".join(lines)


def save_exam_set(exam_set: ExamSet) -> Path:
    exam_set.folder_path.mkdir(parents=True, exist_ok=True)
    txt_path = exam_set.folder_path / "exam.txt"
    txt_path.write_text(serialize_exam_set(exam_set), encoding="utf-8")
    return txt_path


def export_template(target_folder: Path, title: str = "New Custom Test") -> Path:
    """Create a starter exam.txt template in target_folder."""
    target_folder = Path(target_folder)
    target_folder.mkdir(parents=True, exist_ok=True)
    empty_questions = _ensure_all_questions({
        1: QuestionContent(1, text="Enter Part 1 Question 1 reading passage here."),
        2: QuestionContent(2, text="Enter Part 1 Question 2 reading passage here."),
        3: QuestionContent(3, image_filename="q3.jpg"),
        4: QuestionContent(4, image_filename="q4.jpg"),
        5: QuestionContent(5, text="Enter Question 5 here."),
        6: QuestionContent(6, text="Enter Question 6 here."),
        7: QuestionContent(7, text="Enter Question 7 here."),
        8: QuestionContent(8, text="Enter Question 8 here (audio only in test)."),
        9: QuestionContent(9, text="Enter Question 9 here (audio only in test)."),
        10: QuestionContent(10, text="Enter Question 10 here (played twice in test)."),
        11: QuestionContent(11, text="Do you agree or disagree with the following statement? ..."),
    })
    exam = ExamSet(
        title=title,
        folder_path=target_folder,
        questions=empty_questions,
        part3_intro="Imagine that a marketing firm is doing research in your country. You have agreed to participate in a telephone interview.",
        part4_info_text="Event Schedule\n09:00 AM - Opening\n10:30 AM - Workshop",
        part4_info_image="",
    )
    return save_exam_set(exam)


def list_exam_sets(exams_root: Path) -> List[ExamSet]:
    exams_root = Path(exams_root)
    exams_root.mkdir(parents=True, exist_ok=True)
    sets: List[ExamSet] = []
    for child in sorted(exams_root.iterdir()):
        if child.is_dir():
            try:
                sets.append(load_exam_set(child))
            except Exception:
                continue
    return sets


def import_exam_source(source_path: Path, exams_root: Path) -> ExamSet:
    """Import either a folder (with exam.txt + images) or a standalone .txt file into exams_root."""
    source_path = Path(source_path)
    exams_root = Path(exams_root)
    exams_root.mkdir(parents=True, exist_ok=True)

    if source_path.is_dir():
        dest = _unique_folder(exams_root, source_path.name)
        shutil.copytree(source_path, dest)
        return load_exam_set(dest)

    if source_path.is_file() and source_path.suffix.lower() == ".txt":
        dest = _unique_folder(exams_root, source_path.stem)
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest / "exam.txt")
        return load_exam_set(dest)

    raise ValueError("지원하지 않는 형식입니다. 시험 폴더 또는 .txt 파일을 선택해 주세요.")


def attach_image_to_exam(exam_set: ExamSet, slot: str, src_image_path: Path) -> str:
    """Copy an image into exam_set.folder_path and bind it to 'q3', 'q4', or 'part4'."""
    src = Path(src_image_path)
    if not src.exists():
        raise FileNotFoundError(f"이미지 파일을 찾을 수 없습니다: {src}")
    ext = src.suffix.lower() or ".png"
    slot_lower = slot.lower()
    if slot_lower == "q3":
        target_name = f"q3{ext}"
        dest = exam_set.folder_path / target_name
        shutil.copy2(src, dest)
        exam_set.questions[3].image_filename = target_name
    elif slot_lower == "q4":
        target_name = f"q4{ext}"
        dest = exam_set.folder_path / target_name
        shutil.copy2(src, dest)
        exam_set.questions[4].image_filename = target_name
    elif slot_lower == "part4":
        target_name = f"part4_info{ext}"
        dest = exam_set.folder_path / target_name
        shutil.copy2(src, dest)
        exam_set.part4_info_image = target_name
    else:
        raise ValueError(f"알 수 없는 이미지 슬롯: {slot}")
    return target_name


def _unique_folder(parent: Path, base_name: str) -> Path:
    safe_name = re.sub(r"[^\w\-가-힣 ]+", "_", base_name).strip() or "custom_exam"
    candidate = parent / safe_name
    idx = 2
    while candidate.exists():
        candidate = parent / f"{safe_name}_{idx}"
        idx += 1
    return candidate
