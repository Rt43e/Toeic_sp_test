from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional


class ExamMode(str, Enum):
    REAL = "real"
    PRACTICE = "practice"


class StepPhase(str, Enum):
    IDLE = "idle"
    DIRECTIONS = "directions"
    PART3_INTRO = "part3_intro"
    DOC_READING = "doc_reading"
    TTS_PLAYING = "tts_playing"
    PREPARE = "prepare"
    RESPOND = "respond"
    STOP_TALKING = "stop_talking"
    FINISHED = "finished"


@dataclass(frozen=True)
class PartInfo:
    part_num: int
    header_title: str
    korean_name: str
    directions: str
    question_numbers: tuple[int, ...]


PART_INFOS: Dict[int, PartInfo] = {
    1: PartInfo(
        part_num=1,
        header_title="Question 1-2: Read a text aloud",
        korean_name="Part 1 — 영어 지문 읽기",
        directions=(
            "In this part of the test, you will read aloud the text on the screen. "
            "You will have 45 seconds to prepare. Then you will have 45 seconds to read the text aloud."
        ),
        question_numbers=(1, 2),
    ),
    2: PartInfo(
        part_num=2,
        header_title="Question 3-4: Describe a picture",
        korean_name="Part 2 — 사진 묘사",
        directions=(
            "In this part of the test, you will describe the picture on your screen in as much detail as you can. "
            "You will have 45 seconds to prepare your response. Then you will have 30 seconds to speak about the picture."
        ),
        question_numbers=(3, 4),
    ),
    3: PartInfo(
        part_num=3,
        header_title="Question 5-7: Respond to questions",
        korean_name="Part 3 — 일상 질문 답변",
        directions=(
            "In this part of the test, you will answer three questions. "
            "You will have 3 seconds to prepare after you hear each question. "
            "You will have 15 seconds to respond to Questions 5 and 6, and 30 seconds to respond to Question 7."
        ),
        question_numbers=(5, 6, 7),
    ),
    4: PartInfo(
        part_num=4,
        header_title="Question 8-10: Respond to questions using information provided",
        korean_name="Part 4 — 제공된 정보 활용",
        directions=(
            "In this part of the test, you will answer three questions based on the information provided. "
            "You will have 45 seconds to read the information before the questions begin. "
            "You will have 3 seconds to prepare and 15 seconds to respond to Questions 8 and 9. "
            "You will hear Question 10 two times. You will have 3 seconds to prepare and 30 seconds to respond to Question 10."
        ),
        question_numbers=(8, 9, 10),
    ),
    5: PartInfo(
        part_num=5,
        header_title="Question 11: Express an opinion",
        korean_name="Part 5 — 자신의 의견 제시",
        directions=(
            "In this part of the test, you will give your opinion about a specific topic. "
            "Be sure to say as much as you can in the time allowed. "
            "You will have 45 seconds to prepare. Then you will have 60 seconds to speak."
        ),
        question_numbers=(11,),
    ),
}

PART4_READING_SECONDS = 45


@dataclass(frozen=True)
class QuestionSpec:
    q_num: int
    part: int
    label_kr: str
    prep_seconds: int
    response_seconds: int
    max_score: int
    tts_plays: int = 0
    show_question_text: bool = True
    requires_image: bool = False


QUESTION_SPECS: Dict[int, QuestionSpec] = {
    1: QuestionSpec(1, 1, "영어 지문 읽기", 45, 45, 3, tts_plays=0, show_question_text=True),
    2: QuestionSpec(2, 1, "영어 지문 읽기", 45, 45, 3, tts_plays=0, show_question_text=True),
    3: QuestionSpec(3, 2, "사진 묘사", 45, 30, 3, tts_plays=0, show_question_text=False, requires_image=True),
    4: QuestionSpec(4, 2, "사진 묘사", 45, 30, 3, tts_plays=0, show_question_text=False, requires_image=True),
    5: QuestionSpec(5, 3, "일상 질문 답변", 3, 15, 3, tts_plays=1, show_question_text=True),
    6: QuestionSpec(6, 3, "연계 질문 답변", 3, 15, 3, tts_plays=1, show_question_text=True),
    7: QuestionSpec(7, 3, "연계 질문 상세 답변", 3, 30, 3, tts_plays=1, show_question_text=True),
    8: QuestionSpec(8, 4, "제공된 정보 활용", 3, 15, 3, tts_plays=1, show_question_text=False),
    9: QuestionSpec(9, 4, "제공된 정보 활용", 3, 15, 3, tts_plays=1, show_question_text=False),
    10: QuestionSpec(10, 4, "제공된 정보 종합", 3, 30, 3, tts_plays=2, show_question_text=False),
    11: QuestionSpec(11, 5, "자신의 의견 제시", 45, 60, 5, tts_plays=1, show_question_text=True),
}


@dataclass
class QuestionContent:
    q_num: int
    text: str = ""
    image_filename: str = ""


@dataclass
class ExamSet:
    title: str
    folder_path: Path
    questions: Dict[int, QuestionContent] = field(default_factory=dict)
    part3_intro: str = ""
    part4_info_text: str = ""
    part4_info_image: str = ""

    def get_image_path(self, filename: str) -> Optional[Path]:
        if not filename:
            return None
        candidate = Path(filename)
        if not candidate.is_absolute():
            candidate = self.folder_path / filename
        return candidate if candidate.exists() else None

    def get_question_image_path(self, q_num: int) -> Optional[Path]:
        qc = self.questions.get(q_num)
        if not qc:
            return None
        return self.get_image_path(qc.image_filename)

    def get_part4_image_path(self) -> Optional[Path]:
        return self.get_image_path(self.part4_info_image)

    def validate(self) -> List[str]:
        warnings: List[str] = []
        for q_num, spec in QUESTION_SPECS.items():
            qc = self.questions.get(q_num)
            if spec.requires_image:
                if not qc or not self.get_question_image_path(q_num):
                    warnings.append(f"Q{q_num} 사진 파일이 설정되지 않았거나 찾을 수 없습니다.")
            else:
                if not qc or not qc.text.strip():
                    warnings.append(f"Q{q_num} 문제 텍스트가 비어 있습니다.")
        if not self.part4_info_text.strip() and not self.get_part4_image_path():
            warnings.append("Part 4 참고 자료(이미지 또는 텍스트)가 비어 있습니다.")
        return warnings


@dataclass
class EngineState:
    phase: StepPhase = StepPhase.IDLE
    part_num: int = 1
    q_num: Optional[int] = None
    header_text: str = ""
    directions_title: str = ""
    directions_body: str = ""
    main_text: str = ""
    sub_text: str = ""
    image_path: Optional[Path] = None
    timer_label: str = ""
    remaining_seconds: float = 0.0
    total_seconds: float = 0.0
    is_recording: bool = False
    is_paused: bool = False
    status_note: str = ""
    hidden_question_text: str = ""
    tts_repeat_index: int = 0
    tts_repeat_total: int = 0
