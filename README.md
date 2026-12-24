# SunFounder TTS Brick

Arduino App Lab Brick that speaks text through an UNO Q speaker. It provides two explicit synthesis engines:

- **`EdgeTTS` is an online Microsoft Edge speech service with automatic offline fallback.** Online synthesis **requires Internet access** and sends the supplied text to Microsoft; it is not a local TTS engine. If `say()` cannot synthesize or play through Edge, it logs a warning and retries with local Espeak. No API key is needed.
- **`Espeak` is local offline speech synthesis.** It uses the `espeak` binary inside the pinned sidecar image; no text leaves the board and no network is required.

Playback happens in the App container with Arduino's `Speaker` peripheral. The sidecar has no audio devices.

The Brick id is `sunfounder:tts`; import with `from sunfounder.tts import EdgeTTS, Espeak` (or use `TTS` as an alias of `EdgeTTS`).

> **Status:** 0.1.2 release candidate. Adds the public offline `Espeak` API, restores automatic EdgeTTS→Espeak fallback in `say()`, and clarifies the network behavior.

## Repository layout

| Path | Purpose |
| --- | --- |
| `src/sunfounder/tts/` | Brick module, App-side `EdgeTTS` / `Espeak`, playback controller, sidecar synthesis server and `brick_config.yaml`. |
| `examples/local_tts/` | EdgeTTS example with automatic offline Espeak fallback. |
| `examples/local_espeak/` | Offline Espeak example (no Internet required). |
| `container/` | Dockerfile, pinned requirements and image smoke test. |
| `docs/API.md` | API reference for both engines. |
| `tests/test_tts_unit.py` | Unit tests with stubbed Arduino Bridge/Speaker. |
| `.github/workflows/` | Registry release workflow and arm64 image build workflow. |

## Use

```yaml
bricks:
  - sunfounder:tts:
      version: 0.1.2
      variables:
        TTS_VOICE: en-US-JennyNeural   # used by EdgeTTS only
        TTS_SPEAKER: auto
```

EdgeTTS with automatic Espeak fallback (online synthesis requires Internet access; text is sent to Microsoft):

```python
from sunfounder.tts import EdgeTTS

tts = EdgeTTS()
tts.set_voice("en-US-JennyNeural")
tts.say("Hello! Welcome to Arduino App Lab.")
```

Offline local Espeak (no Internet access needed):

```python
from sunfounder.tts import Espeak

tts = Espeak(lang="en", speed=160)
tts.set_pitch(50)
tts.say("Hello! This voice is generated locally.")
```

`TTS_VOICE` defaults to `en-US-AriaNeural` and selects the EdgeTTS voice. `TTS_SPEAKER` defaults to `auto` (USB speaker first, then the carrier speaker). Explicit constructor arguments override the Brick variables. See [`docs/API.md`](docs/API.md) for both engines, controls, errors and the audio path.

## Image and release

1. Push the tag-matching version in `src/sunfounder/tts/brick_config.yaml` to GitHub.
2. Run **Build TTS brick image** with input `version=0.1.2`, wait for build + smoke test and copy its `@sha256:` digest.
3. Pin that digest in `src/sunfounder/tts/brick_compose.yaml` in a separate commit.
4. Build and test the zip locally, then publish a GitHub Release whose tag exactly equals `0.1.2`. The release workflow packages the registry zip and posts a submission link.

## License

MIT — see [LICENSE](LICENSE).
