"""Synthesis-only TTS engines for the sidecar (no audio devices or playback here)."""

from __future__ import annotations

import asyncio
import os
import subprocess
import uuid
from pathlib import Path

OUTPUT_DIR = Path(os.environ.get("TTS_OUTPUT_DIR", "/app/audio_output"))


class SynthesisError(RuntimeError):
    """Raised when a TTS engine cannot produce an audio file."""


def _new_output_path() -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR / f"tts_{uuid.uuid4().hex}.wav"


def _run_sox(source: Path, destination: Path) -> None:
    try:
        result = subprocess.run(
            ["sox", str(source), "-b", "16", "-c", "1", "-r", "24000", str(destination)],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except Exception as exc:
        destination.unlink(missing_ok=True)
        raise SynthesisError(f"Could not run sox to decode TTS audio: {exc}") from exc
    if result.returncode != 0:
        destination.unlink(missing_ok=True)
        detail = (result.stderr or result.stdout).strip()
        raise SynthesisError(f"sox could not convert TTS audio: {detail or 'sox failed'}")


def synthesize_edge(text: str, voice: str) -> Path:
    """Generate a 16-bit mono WAV with Microsoft Edge TTS (requires network)."""
    if not isinstance(text, str) or not text.strip():
        raise SynthesisError("text must not be empty")
    import edge_tts

    output = _new_output_path()
    mp3 = output.with_suffix(".mp3")
    loop = asyncio.new_event_loop()
    try:
        communicate = edge_tts.Communicate(text, voice)
        loop.run_until_complete(communicate.save(str(mp3)))
        _run_sox(mp3, output)
    except SynthesisError:
        raise
    except Exception as exc:
        output.unlink(missing_ok=True)
        raise SynthesisError(f"Edge TTS synthesis failed: {exc}") from exc
    finally:
        mp3.unlink(missing_ok=True)
        loop.close()
    return output


def synthesize_espeak(text: str, voice: str = "en", speed: int = 175, pitch: int = 50, amp: int = 100, gap: int = 5) -> Path:
    """Generate a WAV locally with the espeak synthesizer. No network is used."""
    if not isinstance(text, str) or not text.strip():
        raise SynthesisError("text must not be empty")
    output = _new_output_path()
    command = ["espeak", "-v", str(voice), f"-s{int(speed)}", f"-p{int(pitch)}", f"-a{int(amp)}", f"-g{int(gap)}", "-w", str(output), "--", text]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    except Exception as exc:
        output.unlink(missing_ok=True)
        raise SynthesisError(f"Could not run espeak: {exc}") from exc
    if result.returncode != 0 or result.stderr.strip():
        output.unlink(missing_ok=True)
        detail = (result.stderr or result.stdout).strip()
        raise SynthesisError(f"espeak synthesis failed: {detail or 'espeak failed'}")
    if not output.exists() or output.stat().st_size == 0:
        output.unlink(missing_ok=True)
        raise SynthesisError("espeak did not produce an audio file")
    return output
