"""Play synthesized WAV through Arduino's Speaker peripheral in the App container."""

from __future__ import annotations

import re
import subprocess
import sys
import threading
import wave
from pathlib import Path
from typing import Any

import numpy as np
from arduino.app_peripherals.speaker import Speaker

BUFFER_FRAMES = 1024

# UNO Q LineOut route from the Media Carrier setup. The fresh image leaves
# LO_RDAC and the MultiMedia2 DMA mixer off, so Speaker accepts writes but
# nothing is audible. Snapshot every control before changing it and restore
# that exact state when playback ends.
_PLAYBACK_MIXER_ENABLE = (
    ("RX_CODEC_DMA_RX_0 Audio Mixer MultiMedia2", "1"),
    ("RX_MACRO RX0 MUX", "1"),
    ("RX INT0_1 MIX1 INP0", "RX0"),
    ("RX INT0 DEM MUX", "CLSH_DSM_OUT"),
    ("LO_RDAC Switch", "1"),
)


class PlaybackError(RuntimeError):
    """Raised when the synthesized audio cannot be played through the speaker."""


def _read_wav(file_path: str) -> tuple[np.ndarray, int, int]:
    """Return (int16 mono/stereo samples, sample rate, channels)."""
    with wave.open(file_path, "rb") as wav_file:
        channels = wav_file.getnchannels()
        width = wav_file.getsampwidth()
        rate = wav_file.getframerate()
        frames = wav_file.readframes(wav_file.getnframes())
    if width != 2:
        raise PlaybackError(f"Only 16-bit PCM WAV is supported (got {width * 8}-bit): {file_path}")
    if not frames:
        raise PlaybackError(f"WAV file contains no audio: {file_path}")
    samples = np.frombuffer(frames, dtype=np.dtype("<i2")).astype(np.int16, copy=True)
    return samples, int(rate), int(channels)


def _find_playback_card() -> int | None:
    """Find the UNO Q codec card index, or None when it is absent.

    The App container does not expose /proc/asound/cards to Docker. libasound
    (alsaaudio) still enumerates the host ALSA devices, so use it first and
    keep the proc file only as a fallback outside the container.
    """
    try:
        import alsaaudio
        for index, name in enumerate(alsaaudio.cards()):
            if name == "ArduinoImolaHPH":
                return index
    except Exception:
        pass
    try:
        cards = Path("/proc/asound/cards").read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r"^\s*(\d+)\s+\[ArduinoImolaHPH\]", cards, re.MULTILINE)
    return int(match.group(1)) if match else None


class AudioPlayback:
    """Background WAV playback with pause/resume/stop and software gain."""

    def __init__(self, device: Any = None) -> None:
        self.device = None if device in (None, "", "auto") else device
        self._condition = threading.Condition()
        self._state = "ready"
        self._paused = False
        self._volume_percent = 100
        self._generation = 0
        self._thread: threading.Thread | None = None
        self._error: BaseException | None = None
        self._mixer_lock = threading.RLock()
        self._mixer_card = 0
        self._mixer_snapshot: list[tuple[str, str]] | None = None

    def set_volume(self, percent: int) -> None:
        """Set speaker software volume in percent (0..100)."""
        self._volume_percent = max(0, min(100, int(percent)))

    def _amixer_get(self, name: str) -> str:
        try:
            result = subprocess.run(
                ["amixer", f"-c{self._mixer_card}", "cget", f"iface=MIXER,name={name}"],
                capture_output=True, text=True, timeout=5, check=False,
            )
        except Exception as exc:
            raise PlaybackError(f"Could not read the speaker mixer ({name}): {exc}") from exc
        detail = (result.stderr or result.stdout).strip()
        if result.returncode != 0:
            raise PlaybackError(f"Could not read the speaker mixer ({name}): {detail or 'amixer failed'}")
        for line in result.stdout.splitlines():
            if ": values=" in line:
                value = line.split(": values=", 1)[1].strip()
                if value:
                    return value
        raise PlaybackError(f"Could not parse the speaker mixer value for {name}: {detail or 'no values line'}")

    def _amixer_set(self, name: str, value: str) -> bool:
        try:
            result = subprocess.run(
                ["amixer", f"-c{self._mixer_card}", "cset", f"iface=MIXER,name={name}", value],
                capture_output=True, text=True, timeout=5, check=False,
            )
        except Exception as exc:
            print(f"[TTS] amixer {name} {value} failed: {exc}", file=sys.stderr, flush=True)
            return False
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            print(f"[TTS] amixer {name} {value} failed: {detail or 'amixer failed'}", file=sys.stderr, flush=True)
            return False
        return True

    def _restore_playback_mixer(self) -> None:
        with self._mixer_lock:
            snapshot = self._mixer_snapshot
            self._mixer_snapshot = None
            if snapshot is None:
                return
            for name, value in reversed(snapshot):
                self._amixer_set(name, value)

    def _enable_playback_mixer(self) -> None:
        card = _find_playback_card()
        if card is None:
            print("[TTS] UNO Q playback codec not found; skipping LineOut mixer setup", file=sys.stderr, flush=True)
            return
        with self._mixer_lock:
            self._mixer_card = card
            snapshot = [(name, self._amixer_get(name)) for name, _ in _PLAYBACK_MIXER_ENABLE]
            self._mixer_snapshot = snapshot
            for name, value in _PLAYBACK_MIXER_ENABLE:
                if not self._amixer_set(name, value):
                    self._restore_playback_mixer()
                    raise PlaybackError(f"Could not enable the speaker route ({name}={value})")

    def _wait_generation(self, generation: int) -> None:
        with self._condition:
            thread = self._thread if generation == self._generation else None
        if thread is not None:
            thread.join()
        with self._condition:
            if generation == self._generation and self._error is not None:
                error = self._error
                self._error = None
                raise PlaybackError(f"Speaker playback failed: {error}") from error

    def play_file(self, file_path: str, gain: float = 1.0, wait: bool = False) -> dict:
        """Start WAV playback in a worker thread; optional wait blocks until done."""
        samples, rate, channels = _read_wav(file_path)
        self.stop()
        if not (gain >= 0.0):
            raise ValueError("gain must be a non-negative number")
        self._enable_playback_mixer()
        try:
            with self._condition:
                self._generation += 1
                generation = self._generation
                self._error = None
                self._paused = False
                self._state = "playing"
                thread = threading.Thread(
                    target=self._worker,
                    args=(generation, samples, rate, channels, float(gain)),
                    name="sunfounder-tts-playback",
                    daemon=True,
                )
                self._thread = thread
                thread.start()
        except BaseException:
            self._restore_playback_mixer()
            raise
        if wait:
            self._wait_generation(generation)
        return {"status": "playing"}

    def _worker(self, generation: int, samples: np.ndarray, rate: int, channels: int, gain: float) -> None:
        error: BaseException | None = None
        try:
            with Speaker(
                device=self.device,
                sample_rate=rate,
                channels=channels,
                format=np.int16,
                buffer_size=BUFFER_FRAMES,
            ) as speaker:
                try:
                    speaker.volume = self._volume_percent
                except Exception:
                    pass
                step = BUFFER_FRAMES * channels
                for start in range(0, samples.size, step):
                    with self._condition:
                        while generation == self._generation and self._paused:
                            self._condition.wait()
                        if generation != self._generation:
                            return
                    chunk = samples[start:start + step]
                    if gain != 1.0:
                        scaled = np.clip(chunk.astype(np.float32) * gain, -32768, 32767)
                        chunk = scaled.astype(np.int16)
                    speaker.play(chunk)
        except BaseException as exc:  # surface device errors from a blocking say()
            error = exc
        finally:
            self._restore_playback_mixer()
            with self._condition:
                if generation == self._generation:
                    self._error = error
                    self._thread = None
                    self._state = "ready"
                    self._paused = False
                    self._condition.notify_all()

    def stop(self) -> dict:
        """Stop playback immediately. Safe when nothing is playing."""
        with self._condition:
            thread = self._thread
            if thread is None:
                self._state = "ready"
                self._paused = False
                return {"status": "ready"}
            # Invalidate the old worker before waiting so it cannot overwrite a new state.
            self._generation += 1
            self._thread = None
            self._state = "ready"
            self._paused = False
            self._condition.notify_all()
        if thread is not threading.current_thread():
            thread.join(timeout=5.0)
        return {"status": "ready"}

    def pause(self) -> dict:
        with self._condition:
            if self._thread is None:
                return {"status": "ready"}
            self._paused = True
            self._state = "paused"
            return {"status": "paused"}

    def resume(self) -> dict:
        with self._condition:
            if self._thread is None:
                return {"status": "ready"}
            self._paused = False
            self._state = "playing"
            self._condition.notify_all()
            return {"status": "playing"}

    def state(self) -> str:
        with self._condition:
            if self._thread is None:
                return "ready"
            return self._state

    @property
    def error(self) -> BaseException | None:
        with self._condition:
            return self._error
