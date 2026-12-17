# TOEIC Speaking Mock Test Studio (Python)

> **Disclaimer**: This project is an **unofficial personal practice simulator** built for self-study and is not affiliated with, endorsed by, or sponsored by ETS or TOEIC.

Python(CustomTkinter) 기반 토익 스피킹 실전 모의고사 프로그램입니다.

## 주요 기능
- **실전 시험 구성 (Part 1 - 5, Q1~Q11)**:
  - Part 1 (Q1~2): 지문 읽기 — 준비 45초 / 답변 45초
  - Part 2 (Q3~4): 사진 묘사 — 준비 45초 / 답변 30초
  - Part 3 (Q5~7): 일상 질문 — 질문 1회 낭독, 준비 3초 / 답변 15·15·30초
  - Part 4 (Q8~10): 자료 활용 — 사전 자료 분석 45초, 질문 음성 전용, **Q10 2회 낭독**, 준비 3초 / 답변 15·15·30초
  - Part 5 (Q11): 의견 제시 — 준비 45초 / 답변 60초
- **마이크 녹음 & 실시간 입력 게이지**: `sounddevice`로 문항별 `.wav` 자동 저장 및 복습 재생
- **무료 고음질 TTS**: `edge-tts`(+ 로컬 캐싱) + 오프라인 시 Windows SAPI5 자동 폴백
- **메모장 문제 In/Out + 사진 첨부**: `exams/<세트>/exam.txt` 및 이미지(`q3.jpg`, `q4.jpg`, `part4_info.png`) 커스텀 편집, 기본 실전 모의고사 10세트 포함
- **AI 채점용 통합 오디오 자동 생성 (`ai_upload_pack/`)**:
  - 각 문항별 한국어 안내 TTS + 영어 질문 TTS + 사용자 녹음본을 하나의 `full_exam_for_ai.wav`로 자동 병합
  - Q3/Q4 사진, Part 4 일정표 이미지, 실전 점수대별(130~170+) 캘리브레이션 채점 프롬프트(`ai_grading_script.txt`) 함께 생성
- **시험장 배경 소음 시뮬레이션**: 답변 시간 동안 5명의 영어 성우가 65초간 난수 믹싱으로 동시 발화하는 배경 소음(ON/OFF 및 실시간 볼륨 조절)

## 설치 및 실행
```powershell
pip install -r requirements.txt
python main.py
```

디버그 모드(실전 모드에서도 `다음 ⏭` 건너뛰기 버튼 표시):
```powershell
python main.py --debug
```

## 테스트
```powershell
python -m unittest discover -s tests -v
```
