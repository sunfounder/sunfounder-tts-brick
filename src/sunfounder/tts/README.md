# SunFounder TTS

Text-to-speech Brick for Arduino UNO Q. The App talks to a small synthesis sidecar over the Arduino Bridge, writes the result to the shared `audio_output` folder, and plays the WAV in the App container using `arduino.app_peripherals.speaker.Speaker`.

## Features

- `EdgeTTS` with 70+ common Microsoft Edge voices.
- `say(text)` — synthesize and play synchronously.
- `play_audio(path)` — asynchronously play a 16-bit PCM WAV; `pause_audio()`, `resume_audio()`, `stop_audio()` and `get_playback_state()`.
- `set_voice()`, `set_gain()`, `set_volume()` (legacy native 0–124 scale), `get_volume()` and `get_playback_state()`.
- App-side speaker selection through Arduino's `Speaker` class; no fixed card number or hard-coded ALSA control in the App code.
- The synthesis sidecar has no audio devices. It only writes WAV files to the shared audio_output folder.

## Prerequisites

- Arduino UNO Q with a speaker (USB or UNO Media Carrier), App Lab / `arduino-app-cli` 0.15.0 or newer.
- Internet access for EdgeTTS. The service is a free Microsoft Edge Read Aloud endpoint and doesn't need an API key.
- The Brick configuration declares `required_devices: [speaker]`.

## Code example and usage

```python
from sunfounder.tts import EdgeTTS

tts = EdgeTTS()                      # TTS_VOICE and TTS_SPEAKER from Brick config
tts.set_voice("en-US-JennyNeural")
tts.set_volume(50)                   # legacy native scale 0..124
tts.say("Hello! Welcome to Arduino App Lab.")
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
      version: 0.1.1
      variables:
        TTS_VOICE: en-US-AriaNeural
        TTS_SPEAKER: auto
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `TTS_VOICE` | `en-US-AriaNeural` | EdgeTTS voice short name. `EdgeTTS.available_voices()` returns the built-in common list. |
| `TTS_SPEAKER` | `auto` | Selector passed to Arduino's `Speaker`: automatic (USB first, then carrier), an index, `usb:1`, `jack:1`, or an explicit ALSA device. |

Explicit constructor arguments (`EdgeTTS(voice=..., speaker=...)`) override the Brick variables.

## Architecture

- The **App container** owns all hardware audio access via `arduino.app_peripherals.speaker.Speaker`. It reads a PCM WAV, scales samples by software `gain`, applies `volume`, and writes chunks to the speaker.
- The UNO Q image has the codec card but ships with the LineOut route off (`LO_RDAC Switch` and `RX_CODEC_DMA_RX_0 Audio Mixer MultiMedia2`). Before playback the Brick snapshots and enables the five LineOut mixer controls; after playback (also on failure or stop) it writes the exact saved values back. The Media Carrier speaker is then audible without any manual amixer step.
- The **sidecar container** only synthesizes: EdgeTTS returns MP3 from Microsoft's service; `sox` converts it to 16 kHz/24 kHz 16-bit mono WAV in the shared `/app/audio_output` folder. It receives only `${APP_HOME}/audio_output` and the Arduino router socket — no `/dev/snd` and no PulseAudio socket.
- `say()` is synchronous (returns after playback). `play_audio()` starts a background worker and returns immediately; pause/resume wait between chunks.
- `pause_audio()` stops after the current ~64 ms chunk; `stop_audio()` invalidates the worker and closes the Speaker.
- Temporary `tts_<uuid>.wav` files are removed after `say()` plays them.

## Errors

- `TTSError` (RuntimeError): the sidecar did not become ready, EdgeTTS failed, or synthesis produced no file.
- `PlaybackError` (RuntimeError): a WAV is not 16-bit PCM, is empty, or the Speaker could not open/write.
- `ValueError` for invalid `gain`/`voice`/`volume` arguments.
- `say()` cleans up the temporary WAV even when playback fails.

## Limitations (0.1.1)

- Only EdgeTTS is exposed from the App class in this initial version. The sidecar already has an espeak backend stub for a later release.
- EdgeTTS needs network; there is no automatic fallback to espeak yet.
- `play_audio()` supports uncompressed 16-bit PCM WAV. MP3 conversion is not exposed by this version.

## License

MIT. See [LICENSE](../../../LICENSE).
