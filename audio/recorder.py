from __future__ import annotations

import threading
import wave
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import numpy as np

try:
    import sounddevice as sd
except Exception:
    sd = None


class MicRecorder:
    """Records microphone input to 16kHz 16-bit mono WAV files with live RMS volume callback."""

    def __init__(
        self,
        sample_rate: int = 16000,
        device_index: Optional[int] = None,
        on_level: Optional[Callable[[float], None]] = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.device_index = device_index
        self.on_level = on_level

        self._stream = None
        self._frames: List[np.ndarray] = []
        self._lock = threading.Lock()
        self._output_path: Optional[Path] = None
        self._is_recording = False
        self._is_monitoring = False

    @staticmethod
    def list_input_devices() -> List[Tuple[Optional[int], str]]:
        devices: List[Tuple[Optional[int], str]] = [(None, "기본 마이크 (시스템 기본값)")]
        if sd is None:
            return devices
        try:
            for idx, dev in enumerate(sd.query_devices()):
                if dev.get("max_input_channels", 0) > 0:
                    name = str(dev.get("name", f"Input {idx}"))
                    devices.append((idx, f"[{idx}] {name}"))
        except Exception:
            pass
        return devices

    @property
    def is_recording(self) -> bool:
        return self._is_recording

    def set_device(self, device_index: Optional[int]) -> None:
        self.device_index = device_index

    def _audio_callback(self, indata, frames, time_info, status) -> None:
        if self._is_recording:
            with self._lock:
                self._frames.append(indata.copy())
        if self.on_level is not None:
            try:
                rms = float(np.sqrt(np.mean(indata.astype(np.float32) ** 2)))
                level = min(1.0, rms * 6.0)
                self.on_level(level)
            except Exception:
                pass

    def start_monitor(self) -> bool:
        """Start live mic level monitoring without saving to a file."""
        if sd is None:
            return False
        self.stop_monitor()
        try:
            self._is_monitoring = True
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                device=self.device_index,
                callback=self._audio_callback,
            )
            self._stream.start()
            return True
        except Exception:
            self._is_monitoring = False
            self._stream = None
            return False

    def stop_monitor(self) -> None:
        self._is_monitoring = False
        if not self._is_recording and self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def start_recording(self, output_path: Path) -> bool:
        if sd is None:
            return False
        self.stop_monitor()
        self._output_path = Path(output_path)
        self._output_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._frames = []
        self._is_recording = True
        try:
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                device=self.device_index,
                callback=self._audio_callback,
            )
            self._stream.start()
            return True
        except Exception:
            self._is_recording = False
            self._stream = None
            return False

    def stop_recording(self) -> Optional[Path]:
        was_recording = self._is_recording
        self._is_recording = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

        if self.on_level is not None:
            try:
                self.on_level(0.0)
            except Exception:
                pass

        if not was_recording or self._output_path is None:
            return None

        with self._lock:
            chunks = list(self._frames)
            self._frames = []

        if chunks:
            audio_f32 = np.concatenate(chunks, axis=0).flatten()
        else:
            audio_f32 = np.zeros(int(self.sample_rate * 0.2), dtype=np.float32)

        audio_i16 = np.clip(audio_f32, -1.0, 1.0)
        audio_i16 = (audio_i16 * 32767.0).astype(np.int16)

        with wave.open(str(self._output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(audio_i16.tobytes())

        return self._output_path
