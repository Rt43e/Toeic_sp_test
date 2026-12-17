from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Optional

import pygame


class AudioPlayer:
    """Plays TTS audio (MP3/WAV), user recordings, and exam beep tones using pygame.mixer."""

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._volume = 0.85
        self._crowd_volume = 0.35
        self._crowd_channel = None
        self._crowd_sound = None
        self._initialized = False
        self._beep_start_path = self.cache_dir / "beep_start.wav"
        self._beep_end_path = self.cache_dir / "beep_end.wav"
        self._ensure_beeps()
        self._init_mixer()

    def _init_mixer(self) -> None:
        if self._initialized:
            return
        try:
            pygame.mixer.init(frequency=24000, size=-16, channels=1, buffer=1024)
            pygame.mixer.set_num_channels(8)
            pygame.mixer.set_reserved(2)  # Channel 0: beeps, Channel 1: crowd noise
            pygame.mixer.music.set_volume(self._volume)
            self._initialized = True
        except Exception:
            self._initialized = False

    def _ensure_beeps(self) -> None:
        if not self._beep_start_path.exists():
            self._generate_tone_wav(self._beep_start_path, freq=880.0, duration_s=0.18, volume=0.45)
        if not self._beep_end_path.exists():
            self._generate_tone_wav(self._beep_end_path, freq=620.0, duration_s=0.22, volume=0.40)

    @staticmethod
    def _generate_tone_wav(path: Path, freq: float, duration_s: float, volume: float = 0.4) -> None:
        sr = 24000
        n_samples = int(sr * duration_s)
        fade_len = min(int(sr * 0.015), n_samples // 4)
        frames = bytearray()
        for i in range(n_samples):
            env = 1.0
            if i < fade_len:
                env = i / max(1, fade_len)
            elif i > n_samples - fade_len:
                env = (n_samples - i) / max(1, fade_len)
            sample = int(32767 * volume * env * math.sin(2.0 * math.pi * freq * i / sr))
            frames.extend(struct.pack("<h", sample))
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(bytes(frames))

    @property
    def volume(self) -> float:
        return self._volume

    def set_volume(self, value: float) -> None:
        self._volume = max(0.0, min(1.0, float(value)))
        if self._initialized:
            try:
                pygame.mixer.music.set_volume(self._volume)
            except Exception:
                pass

    @property
    def crowd_volume(self) -> float:
        return self._crowd_volume

    def set_crowd_volume(self, value: float) -> None:
        self._crowd_volume = max(0.0, min(1.0, float(value)))
        if self._initialized and self._crowd_channel is not None:
            try:
                self._crowd_channel.set_volume(self._crowd_volume)
            except Exception:
                pass

    def start_crowd_noise(self, wav_path: Path) -> bool:
        if not self._initialized:
            self._init_mixer()
        if not self._initialized or not Path(wav_path).exists():
            return False
        self.stop_crowd_noise()
        try:
            snd = pygame.mixer.Sound(str(wav_path))
            snd.set_volume(1.0)
            ch = pygame.mixer.Channel(1)
            ch.set_volume(self._crowd_volume)
            ch.play(snd, loops=-1)
            self._crowd_sound = snd
            self._crowd_channel = ch
            return True
        except Exception:
            return False

    def pause_crowd_noise(self) -> None:
        if self._crowd_channel is not None:
            try:
                self._crowd_channel.pause()
            except Exception:
                pass

    def unpause_crowd_noise(self) -> None:
        if self._crowd_channel is not None:
            try:
                self._crowd_channel.unpause()
            except Exception:
                pass

    def stop_crowd_noise(self) -> None:
        if self._crowd_channel is not None:
            try:
                self._crowd_channel.stop()
            except Exception:
                pass
            self._crowd_channel = None
        self._crowd_sound = None

    def play_beep(self, kind: str = "start") -> None:
        if not self._initialized:
            return
        path = self._beep_start_path if kind == "start" else self._beep_end_path
        try:
            snd = pygame.mixer.Sound(str(path))
            snd.set_volume(self._volume)
            pygame.mixer.Channel(0).play(snd)
        except Exception:
            pass

    def play_file(self, audio_path: Path) -> bool:
        if not self._initialized:
            self._init_mixer()
        if not self._initialized or not Path(audio_path).exists():
            return False
        try:
            pygame.mixer.music.load(str(audio_path))
            pygame.mixer.music.set_volume(self._volume)
            pygame.mixer.music.play()
            return True
        except Exception:
            return False

    def is_playing(self) -> bool:
        if not self._initialized:
            return False
        try:
            return bool(pygame.mixer.music.get_busy())
        except Exception:
            return False

    def pause(self) -> None:
        if self._initialized:
            try:
                pygame.mixer.music.pause()
            except Exception:
                pass

    def unpause(self) -> None:
        if self._initialized:
            try:
                pygame.mixer.music.unpause()
            except Exception:
                pass

    def stop(self) -> None:
        self.stop_crowd_noise()
        if self._initialized:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass

    def close(self) -> None:
        if self._initialized:
            try:
                pygame.mixer.quit()
            except Exception:
                pass
            self._initialized = False
