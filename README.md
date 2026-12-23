# SunFounder TTS Brick

Arduino App Lab Brick that speaks text through an UNO Q speaker. Synthesis runs in a pinned sidecar image; **playback happens in the App container** with Arduino's `Speaker` peripheral. The sidecar has no audio devices and no mixer/ALSA hacks.

The published Brick id is `sunfounder:tts` and the import path is `from sunfounder.tts import EdgeTTS`.

> **Status:** 0.1.0 development build. EdgeTTS path is implemented; a physical speaker verification is still required before Registry submission.

## Repository layout

| Path | Purpose |
| --- | --- |
| `src/sunfounder/tts/` | Brick module, app-side `EdgeTTS`, playback controller, sidecar synthesis server and `brick_config.yaml`. |
| `examples/local_tts/` | Small App Lab example that speaks a greeting. |
| `container/` | Dockerfile, pinned requirements and image smoke test. |
| `docs/API.md` | API reference. |
| `tests/test_tts_unit.py` | Unit tests with stubbed Arduino Bridge/Speaker. |
| `.github/workflows/` | Registry release workflow and arm64 image build workflow. |

## Use

```yaml
bricks:
  - sunfounder:tts:
      version: 0.1.0
      variables:
        TTS_VOICE: en-US-JennyNeural
        TTS_SPEAKER: auto
```

```python
from sunfounder.tts import EdgeTTS

tts = EdgeTTS()
tts.set_voice("en-US-JennyNeural")
tts.say("Hello! Welcome to Arduino App Lab.")
```

`TTS_VOICE` defaults to `en-US-AriaNeural`; `TTS_SPEAKER` defaults to `auto` (USB speaker first, then carrier speaker, according to Arduino's `Speaker` class). Explicit constructor arguments override the Brick variables.

EdgeTTS uses Microsoft's online speech service and therefore needs Internet access. See [`docs/API.md`](docs/API.md) for methods, errors and the audio path.

## Image and release

1. Push the tag-matching version in `src/sunfounder/tts/brick_config.yaml` to GitHub.
2. Run **Build TTS brick image** with input `version=0.1.0`, wait for build + smoke test and copy its `@sha256:` digest.
3. Pin that digest in `src/sunfounder/tts/brick_compose.yaml` in a separate commit.
4. Build and test the zip locally, then publish a GitHub Release whose tag exactly equals `0.1.0`. The release workflow packages the registry zip and posts a submission link.

## License

MIT — see [LICENSE](LICENSE).
