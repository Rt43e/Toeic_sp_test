from __future__ import annotations

import hashlib
import random
import threading
import wave
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import miniaudio
import numpy as np

from audio.tts_manager import TTSManager

CROWD_SAMPLE_RATE = 16000
TARGET_DURATION_SECONDS = 65.0  # Longer than max response time (Q11 = 60s) so it never noticeably loops

SPEAKER_PROFILES: List[Tuple[str, float]] = [
    ("en-US-GuyNeural", 0.85),
    ("en-US-JennyNeural", 0.72),
    ("en-GB-SoniaNeural", 0.62),
    ("en-GB-RyanNeural", 0.54),
    ("en-AU-NatashaNeural", 0.46),
]

# Pool of realistic TOEIC Speaking sentences per part (mixed randomly across 5 speakers for 65s)
PART_SENTENCE_POOL: Dict[int, List[str]] = {
    1: [
        "Attention shoppers. Welcome to our annual spring clearance event. All seasonal items on the second floor are now discounted by thirty percent.",
        "Good afternoon everyone and thank you for attending today's seminar. Please make sure your mobile devices are turned off or set to silent mode.",
        "Welcome aboard the express train to downtown central station. Free wireless internet is available in all passenger cars.",
        "Thank you for calling City Public Library. Our main reading room is open Monday through Saturday from nine until eight.",
        "Good evening passengers. This is the final boarding call for Flight two fourteen. Please proceed to the departure gate immediately.",
        "Welcome to Riverside Art Museum. Guided gallery talks are held daily at eleven in the morning and three in the afternoon.",
        "Notice to all building residents. Routine elevator inspection will take place tomorrow morning between nine and eleven o'clock.",
        "Thank you for tuning in to Metro Weather. Expect clear skies and mild temperatures throughout the entire weekend.",
        "Hello everyone, and welcome to the annual technology summit. Keynote sessions will begin shortly in the main auditorium.",
        "If you are looking for fresh baked bread and handmade pastries, Green Town Bakery is open every day starting at seven.",
        "Please remember that flash photography is not permitted inside the exhibition halls. Lockers are available near the entrance.",
        "Thank you for calling Horizon Dental Clinic. Press one to schedule an appointment or press two for billing inquiries.",
    ],
    2: [
        "I think this picture was taken in a busy office. In the middle, a man wearing a blue shirt is pointing at a laptop screen while two women listen.",
        "This photo was taken outdoors at a sidewalk cafe. Customers are sitting at round tables under umbrellas while a waiter serves coffee.",
        "On the right side, a woman wearing glasses is holding a shopping bag and talking to her friend near the storefront.",
        "In the background, there are tall buildings and green trees. Overall, it looks like a pleasant and productive afternoon.",
        "This picture was taken inside a bright library. Several students are sitting at a long wooden table with open notebooks and laptops.",
        "On the left side of the picture, a man with a backpack is checking shelves filled with colorful books.",
        "In the foreground, I can see a coffee cup and some office supplies placed neatly next to a computer monitor.",
        "Everyone seems focused on their work, and natural sunlight is coming through the large windows behind them.",
        "I think this photo was taken at an outdoor market. Many shoppers are browsing fresh fruits and vegetables displayed in wooden crates.",
        "In the center, a vendor wearing an apron is handing a paper bag to a customer who is smiling.",
        "Behind them, striped canopies provide shade over the stalls, and more people are walking along the paved walkway.",
        "Overall, the atmosphere looks very lively and crowded on a sunny weekend morning.",
    ],
    3: [
        "I usually shop online about twice a week because it saves a lot of time and I can easily compare prices and customer reviews.",
        "I definitely prefer working in a team rather than working alone, because I can share creative ideas and solve problems faster.",
        "In my opinion, the biggest advantage of living in a big city is convenient public transportation and cultural facilities.",
        "The last time I went on vacation was two months ago. I visited a coastal town with my family and tried local seafood.",
        "I try to exercise at least three times a week. Usually I go jogging in a nearby park after work to relieve stress.",
        "I prefer studying in a quiet library because there are fewer distractions and I can focus much better on my tasks.",
        "When choosing a restaurant, food quality is the most important factor for me, followed closely by reasonable prices.",
        "On weekends, I like watching movies at home or meeting close friends at a cozy coffee shop to catch up.",
        "I commute to work by subway every morning, and it usually takes about forty minutes each way depending on transfers.",
        "While commuting, I usually listen to English podcasts or read news articles on my smartphone to use my time wisely.",
        "I think expanding express bus routes and lowering fares would encourage more people to use public transportation.",
        "Yes, I always check online reviews before buying electronics so I can avoid defective products and save money.",
    ],
    4: [
        "Sure, the conference will be held at the Grand Hotel on October fifteenth, and registration starts at eight thirty in the main lobby.",
        "I'm sorry, but you actually have the wrong information. The keynote speech starts at nine thirty, not ten o'clock.",
        "Yes, there are two sessions in the afternoon. First, a panel discussion at one thirty. Second, a closing workshop at three fifteen.",
        "No, actually the boat cruise is optional and requires an additional twenty-five dollar fee on site.",
        "The workshop series is held on the third floor of the Central Library, and advance online registration is required.",
        "Actually, not all workshops are free. The digital photography class on Saturday has a fifteen dollar materials fee.",
        "Sure, there are two classes on Saturday. At eleven there is knife skills with Chef Marco, and at three there is plant-based cooking.",
        "Please make a note that the Monday pasta class is already sold out, so only the waitlist is available.",
        "The airport shuttle takes about forty minutes non-stop and departs from Bay Three every thirty minutes during the day.",
        "No, actually the final shuttle at ten thirty at night has a slightly higher night fare of sixteen dollars.",
        "On Saturday, the management office is open from ten in the morning until two in the afternoon, and it is closed on Sundays.",
        "For on-site interviews, please make sure to bring at least five printed copies of your resume.",
    ],
    5: [
        "I strongly agree that working from home is more productive than working in a traditional office. First, employees save commuting time every day.",
        "In my opinion, taking online courses is very effective for busy adults because you can replay difficult lectures whenever you need.",
        "Furthermore, having flexible hours helps people maintain a better work-life balance and reduces daily stress.",
        "For these reasons, I believe combining modern technology with personal discipline leads to much better results.",
        "I prefer traveling with a close friend rather than a large tour group. There are two main reasons to support my opinion.",
        "First, we can freely adjust our schedule and spend extra time at places we genuinely enjoy without rushing.",
        "In my case, last summer I visited Japan with my college friend, and we discovered amazing local restaurants off the tourist path.",
        "Therefore, traveling in a small group offers much greater flexibility and creates more meaningful personal memories.",
        "I agree that living alone for a few years is a valuable experience for young adults. First, it teaches essential independence.",
        "When you manage your own budget, cooking, and household chores, you naturally become more responsible and organized.",
        "Second, having your own personal space gives you time to reflect on your career goals and build healthy daily routines.",
        "That is why I strongly recommend living independently at least once in your twenties.",
    ],
}


def _decode_to_float32(audio_path: Path, sample_rate: int = CROWD_SAMPLE_RATE) -> np.ndarray:
    decoded = miniaudio.decode_file(
        str(audio_path),
        output_format=miniaudio.SampleFormat.SIGNED16,
        nchannels=1,
        sample_rate=sample_rate,
    )
    return np.frombuffer(decoded.samples, dtype=np.int16).astype(np.float32) / 32768.0


class CrowdNoiseManager:
    """Dynamically mixes 65-second non-repeating randomized multi-speaker exam-hall audio without blocking."""

    def __init__(self, cache_dir: Path, tts_manager: TTSManager) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.tts_manager = tts_manager
        self._pcm_lock = threading.Lock()
        self._pcm_cache: Dict[Tuple[str, str], np.ndarray] = {}

    def _get_clip_pcm(self, voice: str, text: str) -> Optional[np.ndarray]:
        key = (voice, text)
        with self._pcm_lock:
            cached = self._pcm_cache.get(key)
        if cached is not None:
            return cached

        # Network TTS call happens OUTSIDE any lock so it never blocks other threads!
        clip_path = self.tts_manager.synthesize(text, voice=voice)
        if not clip_path or not clip_path.exists():
            return None
        try:
            pcm = _decode_to_float32(clip_path)
            with self._pcm_lock:
                self._pcm_cache[key] = pcm
            return pcm
        except Exception:
            return None

    def get_existing_crowd_audio(self, part_num: int, question_text: str = "") -> Optional[Path]:
        """Instant (0ms) lookup for an already-generated crowd WAV on disk."""
        p = part_num if part_num in PART_SENTENCE_POOL else 1
        if p == 1 and question_text.strip():
            digest = hashlib.sha256(question_text.strip().encode("utf-8")).hexdigest()[:10]
            dyn_wav = self.cache_dir / f"p1_dyn_{digest}.wav"
            if dyn_wav.exists() and dyn_wav.stat().st_size > 1024:
                return dyn_wav
        live_wav = self.cache_dir / f"part{p}_crowd_live.wav"
        if live_wav.exists() and live_wav.stat().st_size > 1024:
            return live_wav
        # Fallback to any existing crowd WAV so audio starts immediately if another part is already cached
        existing = sorted(self.cache_dir.glob("*.wav"))
        for candidate in existing:
            if candidate.stat().st_size > 1024:
                return candidate
        return None

    def get_crowd_audio(
        self,
        part_num: int,
        question_text: str = "",
        duration_seconds: float = TARGET_DURATION_SECONDS,
    ) -> Optional[Path]:
        """Mix a fresh randomized ~65s multi-speaker WAV so it fills the entire response without obvious looping."""
        p = part_num if part_num in PART_SENTENCE_POOL else 1
        target_samples = int(max(15.0, duration_seconds) * CROWD_SAMPLE_RATE)

        mix = np.zeros(target_samples, dtype=np.float32)
        any_track = False
        pool = list(PART_SENTENCE_POOL[p])

        has_dyn_p1 = p == 1 and bool(question_text.strip())
        dyn_text = question_text.strip()

        for sp_idx, (voice, base_gain) in enumerate(SPEAKER_PROFILES):
            cursor = int(random.uniform(0.08 + sp_idx * 0.22, 0.45 + sp_idx * 0.35) * CROWD_SAMPLE_RATE)

            sp_sentences = list(pool)
            random.shuffle(sp_sentences)
            if has_dyn_p1:
                sp_sentences = [dyn_text] + sp_sentences

            # 2-3 clips per speaker keeps synthesis fast while providing plenty of variety across 5 speakers
            chosen_texts = sp_sentences[:2] if has_dyn_p1 else sp_sentences[:3]
            clips: List[np.ndarray] = []
            for txt in chosen_texts:
                pcm = self._get_clip_pcm(voice, txt)
                if pcm is not None and pcm.size > 0:
                    clips.append(pcm)

            if not clips:
                continue

            any_track = True
            clip_idx = 0
            while cursor < target_samples:
                pcm = clips[clip_idx % len(clips)]
                clip_idx += 1
                if clip_idx >= len(clips):
                    random.shuffle(clips)

                gain = base_gain * random.uniform(0.88, 1.12)
                end = min(target_samples, cursor + pcm.size)
                seg_len = end - cursor
                if seg_len > 0:
                    mix[cursor:end] += pcm[:seg_len] * gain

                pause_samples = int(random.uniform(0.35, 1.45) * CROWD_SAMPLE_RATE)
                cursor = end + pause_samples

        if not any_track:
            rng = np.random.default_rng()
            mix = rng.normal(0.0, 0.015, size=target_samples).astype(np.float32)
        else:
            rng = np.random.default_rng()
            mix += rng.normal(0.0, 0.004, size=target_samples).astype(np.float32)

        peak = float(np.max(np.abs(mix)))
        if peak > 0.001:
            mix = mix * (0.80 / peak)

        fade = min(int(0.2 * CROWD_SAMPLE_RATE), mix.size // 4)
        if fade > 1:
            ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
            mix[:fade] *= ramp
            mix[-fade:] *= ramp[::-1]

        if has_dyn_p1:
            digest = hashlib.sha256(dyn_text.encode("utf-8")).hexdigest()[:10]
            out_wav = self.cache_dir / f"p1_dyn_{digest}.wav"
        else:
            out_wav = self.cache_dir / f"part{p}_crowd_live.wav"

        # Write to a unique temp file then atomically replace so pygame never hits a partial file
        tmp_wav = self.cache_dir / f".tmp_{threading.get_ident()}_{random.randint(1000, 9999)}.wav"
        pcm_i16 = np.clip(mix * 32767.0, -32768, 32767).astype(np.int16)
        with wave.open(str(tmp_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(CROWD_SAMPLE_RATE)
            wf.writeframes(pcm_i16.tobytes())
        try:
            tmp_wav.replace(out_wav)
        except OSError:
            # If out_wav is currently open by pygame, return the fresh temp file instead
            return tmp_wav

        return out_wav

    def prefetch_parts_async(self, parts: List[int], part1_texts: Optional[List[str]] = None) -> None:
        """Warm up TTS clip cache in the background without ever blocking the exam timer."""
        def _worker() -> None:
            if 1 in parts and part1_texts:
                for txt in part1_texts:
                    if txt.strip():
                        try:
                            self.get_crowd_audio(1, question_text=txt)
                        except Exception:
                            pass
            for p in parts:
                if p == 1 and part1_texts:
                    continue
                try:
                    self.get_crowd_audio(p)
                except Exception:
                    pass

        threading.Thread(target=_worker, daemon=True).start()
