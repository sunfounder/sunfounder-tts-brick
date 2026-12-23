# SunFounder TTS API

`from sunfounder.tts import EdgeTTS` (or `TTS`, an alias of `EdgeTTS`).

## `EdgeTTS(voice=None, gain=1.0, speaker=None)`

Creates the App-side TTS client. No connection is opened until the first synthesis or `say()` call. `voice=None` reads `TTS_VOICE`; `speaker=None` reads `TTS_SPEAKER` (`auto` means automatic speaker selection).

### Methods

| Method | Result |
| --- | --- |
| `say(text, gain=None)` | Synthesize and play synchronously in the current thread. Updates `gain` when provided. Returns `None`; errors raise `TTSError`/`PlaybackError`. |
| `tts(text, file_path)` | Synthesize to a WAV file at `file_path` without playing. |
| `play_audio(file_path)` | Start asynchronous playback of a 16-bit PCM WAV; returns `{"status": "playing"}`. Only one playback at a time; a new call stops the old one. |
| `pause_audio()` / `resume_audio()` | Pause or resume the current background playback; returns `{"status": ...}`. |
| `stop_audio()` | Stop playback and release the Speaker; returns `{"status": "ready"}`. |
| `get_playback_state()` | `"playing"`, `"paused"` or `"ready"`. |
| `set_voice(voice)` | Set an EdgeTTS voice short name (`en-US-JennyNeural`, `zh-CN-XiaoxiaoNeural`, ...). |
| `set_gain(gain)` | Set software sample gain (1.0 = unchanged, values >=0). |
| `set_volume(value)` | Set speaker software volume on the legacy native scale 0..124 (mapped to Speaker's 0..100%). |
| `get_volume()` | Return the last native 0..124 value set by this object. |
| `EdgeTTS.available_voices()` | Dict of common Edge voice ids plus descriptions. |

## Brick variables

| Variable | Default | Description |
| --- | --- | --- |
| `TTS_VOICE` | `en-US-AriaNeural` | EdgeTTS voice short name. |
| `TTS_SPEAKER` | `auto` | Speaker selector passed to Arduino's `Speaker`: auto, index, `usb:1`, `jack:1`, or explicit ALSA device. |

## Audio path

The App calls the synthesis sidecar through the Arduino Bridge (`__init__` + `synthesize` only). The sidecar runs EdgeTTS, converts the resulting MP3 to 16-bit mono PCM WAV with `sox`, and returns a path in the shared `/app/audio_output` folder. The App reads that WAV and writes PCM chunks to `arduino.app_peripherals.speaker.Speaker` in the App container. On UNO Q the image leaves the LineOut playback route off (LO_RDAC and the MultiMedia2 DMA mixer), so the playback controller snapshots and enables those controls before playback and restores the same values afterwards. The sidecar mounts no audio devices.

## Errors

- `TTSError` (RuntimeError): sidecar did not become ready after about 30s, synthesis failed, or the sidecar reported no output file.
- `PlaybackError` (RuntimeError): WAV is not 16-bit PCM, is empty, or the Speaker failed.
- `FileNotFoundError`: `play_audio()` path does not exist.
- `ValueError`: invalid gain/voice/volume.
