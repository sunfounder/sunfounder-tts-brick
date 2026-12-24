"""TTS sidecar entrypoint: registers a small allowlisted Bridge RPC handler."""

import os
import sys
import time
import traceback

# Work both as an image entrypoint and from an installed brick directory.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from arduino.app_utils import Bridge

from sunfounder.tts._engine import SynthesisError, synthesize_edge, synthesize_espeak

_ALLOWED_METHODS = {"synthesize"}


def handle(params):
    """Only synthesize; playback happens in the App container via Speaker."""
    method = params.get("_m")
    if method == "__init__":
        return {"status": "ok"}
    if method not in _ALLOWED_METHODS:
        return {"status": "error", "error": f"method not allowed: {method}"}
    kwargs = params.get("kwargs", {})
    try:
        text = kwargs.get("text", "")
        engine = kwargs.get("engine", "edge")
        if engine == "edge":
            path = synthesize_edge(text, kwargs.get("voice", "en-US-AriaNeural"))
        elif engine == "espeak":
            path = synthesize_espeak(
                text,
                voice=kwargs.get("voice", "en"),
                speed=kwargs.get("speed", 175),
                pitch=kwargs.get("pitch", 50),
                amp=kwargs.get("amp", 100),
                gap=kwargs.get("gap", 5),
            )
        else:
            return {"status": "error", "error": f"unsupported TTS engine: {engine}"}
    except (SynthesisError, ValueError) as exc:
        return {"status": "error", "error": str(exc)}
    except Exception as exc:
        traceback.print_exc()
        return {"status": "error", "error": f"TTS synthesis failed: {exc}"}
    return {"status": "ok", "path": str(path), "format": "wav"}


Bridge.provide("tts", handle)
print("[TTS] Bridge ready", flush=True)
while True:
    time.sleep(1)
