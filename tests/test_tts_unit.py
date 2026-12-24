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

from sunfounder.tts import EdgeTTS, Espeak, TTSError, PlaybackError  # noqa: E402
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



    def test_unoq_playback_mixer_is_enabled_and_snapshot_restored(self):
        from types import SimpleNamespace
        initial = {
            "RX_CODEC_DMA_RX_0 Audio Mixer MultiMedia2": "off",
            "RX_MACRO RX0 MUX": "1",
            "RX INT0_1 MIX1 INP0": "5",
            "RX INT0 DEM MUX": "1",
            "LO_RDAC Switch": "off",
        }
        state = dict(initial)
        calls = []
        class FakeMixer:
            def run(self, args, **kwargs):
                calls.append(args)
                name = args[3].split("name=", 1)[1]
                if args[2] == "cget":
                    return SimpleNamespace(returncode=0, stdout=f"  : values={state[name]}\n", stderr="")
                state[name] = args[4]
                return SimpleNamespace(returncode=0, stdout="", stderr="")
        path = make_wav(np.array([100, 200, 300], dtype=np.int16))
        try:
            fake = FakeMixer()
            with patch("sunfounder.tts._playback._find_playback_card", return_value=0), patch("sunfounder.tts._playback.subprocess.run", fake.run):
                playback = AudioPlayback()
                playback.play_file(path, wait=True)
            self.assertEqual(state, initial)
            cset = [c for c in calls if c[2] == "cset"]
            self.assertEqual(len(cset), 10)
            self.assertIn("LO_RDAC Switch", [c[3].split("name=", 1)[1] for c in cset])
        finally:
            os.remove(path)

    def test_playback_mixer_restores_when_speaker_fails(self):
        from types import SimpleNamespace
        initial = {"RX_CODEC_DMA_RX_0 Audio Mixer MultiMedia2": "off", "RX_MACRO RX0 MUX": "1", "RX INT0_1 MIX1 INP0": "5", "RX INT0 DEM MUX": "1", "LO_RDAC Switch": "off"}
        state = dict(initial)
        class FakeMixer:
            def run(self, args, **kwargs):
                name = args[3].split("name=", 1)[1]
                if args[2] == "cget":
                    return SimpleNamespace(returncode=0, stdout=f"  : values={state[name]}\n", stderr="")
                state[name] = args[4]
                return SimpleNamespace(returncode=0, stdout="", stderr="")
        path = make_wav(np.zeros(64, dtype=np.int16))
        FakeSpeaker.fail_play = RuntimeError("speaker writes failed")
        try:
            with patch("sunfounder.tts._playback._find_playback_card", return_value=0), patch("sunfounder.tts._playback.subprocess.run", FakeMixer().run):
                with self.assertRaises(PlaybackError):
                    AudioPlayback().play_file(path, wait=True)
            self.assertEqual(state, initial)
        finally:
            os.remove(path)


    def test_espeak_offline_engine_sends_tuning_and_plays(self):
        path = make_wav(np.arange(32, dtype=np.int16))
        captured = {}
        def script(service, payload, timeout):
            if payload["_m"] == "__init__":
                return {"status": "ok"}
            captured.update(payload["kwargs"])
            return {"status": "ok", "path": path, "format": "wav"}
        FakeBridge.script = script
        tts = Espeak(lang="zh", speed=160, pitch=44, amp=90, gap=3)
        tts.set_speed(150)
        tts.set_pitch(40)
        tts.set_amp(80)
        tts.set_gap(7)
        tts.say("离线测试")
        self.assertEqual(captured, {"engine": "espeak", "text": "离线测试", "voice": "zh",
                                    "speed": 150, "pitch": 40, "amp": 80, "gap": 7})
        self.assertEqual(FakeSpeaker.instances[-1].chunks[0].size, 32)
        self.assertFalse(os.path.exists(path))

    def test_espeak_controls_validate_ranges(self):
        tts = Espeak()
        for method, value in [("set_speed", 79), ("set_speed", 261), ("set_pitch", -1),
                               ("set_amp", 201), ("set_gap", 201)]:
            with self.assertRaises(ValueError):
                getattr(tts, method)(value)
        for kwargs in ({"speed": 79}, {"pitch": 100}, {"amp": -1}, {"gap": 201}, {"voice": ""}):
            with self.assertRaises(ValueError):
                Espeak(**kwargs)
        tts.set_voice("en-us")
        self.assertIn("en", Espeak.available_voices())



    def test_espeak_sidecar_command_includes_gap_and_returns_wav(self):
        from sunfounder.tts import _engine
        with tempfile.TemporaryDirectory() as tmp:
            cmd_seen = {}
            def fake_run(cmd, **kwargs):
                cmd_seen["cmd"] = cmd
                Path(cmd[cmd.index("-w") + 1]).write_bytes(b"RIFF-sample")
                return types.SimpleNamespace(returncode=0, stdout="", stderr="")
            with patch.object(_engine, "OUTPUT_DIR", Path(tmp)), patch.object(_engine.subprocess, "run", fake_run):
                path = _engine.synthesize_espeak("hello", voice="en-us", speed=160, pitch=44, amp=90, gap=7)
            self.assertTrue(path.exists())
            cmd = cmd_seen["cmd"]
            self.assertEqual(cmd[0], "espeak")
            self.assertEqual(cmd[1:3], ["-v", "en-us"])
            for item in ("-s160", "-p44", "-a90", "-g7"):
                self.assertIn(item, cmd)
            self.assertEqual(cmd[-1], "hello")



    def test_edge_say_failure_falls_back_to_local_espeak(self):
        espeak_path = make_wav(np.arange(24, dtype=np.int16))
        engines = []
        def script(service, payload, timeout):
            if payload["_m"] == "__init__":
                return {"status": "ok"}
            kwargs = payload["kwargs"]
            engines.append(kwargs["engine"])
            if kwargs["engine"] == "edge":
                return {"status": "error", "error": "Edge service unreachable (no Internet)"}
            return {"status": "ok", "path": espeak_path, "format": "wav"}
        FakeBridge.script = script
        tts = EdgeTTS()
        tts.set_volume(62)
        tts.say("hello offline")
        self.assertEqual(engines, ["edge", "espeak"])
        self.assertEqual(len(FakeSpeaker.instances), 1)
        self.assertEqual(FakeSpeaker.instances[0].volume, 50)
        self.assertEqual(FakeSpeaker.instances[0].chunks[0].size, 24)
        self.assertFalse(os.path.exists(espeak_path))

    def test_explicit_espeak_failure_does_not_recurse_or_fall_back(self):
        engines = []
        def script(service, payload, timeout):
            if payload["_m"] == "__init__":
                return {"status": "ok"}
            engines.append(payload["kwargs"]["engine"])
            return {"status": "error", "error": "espeak binary failed"}
        FakeBridge.script = script
        with self.assertRaises(TTSError) as caught:
            Espeak().say("hello")
        self.assertEqual(engines, ["espeak"])
        self.assertIn("espeak binary failed", str(caught.exception))



    def test_find_playback_card_uses_alsaaudio_inside_app_container(self):
        from sunfounder.tts._playback import _find_playback_card
        fake_alsa = types.ModuleType("alsaaudio")
        fake_alsa.cards = lambda: ["USB Audio", "ArduinoImolaHPH"]
        with patch.dict(sys.modules, {"alsaaudio": fake_alsa}):
            self.assertEqual(_find_playback_card(), 1)



if __name__ == "__main__":
    unittest.main()
