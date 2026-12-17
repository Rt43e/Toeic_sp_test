from __future__ import annotations

import shutil
import wave
from pathlib import Path
from typing import Callable, Dict, List, Optional

import miniaudio
import numpy as np

from audio.tts_manager import DEFAULT_KO_VOICE, TTSManager
from core.models import QUESTION_SPECS, ExamSet

TARGET_SAMPLE_RATE = 16000


def _decode_audio_to_int16(audio_path: Path, sample_rate: int = TARGET_SAMPLE_RATE) -> np.ndarray:
    """Decode any MP3/WAV file into 16kHz mono signed 16-bit PCM numpy array without ffmpeg."""
    decoded = miniaudio.decode_file(
        str(audio_path),
        output_format=miniaudio.SampleFormat.SIGNED16,
        nchannels=1,
        sample_rate=sample_rate,
    )
    return np.frombuffer(decoded.samples, dtype=np.int16).copy()


def _silence(seconds: float, sample_rate: int = TARGET_SAMPLE_RATE) -> np.ndarray:
    return np.zeros(int(sample_rate * seconds), dtype=np.int16)


def _normalize_peak(samples: np.ndarray, target_peak: float = 0.85) -> np.ndarray:
    if samples.size == 0:
        return samples
    peak = float(np.max(np.abs(samples)))
    if peak < 100:
        return samples
    scale = (32767.0 * target_peak) / peak
    # Avoid boosting quiet noise too aggressively
    scale = min(scale, 3.0)
    return np.clip(samples.astype(np.float32) * scale, -32768, 32767).astype(np.int16)


def collect_ai_upload_images(exam_set: ExamSet, pack_dir: Path) -> List[str]:
    """Copy Q3, Q4, and Part 4 images into ai_upload_pack/ with clear filenames for multimodal AI."""
    pack_dir.mkdir(parents=True, exist_ok=True)
    copied_names: List[str] = []

    slots = [
        ("Q03_photo", exam_set.get_question_image_path(3)),
        ("Q04_photo", exam_set.get_question_image_path(4)),
        ("Part4_info", exam_set.get_part4_image_path()),
    ]
    for prefix, img_path in slots:
        if img_path and img_path.exists():
            ext = img_path.suffix.lower() or ".png"
            dest_name = f"{prefix}{ext}"
            shutil.copy2(img_path, pack_dir / dest_name)
            copied_names.append(dest_name)
    return copied_names


def build_ai_grading_script(
    exam_set: ExamSet,
    recorded_files: Dict[int, Path],
    attached_images: Optional[List[str]] = None,
) -> str:
    """Generate a companion text script/prompt for multimodal AI TOEIC Speaking grading."""
    img_list = attached_images or []
    img_clause = (
        f"함께 첨부된 이미지({', '.join(img_list)})는 실제 시험에 출제된 사진 및 일정표 자료입니다."
        if img_list
        else "아래 출제 문항 원문과 Part 4 자료를 기준으로 채점해 주세요."
    )

    lines: List[str] = [
        "============================================================",
        f"TOEIC Speaking AI 채점용 시험 정보: {exam_set.title}",
        "============================================================",
        "",
        "[AI 채점 프롬프트 — 이 내용을 그대로 복사해 오디오·이미지와 함께 붙여넣으세요]",
        "첨부된 오디오 파일(full_exam_for_ai.wav)은 나의 토익 스피킹 모의고사 전체 답변 녹음본입니다.",
        "각 문항마다 한국어 안내와 영어 질문 뒤에 나의 영어 답변이 이어집니다.",
        img_clause,
        "",
        "TOEIC Speaking 공식 채점 기준(Q1~Q10 각 0~3점, Q11 0~5점, 총 원점수 35점 → 200점 환산)에 따라 엄격하되 실전 점수 분포에 맞게 채점해 주세요:",
        "",
        "[파트별 세부 채점 포인트]",
        "- Part 1 (Q1~Q2): 원문 지문 대비 발음·억양·강세·끊어 읽기. 단순 억양보다 의미를 해치는 오발음(단어 치환·누락) 빈도를 중점 체크",
        "- Part 2 (Q3~Q4): 첨부된 Q03_photo, Q04_photo 이미지를 직접 보고 실제 내용(장소, 인물 행동·옷차림·위치, 사물, 배경)과 일치하는지 사실 정확도 + 문장 완성도(시간 내 말 끊김 여부) + 문법/어휘 평가",
        "- Part 3 (Q5~Q7): 모든 세부 질문에 직접 답했는지, 특히 Q7(30초)에서 근거를 끝까지 완결해 말했는지(중간에 말 흐림·반복 감점)",
        "- Part 4 (Q8~Q10): 첨부된 Part4_info 일정표 이미지 및 아래 자료 기준 정보 정확성 채점 (Q8 핵심 정보 2가지 정확도, Q9 잘못된 정보를 'A, not B' 형태로 명확히 정정했는지, Q10 조건에 맞는 모든 항목·시간·장소를 누락 없이 종합했는지)",
        "- Part 5 (Q11, 5점): 명확한 입장 + 근거 2가지 + 구체적 예시/경험 + 결론 구조 완성도, 논리 일관성, 문장 연결성",
        "",
        "[실전 점수대별 캘리브레이션 기준 — 원어민 기준으로 과도하게 짜게 채점하지 말 것]",
        "※ 실제 토익 스피킹에서는 템플릿 표현('There are a few reasons...', 'In my case...', 'Overall, it is a busy day') 사용이나 사소한 관사·단복수 오류, 가벼운 'uh/um' 필러는 고득점(AL)에 치명적이지 않습니다.",
        "- 170~200점 (AM~AH): 발음·억양이 매우 자연스럽고 문법 오류가 거의 없으며, 전 파트에서 풍부한 어휘와 매끄러운 논리로 완결된 답변",
        "- 160점 (AL): 템플릿 활용 및 사소한 문법·관사·1~2개 미세 발음 실수가 있어도, Q1~Q2가 전반적으로 명료하고 Q3~Q4 구조가 안정적이며, Q8~Q10 정보 정확도(특히 Q9 정정·Q10 완결)가 높고 Q11에서 근거 2개+사례를 막힘없이 끝까지 전달함",
        "- 150점 (상위 IH): 전체 구조와 Part 4 정보 전달은 AL에 근접하나, Q1~Q2 단어 오발음이 2~4회 눈에 띄거나 Q3~Q4 성별/단어 혼동, Q9·Q11 마무리 미흡 등이 일부 존재함",
        "- 140점 (IH): 기본 템플릿과 의사소통은 가능하나, Q3~Q4 또는 Q11에서 시간 부족으로 문장이 끊기거나(미완성), Q11 근거가 1개뿐이거나 논리 연결이 어색하고, Q9 정정이 모호하거나 Q1~Q2 발음 오류가 여러 차례 발생함",
        "- 130점 (IM3): Q1~Q2에서 의미를 해치는 오발음이 잦고, Q3~Q4에서 말 더듬·재시작·단어 오류가 많으며, Q7이 중간에 흐지부지 끝나거나 Part 4에서 숫자·가격·시간 오류가 발생하고, Q11 전개가 짧고 문법 오류가 두드러짐",
        "- 120점 이하 (IM2 이하): 핵심 질문 의도 파악 실패, 잦은 긴 침묵, Part 4 정보 누락·오류 다수, 단문 위주의 불완전한 응답",
        "",
        "[요청 출력 형식]",
        "1) 문항별 예상 원점수(Q1~Q10 각 0~3점, Q11 0~5점) + 실제 발화 기준 잘한 점 / 감점 요인 + 자연스러운 교정 모범 문장",
        "2) 총 원점수(35점 만점), 200점 환산 점수(10점 단위), 예상 등급(AH/AM/AL/IH/IM3/IM2/IM1 등) — 위 캘리브레이션 기준에 근거해 산출 이유 명시",
        "3) 다음 시험 전 점수를 가장 빠르게 올릴 수 있는 핵심 개선점 3가지",
        "",
        "------------------------------------------------------------",
        "[출제 문항 원문]",
        "------------------------------------------------------------",
    ]
    if exam_set.part3_intro.strip():
        lines.extend(["[Part 3 상황 설명]", exam_set.part3_intro.strip(), ""])
    if exam_set.part4_info_text.strip():
        lines.extend(["[Part 4 제공 자료 텍스트]", exam_set.part4_info_text.strip(), ""])

    for q_num in sorted(recorded_files.keys()):
        spec = QUESTION_SPECS[q_num]
        qc = exam_set.questions.get(q_num)
        q_text = qc.text.strip() if qc and qc.text else f"(사진 묘사 문항 — 첨부 이미지 Q{q_num:02d}_photo 참고)"
        lines.append(f"Q{q_num} (Part {spec.part} - {spec.label_kr}, 배점 {spec.max_score}점):")
        lines.append(f"  {q_text}")
        lines.append("")

    return "\n".join(lines)


def merge_recordings_for_ai(
    exam_set: ExamSet,
    recorded_files: Dict[int, Path],
    output_dir: Path,
    tts_manager: TTSManager,
    on_progress: Optional[Callable[[int, int, str], None]] = None,
) -> Path:
    """Merge all recorded user answers into a single AI-grading WAV file.

    For each recorded question:
      [Korean TTS intro] + [English question/passage TTS] + [Korean '답변 시작' cue] + [User recording]
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    pack_dir = output_dir / "ai_upload_pack"
    pack_dir.mkdir(parents=True, exist_ok=True)

    out_wav = output_dir / "full_exam_for_ai.wav"
    out_script = output_dir / "ai_grading_script.txt"

    q_nums = [q for q in sorted(recorded_files.keys()) if recorded_files[q].exists()]
    total = len(q_nums)
    segments: List[np.ndarray] = []

    # Collect Q3/Q4/Part4 images into ai_upload_pack/ and write multimodal grading prompt
    attached_images = collect_ai_upload_images(exam_set, pack_dir)
    out_script.write_text(
        build_ai_grading_script(exam_set, recorded_files, attached_images=attached_images),
        encoding="utf-8",
    )

    if total == 0:
        raise ValueError("병합할 녹음 파일이 없습니다.")

    # Opening narration
    intro_path = tts_manager.synthesize(
        f"토익 스피킹 모의고사, {exam_set.title}의 사용자 전체 답변 녹음본입니다.",
        voice=DEFAULT_KO_VOICE,
    )
    if intro_path:
        segments.append(_decode_audio_to_int16(intro_path))
        segments.append(_silence(0.6))

    for idx, q_num in enumerate(q_nums, start=1):
        spec = QUESTION_SPECS[q_num]
        qc = exam_set.questions.get(q_num)
        q_text = qc.text.strip() if qc else ""

        if on_progress:
            on_progress(idx, total, f"Q{q_num} 안내 음성 및 녹음본 병합 중... ({idx}/{total})")

        # 1. Korean intro explaining which question this answer is for
        if spec.part == 1:
            ko_intro = f"다음은 사용자의 큐 {q_num}, 영어 지문 읽기 문제에 대한 답변입니다. 원문 지문은 다음과 같습니다."
        elif spec.part == 2:
            ko_intro = (
                f"다음은 사용자의 큐 {q_num}, 사진 묘사 문제에 대한 답변입니다. "
                f"함께 첨부된 큐 {q_num} 사진을 보고 실제 사진 내용과 일치하는지 채점해 주세요. "
                f"이어서 사용자의 답변입니다."
            )
        elif spec.part == 3:
            ko_intro = f"다음은 사용자의 큐 {q_num}, 일상 질문에 대한 답변입니다. 질문은 다음과 같습니다."
        elif spec.part == 4:
            ko_intro = (
                f"다음은 사용자의 큐 {q_num}, 자료 활용 질문에 대한 답변입니다. "
                f"함께 첨부된 파트 4 일정표 이미지를 보고 정보의 정확성을 채점해 주세요. "
                f"질문은 다음과 같습니다."
            )
        else:
            ko_intro = f"다음은 사용자의 큐 {q_num}, 의견 제시 문제에 대한 답변입니다. 질문은 다음과 같습니다."

        ko_intro_path = tts_manager.synthesize(ko_intro, voice=DEFAULT_KO_VOICE)
        if ko_intro_path:
            segments.append(_decode_audio_to_int16(ko_intro_path))
            segments.append(_silence(0.35))

        # 2. English question / passage TTS (for parts with text)
        if q_text and spec.part in (1, 3, 4, 5):
            en_path = tts_manager.synthesize(q_text)
            if en_path:
                segments.append(_decode_audio_to_int16(en_path))
                segments.append(_silence(0.35))

            cue_path = tts_manager.synthesize("이어서 사용자의 답변입니다.", voice=DEFAULT_KO_VOICE)
            if cue_path:
                segments.append(_decode_audio_to_int16(cue_path))
                segments.append(_silence(0.35))

        # 3. User's actual recording
        user_pcm = _decode_audio_to_int16(recorded_files[q_num])
        segments.append(_normalize_peak(user_pcm))
        segments.append(_silence(1.0))

    # Closing narration
    outro_path = tts_manager.synthesize("이상으로 모든 문항의 답변이 끝났습니다.", voice=DEFAULT_KO_VOICE)
    if outro_path:
        segments.append(_decode_audio_to_int16(outro_path))
        segments.append(_silence(0.4))

    merged = np.concatenate(segments) if segments else _silence(0.5)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(TARGET_SAMPLE_RATE)
        wf.writeframes(merged.tobytes())

    # Copy merged audio into ai_upload_pack/ so Ctrl+A grabs audio + Q3/Q4/Part4 images at once
    shutil.copy2(out_wav, pack_dir / "full_exam_for_ai.wav")

    return out_wav
