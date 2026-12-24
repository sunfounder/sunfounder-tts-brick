# SunFounder TTS

Text-to-speech Brick for Arduino UNO Q. The App talks to a small synthesis sidecar over the Arduino Bridge, writes the result to the shared `audio_output` folder, and plays the WAV in the App container using `arduino.app_peripherals.speaker.Speaker`.

## Engines and network requirements

- **`EdgeTTS` tries the online Microsoft Edge speech service first and automatically falls back to local Espeak in `say()` if Edge synthesis or playback fails.** Online synthesis **requires Internet access**; the text is sent to Microsoft for synthesis. It is not on-device TTS. No API key is needed.
- **`Espeak` is local and offline.** It runs the `espeak` binary from the pinned sidecar image. No text leaves the board and no network is required.

## Features

- `EdgeTTS` with 70+ common Microsoft Edge voices and automatic Espeak fallback in `say()`, plus explicit `Espeak` with local language voices and `speed`, `pitch`, `amp` and `gap` controls.
- `say(text)` — synthesize and play synchronously.
- `play_audio(path)` — asynchronously play a 16-bit PCM WAV; `pause_audio()`, `resume_audio()`, `stop_audio()` and `get_playback_state()`.
- `set_voice()`, `set_gain()`, `set_volume()` (legacy native 0–124 scale), `get_volume()` and `get_playback_state()`.
- App-side speaker selection through Arduino's `Speaker` class; the playback controller snapshots and restores the UNO Q LineOut mixer controls.
- The synthesis sidecar has no audio devices. It only writes WAV files to the shared audio_output folder.

## Prerequisites

- Arduino UNO Q with a speaker (USB or UNO Media Carrier), App Lab / `arduino-app-cli` 0.15.0 or newer.
- Internet access for the EdgeTTS online attempt — Microsoft's online service receives the text. When `say()` fails to synthesize or play through Edge, it logs a warning and falls back to local Espeak, which needs no Internet access.
- The Brick configuration declares `required_devices: [speaker]`.

## Code examples

EdgeTTS with automatic Espeak fallback (online synthesis requires Internet access):

```python
from sunfounder.tts import EdgeTTS

tts = EdgeTTS()                      # TTS_VOICE and TTS_SPEAKER from Brick config
tts.set_voice("en-US-JennyNeural")
tts.set_volume(50)                   # legacy native scale 0..124
tts.say("Hello! Welcome to Arduino App Lab.")
```

Offline Espeak (works without Internet):

```python
from sunfounder.tts import Espeak

tts = Espeak(lang="en", speed=160, pitch=50, amp=100, gap=5)
tts.say("Hello! This voice is generated locally.")
```

Play an existing 16-bit PCM WAV (for example a recording from the STT Brick) asynchronously:

```python
tts.play_audio("/app/audio_output/stt_last.wav")
print(tts.get_playback_state())      # playing / paused / ready
tts.pause_audio()
tts.resume_audio()
tts.stop_audio()
```

Declare it in `app.yaml`:

```yaml
bricks:
  - sunfounder:tts:
      version: 0.2.0
      variables:
        TTS_VOICE: en-US-AriaNeural
        TTS_SPEAKER: auto
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `TTS_VOICE` | `en-US-AriaNeural` | EdgeTTS voice short name only. `EdgeTTS.available_voices()` returns the built-in list. |
| `TTS_SPEAKER` | `auto` | Selector passed to Arduino's `Speaker`: automatic (USB first, then carrier), an index, `usb:1`, `jack:1`, or an explicit ALSA device. |

Explicit constructor arguments (`EdgeTTS(voice=..., speaker=...)`, `Espeak(lang=..., speaker=...)`) override the Brick variables. The Espeak language code is passed as its `voice` argument or legacy `lang` alias; see `docs/API.md`.

## Architecture

- The **App container** owns all hardware audio access via `arduino.app_peripherals.speaker.Speaker`. It reads a PCM WAV, scales samples by software `gain`, applies `volume`, and writes chunks to the speaker.
- The UNO Q image has the codec card but ships with the LineOut route off (`LO_RDAC Switch` and `RX_CODEC_DMA_RX_0 Audio Mixer MultiMedia2`). Before playback the Brick snapshots and enables the five LineOut mixer controls; after playback (also on failure or stop) it writes the exact saved values back.
- The **sidecar container** only synthesizes. For EdgeTTS it requests MP3 from Microsoft's online service and `sox` converts it to 16-bit mono PCM WAV. For Espeak it invokes the local `espeak` binary, which writes the WAV directly. It receives only `${APP_HOME}/audio_output` and the Arduino router socket — no `/dev/snd` and no PulseAudio socket.
- `say()` is synchronous (returns after playback). `play_audio()` starts a background worker and returns immediately; pause/resume wait between chunks.
- `pause_audio()` stops after the current ~64 ms chunk; `stop_audio()` invalidates the worker and closes the Speaker.
- Temporary `tts_<uuid>.wav` files are removed after `say()` plays them.

## Errors

- `TTSError` (RuntimeError): the sidecar did not become ready, EdgeTTS or Espeak failed, or synthesis produced no file. If `EdgeTTS.say()` and its Espeak fallback both fail, the error includes both causes.
- `PlaybackError` (RuntimeError): a WAV is not 16-bit PCM, is empty, or the Speaker could not open/write.
- `ValueError` for invalid `gain`/`voice`/`volume`/Espeak control arguments.
- `say()` cleans up the temporary WAV even when playback fails.

## Limitations

- EdgeTTS uses Microsoft's online service first and sends text to Microsoft when online synthesis is attempted. There is no proactive connectivity pre-check: `say()` tries EdgeTTS and automatically falls back to local Espeak when synthesis or playback fails. `tts(text, file_path)` does not fall back.
- `play_audio()` supports uncompressed 16-bit PCM WAV. MP3 conversion is not exposed by this version.

## License

MIT. See [LICENSE](../../../LICENSE).
