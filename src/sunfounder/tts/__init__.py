"""SunFounder TTS Brick: online EdgeTTS or offline Espeak synthesis + App-side Speaker playback."""

from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from arduino.app_utils import Bridge

from ._playback import AudioPlayback, PlaybackError
from ._version import __version__

__all__ = ["TTS", "EdgeTTS", "Espeak", "TTSError", "PlaybackError", "__version__"]

_SERVICE = "tts"
_DEFAULT_VOICE = "en-US-AriaNeural"
_INIT_WAIT_SECONDS = 30.0
_INIT_RETRY_DELAY = 0.5
_METHOD_NOT_AVAILABLE = 2


class TTSError(RuntimeError):
    """The TTS sidecar could not synthesize or play audio."""


def _rpc(method: str, kwargs: dict | None = None, timeout: float = 120.0) -> Any:
    return Bridge.call(_SERVICE, {"_m": method, "args": [], "kwargs": kwargs or {}}, timeout=timeout)


VOICES = {
  "en-US-AriaNeural": "US female, natural",
  "en-US-AnaNeural": "US female, child",
  "en-US-ChristopherNeural": "US male, warm",
  "en-US-EricNeural": "US male, professional",
  "en-US-GuyNeural": "US male, friendly",
  "en-US-JennyNeural": "US female, cheerful",
  "en-US-MichelleNeural": "US female, confident",
  "en-US-RogerNeural": "US male, authoritative",
  "en-US-SteffanNeural": "US male, casual",
  "en-GB-RyanNeural": "UK male, natural",
  "en-GB-SoniaNeural": "UK female, natural",
  "en-GB-LibbyNeural": "UK female, friendly",
  "en-GB-MaisieNeural": "UK female, warm",
  "en-AU-NatashaNeural": "AU female, natural",
  "en-AU-WilliamNeural": "AU male, natural",
  "en-IN-NeerjaNeural": "IN female, warm",
  "en-IN-PrabhatNeural": "IN male, natural",
  "zh-CN-XiaoxiaoNeural": "CN female, natural",
  "zh-CN-YunxiNeural": "CN male, professional",
  "zh-CN-YunyangNeural": "CN male, news style",
  "zh-CN-XiaoyiNeural": "CN female, lively",
  "zh-CN-YunjianNeural": "CN male, senior",
  "zh-CN-XiaochenNeural": "CN female, warm",
  "zh-CN-XiaohanNeural": "CN female, casual",
  "zh-CN-XiaomengNeural": "CN female, young",
  "zh-TW-HsiaoChenNeural": "TW female, natural",
  "zh-TW-YunJheNeural": "TW male, natural",
  "zh-HK-HiuMaanNeural": "HK female, natural",
  "zh-HK-WanLungNeural": "HK male, natural",
  "ja-JP-NanamiNeural": "JP female, natural",
  "ja-JP-KeitaNeural": "JP male, natural",
  "ko-KR-SunHiNeural": "KR female, natural",
  "ko-KR-InJoonNeural": "KR male, natural",
  "fr-FR-DeniseNeural": "FR female, natural",
  "fr-FR-HenriNeural": "FR male, natural",
  "fr-CA-SylvieNeural": "CA female, natural",
  "fr-CA-JeanNeural": "CA male, natural",
  "de-DE-KatjaNeural": "DE female, natural",
  "de-DE-ConradNeural": "DE male, natural",
  "es-ES-ElviraNeural": "ES female, natural",
  "es-ES-AlvaroNeural": "ES male, natural",
  "es-MX-DaliaNeural": "MX female, natural",
  "es-MX-JorgeNeural": "MX male, natural",
  "it-IT-ElsaNeural": "IT female, natural",
  "it-IT-IsabellaNeural": "IT female, warm",
  "it-IT-DiegoNeural": "IT male, natural",
  "pt-BR-FranciscaNeural": "BR female, natural",
  "pt-BR-AntonioNeural": "BR male, natural",
  "pt-PT-RaquelNeural": "PT female, natural",
  "pt-PT-DuarteNeural": "PT male, natural",
  "ru-RU-SvetlanaNeural": "RU female, natural",
  "ru-RU-DmitryNeural": "RU male, natural",
  "ar-SA-ZariyahNeural": "SA female, natural",
  "ar-SA-HamedNeural": "SA male, natural",
  "hi-IN-SwaraNeural": "IN female, natural",
  "hi-IN-MadhurNeural": "IN male, natural",
  "th-TH-PremwadeeNeural": "TH female, natural",
  "th-TH-NiwatNeural": "TH male, natural",
  "vi-VN-HoaiMyNeural": "VN female, natural",
  "vi-VN-NamMinhNeural": "VN male, natural",
  "id-ID-GadisNeural": "ID female, natural",
  "id-ID-ArdiNeural": "ID male, natural",
  "nl-NL-FennaNeural": "NL female, natural",
  "nl-NL-MaartenNeural": "NL male, natural",
  "pl-PL-AgnieszkaNeural": "PL female, natural",
  "pl-PL-MarekNeural": "PL male, natural",
  "tr-TR-EmelNeural": "TR female, natural",
  "tr-TR-AhmetNeural": "TR male, natural",
  "sv-SE-SofieNeural": "SE female, natural",
  "sv-SE-MattiasNeural": "SE male, natural",
  "ms-MY-YasminNeural": "MY female, natural",
  "ms-MY-OsmanNeural": "MY male, natural",
  "fil-PH-BlessicaNeural": "PH female, natural",
  "fil-PH-AngeloNeural": "PH male, natural"
}


class EdgeTTS:
    """Microsoft Edge TTS (free cloud service) with App-side speaker playback.

    Compatible with the course API: set_voice, set_volume, set_gain, say,
    play_audio, pause_audio, resume_audio, stop_audio, get_playback_state.
    """

    def __init__(self, voice: str | None = None, gain: float = 1.0,
                 speaker: Any = None, *args: Any, **kwargs: Any) -> None:
        if voice is None:
            voice = os.environ.get("TTS_VOICE", "").strip() or _DEFAULT_VOICE
        self._voice = str(voice)
        self._gain = float(gain)
        if speaker is None:
            speaker = os.environ.get("TTS_SPEAKER", "").strip() or None
        if isinstance(speaker, str) and speaker.lower() == "auto":
            speaker = None
        self._speaker = speaker
        self._backend_ready = False
        self._init_lock = threading.Lock()
        self._playback = AudioPlayback(device=speaker)
        # Preserve the legacy 0..124 native volume scale of the old Brick.
        self._volume = 124
        self._playback.set_volume(100)
        self._fallback_enabled = True

    # -- sidecar ----------------------------------------------------------

    def _ensure_backend(self) -> None:
        if self._backend_ready:
            return
        with self._init_lock:
            if self._backend_ready:
                return
            deadline = time.monotonic() + _INIT_WAIT_SECONDS
            while True:
                try:
                    _rpc("__init__", timeout=15.0)
                    self._backend_ready = True
                    return
                except Exception as exc:
                    retryable = (
                        getattr(exc, "code", None) == _METHOD_NOT_AVAILABLE
                        or isinstance(exc, (ConnectionError, TimeoutError))
                    )
                    if not retryable or time.monotonic() >= deadline:
                        raise TTSError(
                            "The SunFounder TTS sidecar did not become ready. "
                            f"Last error: {exc}"
                        ) from exc
                    time.sleep(_INIT_RETRY_DELAY)

    def _synthesize(self, text: str) -> str:
        self._ensure_backend()
        try:
            response = _rpc("synthesize", kwargs={"engine": "edge", "text": text, "voice": self._voice})
        except Exception as exc:
            raise TTSError(f"TTS sidecar request failed: {exc}") from exc
        if not isinstance(response, dict) or response.get("status") != "ok":
            detail = response.get("error") if isinstance(response, dict) else response
            raise TTSError(str(detail or "TTS sidecar returned no audio"))
        file_path = str(response.get("path", ""))
        if not file_path or not os.path.exists(file_path):
            raise TTSError(f"TTS sidecar reported a missing audio file: {file_path!r}")
        return file_path

    # -- synthesis / playback --------------------------------------------

    def tts(self, text: str, file_path: str) -> None:
        """Synthesize text to a WAV file accessible from the App container."""
        source = self._synthesize(text)
        try:
            destination = Path(file_path)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        finally:
            try:
                os.remove(source)
            except OSError:
                pass

    def say(self, text: str, gain: float | None = None) -> None:
        """Synthesize and play text synchronously through the speaker.

        EdgeTTS tries Microsoft's online service first. If synthesis or
        playback raises, it logs a warning and falls back to the local Espeak
        engine (the original SunFounder TTS behavior). ``tts()`` stays an
        explicit EdgeTTS-only file-synthesis call.
        """
        if gain is not None:
            self._gain = float(gain)
        try:
            source = self._synthesize(text)
            try:
                self._playback.play_file(source, gain=self._gain, wait=True)
            finally:
                try:
                    os.remove(source)
                except OSError:
                    pass
        except Exception as exc:
            if not self._fallback_enabled:
                raise
            print(f"[TTS] EdgeTTS failed ({exc}); falling back to local Espeak.", flush=True)
            try:
                fallback = Espeak(gain=self._gain, speaker=self._speaker)
                fallback.set_volume(self._volume)
                fallback.say(text)
            except Exception as fallback_exc:
                raise TTSError(f"EdgeTTS failed ({exc}); Espeak fallback also failed: {fallback_exc}") from fallback_exc

    def play_audio(self, file_path: str) -> dict:
        """Play an uncompressed 16-bit PCM WAV file asynchronously."""
        self._playback.play_file(os.fspath(file_path), gain=1.0, wait=False)
        return {"status": "playing"}

    def pause_audio(self) -> dict:
        return self._playback.pause()

    def resume_audio(self) -> dict:
        return self._playback.resume()

    def stop_audio(self) -> dict:
        return self._playback.stop()

    def get_playback_state(self) -> str:
        return self._playback.state()

    # -- settings ---------------------------------------------------------

    def set_voice(self, voice: str) -> None:
        if not isinstance(voice, str) or not voice.strip():
            raise ValueError("voice must be a non-empty Edge TTS voice short name")
        self._voice = voice.strip()

    def set_gain(self, gain: float) -> None:
        self._gain = float(gain)

    def set_volume(self, value: int) -> None:
        """Set output volume. Keeps the legacy native range 0..124."""
        self._volume = max(0, min(124, int(value)))
        self._playback.set_volume(round(self._volume * 100 / 124))

    def get_volume(self) -> int:
        return self._volume

    @staticmethod
    def available_voices() -> dict:
        """Return the common Edge TTS voices supported by this Brick."""
        return dict(VOICES)



# Common eSpeak language/voice codes. The installed espeak binary also accepts
# any other code returned by `espeak --voices` inside the sidecar.
ESPEAK_VOICES = {
    "en": "English", "en-us": "English (US)", "en-gb": "English (UK)",
    "zh": "Mandarin Chinese", "zh-yue": "Cantonese", "fr": "French",
    "de": "German", "es": "Spanish", "it": "Italian", "pt": "Portuguese",
    "pt-br": "Portuguese (Brazil)", "ru": "Russian", "ja": "Japanese",
    "ko": "Korean", "ar": "Arabic", "hi": "Hindi", "nl": "Dutch",
    "pl": "Polish", "tr": "Turkish", "sv": "Swedish",
}


def _espeak_int(name: str, value: int, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name} should be an integer from {low} to {high}, not {value!r}")
    return value


class Espeak(EdgeTTS):
    """Offline local eSpeak synthesis with the same Speaker playback methods as EdgeTTS.

    Unlike EdgeTTS, this engine calls the local ``espeak`` binary in the sidecar
    and sends no text to any network service. ``voice`` is an eSpeak language code
    such as ``en``, ``en-us`` or ``zh``; ``lang=`` is accepted as a legacy alias.
    """

    def __init__(self, voice: str | None = None, speed: int = 175, pitch: int = 50,
                 amp: int = 100, gap: int = 5, gain: float = 1.0, speaker: Any = None,
                 lang: str | None = None) -> None:
        if lang is not None:
            voice = lang
        if voice is None:
            voice = "en"
        if not isinstance(voice, str) or not voice.strip():
            raise ValueError("voice must be a non-empty eSpeak language code, e.g. en or zh")
        super().__init__(voice=voice.strip(), gain=gain, speaker=speaker)
        self._speed = _espeak_int("speed", speed, 80, 260)
        self._pitch = _espeak_int("pitch", pitch, 0, 99)
        self._amp = _espeak_int("amp", amp, 0, 200)
        self._gap = _espeak_int("gap", gap, 0, 200)
        self._fallback_enabled = False

    def _synthesize(self, text: str) -> str:
        self._ensure_backend()
        try:
            response = _rpc("synthesize", kwargs={
                "engine": "espeak",
                "text": text,
                "voice": self._voice,
                "speed": self._speed,
                "pitch": self._pitch,
                "amp": self._amp,
                "gap": self._gap,
            })
        except Exception as exc:
            raise TTSError(f"TTS sidecar request failed: {exc}") from exc
        if not isinstance(response, dict) or response.get("status") != "ok":
            detail = response.get("error") if isinstance(response, dict) else response
            raise TTSError(str(detail or "TTS sidecar returned no audio"))
        file_path = str(response.get("path", ""))
        if not file_path or not os.path.exists(file_path):
            raise TTSError(f"TTS sidecar reported a missing audio file: {file_path!r}")
        return file_path

    def set_voice(self, voice: str) -> None:
        if not isinstance(voice, str) or not voice.strip():
            raise ValueError("voice must be a non-empty eSpeak language code, e.g. en or zh")
        self._voice = voice.strip()

    def set_speed(self, speed: int) -> None:
        """Set eSpeak speaking speed (80..260 words per minute)."""
        self._speed = _espeak_int("speed", speed, 80, 260)

    def set_pitch(self, pitch: int) -> None:
        """Set eSpeak pitch (0..99)."""
        self._pitch = _espeak_int("pitch", pitch, 0, 99)

    def set_amp(self, amp: int) -> None:
        """Set eSpeak amplitude (0..200)."""
        self._amp = _espeak_int("amp", amp, 0, 200)

    def set_gap(self, gap: int) -> None:
        """Set the eSpeak word gap (0..200)."""
        self._gap = _espeak_int("gap", gap, 0, 200)

    @staticmethod
    def available_voices() -> dict:
        """Return common eSpeak language codes supported by the local engine."""
        return dict(ESPEAK_VOICES)


# The old course API calls the default Edge engine `EdgeTTS` or `TTS`.
TTS = EdgeTTS
