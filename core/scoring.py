from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from core.models import QUESTION_SPECS

MAX_RAW_SCORE = sum(spec.max_score for spec in QUESTION_SPECS.values())  # 35


@dataclass(frozen=True)
class ScoreResult:
    raw_score: int
    max_raw_score: int
    scaled_score: int
    actfl_level: str
    toeic_level_code: str


def raw_to_scaled(raw_score: int) -> ScoreResult:
    """Convert TOEIC Speaking raw score (0..35) to 200-point scale (10-pt increments) and ACTFL level."""
    clamped = max(0, min(MAX_RAW_SCORE, int(raw_score)))
    # Round to nearest 10 on 0..200 scale
    scaled = int(round((clamped / MAX_RAW_SCORE) * 20)) * 10
    scaled = max(0, min(200, scaled))

    if scaled >= 200:
        actfl, code = "Advanced High (AH)", "AH"
    elif scaled >= 180:
        actfl, code = "Advanced Mid (AM)", "AM"
    elif scaled >= 160:
        actfl, code = "Advanced Low (AL)", "AL"
    elif scaled >= 140:
        actfl, code = "Intermediate High (IH)", "IH"
    elif scaled >= 130:
        actfl, code = "Intermediate Mid 3 (IM3)", "IM3"
    elif scaled >= 120:
        actfl, code = "Intermediate Mid 2 (IM2)", "IM2"
    elif scaled >= 110:
        actfl, code = "Intermediate Mid 1 (IM1)", "IM1"
    elif scaled >= 90:
        actfl, code = "Intermediate Low (IL)", "IL"
    elif scaled >= 60:
        actfl, code = "Novice High (NH)", "NH"
    elif scaled >= 30:
        actfl, code = "Novice Mid (NM)", "NM"
    else:
        actfl, code = "Novice Low (NL)", "NL"

    return ScoreResult(
        raw_score=clamped,
        max_raw_score=MAX_RAW_SCORE,
        scaled_score=scaled,
        actfl_level=actfl,
        toeic_level_code=code,
    )


def calculate_scores(question_scores: Dict[int, int]) -> ScoreResult:
    total = 0
    for q_num, spec in QUESTION_SPECS.items():
        val = int(question_scores.get(q_num, 0))
        total += max(0, min(spec.max_score, val))
    return raw_to_scaled(total)
