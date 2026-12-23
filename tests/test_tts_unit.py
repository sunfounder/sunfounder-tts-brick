"""Unit tests for the App-side TTS playback/synthesis flow (no board required)."""

import os
import sys
import tempfile
import time
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

# Stub the small Arduino runtime surface that this brick imports at module load.
arduino = types.ModuleType("arduino")
app_utils = types.ModuleType("arduino.app_utils")
class FakeBridge:
    script = None
    calls = []
    @staticmethod
    def call(service, payload, timeout=None):
        FakeBridge.calls.append((service, payload, timeout))
        return FakeBridge.script(service, payload, timeout) if FakeBridge.script else {"status": "ok"}
app_utils.Bridge = FakeBridge
peripherals = types.ModuleType("arduino.app_peripherals")
speaker_mod = types.ModuleType("arduino.app_peripherals.speaker")
class FakeSpeaker:
    instances = []
    fail_play = None
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.volume = 100
        self.chunks = []
        self.entered = False
        self.exited = False
        FakeSpeaker.instances.append(self)
    def __enter__(self):
        self.entered = True
        return self
    def __exit__(self, *exc):
        self.exited = True
        return False
    def play(self, chunk):
        if FakeSpeaker.fail_play:
            raise FakeSpeaker.fail_play
        self.chunks.append(np.array(chunk, copy=True))
speaker_mod.Speaker = FakeSpeaker
sys.modules["arduino"] = arduino
sys.modules["arduino.app_utils"] = app_utils
sys.modules["arduino.app_peripherals"] = peripherals
sys.modules["arduino.app_peripherals.speaker"] = speaker_mod
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sunfounder.tts import EdgeTTS, TTSError, PlaybackError  # noqa: E402
from sunfounder.tts._playback import AudioPlayback  # noqa: E402


def make_wav(samples, rate=16000, channels=1):
    fd, name = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    flat = np.asarray(samples, dtype=np.int16).reshape(-1)
    with wave.open(name, "wb") as f:
        f.setnchannels(channels)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(flat.tobytes())
    return name


class TtsUnitTests(unittest.TestCase):
    def setUp(self):
        FakeSpeaker.instances.clear()
        FakeSpeaker.fail_play = None
        FakeBridge.calls.clear()
        FakeBridge.script = None

    def test_play_wav_through_speaker_with_gain(self):
        samples = np.array([1000, -1000, 2000, -2000], dtype=np.int16)
        path = make_wav(samples)
        try:
            playback = AudioPlayback()
            playback.set_volume(50)
            playback.play_file(path, gain=0.5, wait=True)
            self.assertEqual(playback.state(), "ready")
            self.assertEqual(len(FakeSpeaker.instances), 1)
            speaker = FakeSpeaker.instances[0]
            self.assertEqual(speaker.kwargs["sample_rate"], 16000)
            self.assertEqual(speaker.kwargs["channels"], 1)
            self.assertEqual(speaker.volume, 50)
            self.assertTrue(speaker.entered and speaker.exited)
            played = np.concatenate(speaker.chunks)
            np.testing.assert_array_equal(played, np.array([500, -500, 1000, -1000], dtype=np.int16))
        finally:
            os.remove(path)

    def test_playback_error_surfaces_from_waiting_call(self):
        path = make_wav(np.zeros(128, dtype=np.int16))
        try:
            FakeSpeaker.fail_play = RuntimeError("no speaker route")
            with self.assertRaises(PlaybackError):
                AudioPlayback().play_file(path, wait=True)
        finally:
            os.remove(path)

    def test_say_synthesizes_plays_and_cleans_temp_wav(self):
        samples = np.arange(64, dtype=np.int16)
        path = make_wav(samples)
        def script(service, payload, timeout):
            method = payload["_m"]
            if method == "__init__":
                return {"status": "ok"}
            if method == "synthesize":
                self.assertEqual(payload["kwargs"]["engine"], "edge")
                self.assertEqual(payload["kwargs"]["voice"], "en-US-JennyNeural")
                self.assertEqual(payload["kwargs"]["text"], "hello")
                return {"status": "ok", "path": path, "format": "wav"}
            raise AssertionError(method)
        FakeBridge.script = script
        tts = EdgeTTS(voice="en-US-JennyNeural")
        tts.say("hello")
        self.assertFalse(os.path.exists(path))
        self.assertTrue(FakeSpeaker.instances)
        self.assertEqual(FakeSpeaker.instances[-1].chunks[0].size, 64)
        self.assertEqual(FakeSpeaker.instances[-1].kwargs["device"], None)

    def test_sidecar_init_retry_then_success(self):
        class RpcUnavailable(Exception):
            code = 2
        attempts = []
        def script(service, payload, timeout):
            attempts.append(payload["_m"])
            if len(attempts) == 1:
                raise RpcUnavailable("method tts not ready")
            return {"status": "ok"}
        FakeBridge.script = script
        tts = EdgeTTS()
        with patch("sunfounder.tts.time.sleep", return_value=None):
            tts._ensure_backend()
        self.assertEqual(attempts, ["__init__", "__init__"])

    def test_tts_errors_are_clear_and_no_fake_success(self):
        FakeBridge.script = lambda service, payload, timeout: {"status": "error", "error": "Edge TTS synthesis failed: offline"}
        tts = EdgeTTS()
        tts._backend_ready = True
        with self.assertRaises(TTSError) as caught:
            tts.say("hello")
        self.assertIn("offline", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
