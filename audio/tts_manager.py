from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from typing import Dict, Optional

try:
    import edge_tts
except Exception:
    edge_tts = None


AVAILABLE_EN_VOICES: Dict[str, str] = {
    "en-US-AriaNeural": "미국 여성 (Aria - 추천)",
    "en-US-GuyNeural": "미국 남성 (Guy)",
    "en-US-JennyNeural": "미국 여성 (Jenny)",
    "en-GB-SoniaNeural": "영국 여성 (Sonia)",
    "en-GB-RyanNeural": "영국 남성 (Ryan)",
    "en-AU-NatashaNeural": "호주 여성 (Natasha)",
}

DEFAULT_EN_VOICE = "en-US-AriaNeural"
DEFAULT_KO_VOICE = "ko-KR-SunHiNeural"


class TTSManager:
    """Synthesizes speech using free Microsoft edge-tts with local caching and Windows SAPI5 fallback."""

    def __init__(self, cache_dir: Path, default_voice: str = DEFAULT_EN_VOICE) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.default_voice = default_voice

    def set_voice(self, voice: str) -> None:
        self.default_voice = voice

    def _cache_key(self, text: str, voice: str) -> str:
        digest = hashlib.sha256(f"{voice}::{text}".encode("utf-8")).hexdigest()[:20]
        return digest

    def synthesize(self, text: str, voice: Optional[str] = None) -> Optional[Path]:
        clean_text = text.strip()
        if not clean_text:
            return None
        chosen_voice = voice or self.default_voice
        key = self._cache_key(clean_text, chosen_voice)

        mp3_path = self.cache_dir / f"{key}.mp3"
        if mp3_path.exists() and mp3_path.stat().st_size > 256:
            return mp3_path

        # 1st choice: edge-tts (free high-quality Neural TTS)
        if edge_tts is not None:
            try:
                self._run_edge_tts(clean_text, chosen_voice, mp3_path)
                if mp3_path.exists() and mp3_path.stat().st_size > 256:
                    return mp3_path
            except Exception:
                if mp3_path.exists():
                    try:
                        mp3_path.unlink()
                    except Exception:
                        pass

        # 2nd choice: Windows SAPI5 offline fallback
        wav_path = self.cache_dir / f"{key}_sapi.wav"
        if wav_path.exists() and wav_path.stat().st_size > 256:
            return wav_path
        if self._run_sapi_tts(clean_text, wav_path):
            return wav_path

        return None

    @staticmethod
    def _run_edge_tts(text: str, voice: str, out_path: Path) -> None:
        async def _save() -> None:
            communicate = edge_tts.Communicate(text=text, voice=voice)
            await communicate.save(str(out_path))

        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_save())
        finally:
            loop.close()

    @staticmethod
    def _run_sapi_tts(text: str, out_path: Path) -> bool:
        try:
            import pythoncom
            import win32com.client

            pythoncom.CoInitialize()
            try:
                speaker = win32com.client.Dispatch("SAPI.SpVoice")
                stream = win32com.client.Dispatch("SAPI.SpFileStream")
                # SSFMCreateForWrite = 3
                stream.Open(str(out_path), 3)
                speaker.AudioOutputStream = stream
                speaker.Speak(text)
                stream.Close()
                return out_path.exists() and out_path.stat().st_size > 256
            finally:
                pythoncom.CoUninitialize()
        except Exception:
            return False
