# SunFounder TTS API

`from sunfounder.tts import EdgeTTS, Espeak`

`TTS` is an alias of `EdgeTTS`. Both engines share the same App-side playback, volume and gain methods, but only `EdgeTTS` uses the network.

## Network requirements

- **EdgeTTS is an online Microsoft service.** It **requires Internet access** and sends the supplied text to Microsoft for speech synthesis. It is not a local TTS engine. No API key is needed.
- **Espeak is local and offline.** It uses the `espeak` binary installed in the sidecar image and does not send text over the network.

**Automatic fallback:** `EdgeTTS.say()` tries EdgeTTS first. If synthesis or playback raises, it logs a warning and retries the text with local Espeak (software gain and volume are carried over); if that also fails, `TTSError` includes both errors. `EdgeTTS.tts(text, file_path)` does not fall back. Instantiate `Espeak` directly to guarantee that no network attempt is made.

## `EdgeTTS(voice=None, gain=1.0, speaker=None)`

Creates the online EdgeTTS client with offline Espeak fallback in `say()`. No connection is opened until the first synthesis or `say()` call. `voice=None` reads `TTS_VOICE` (default `en-US-AriaNeural`); `speaker=None` reads `TTS_SPEAKER` (`auto` means automatic speaker selection).

### Methods

| Method | Result |
| --- | --- |
| `say(text, gain=None)` | Synthesize and play synchronously in the current thread. Uses online EdgeTTS first; on a synthesis or playback failure it logs a warning and automatically falls back to local Espeak. Updates `gain` when provided. Returns `None`; if both engines fail it raises `TTSError` with both errors. |
| `tts(text, file_path)` | Synthesize with EdgeTTS to a WAV file at `file_path` without playing (no Espeak fallback). |
| `play_audio(file_path)` | Start asynchronous playback of a 16-bit PCM WAV; returns `{"status": "playing"}`. Only one playback at a time; a new call stops the old one. |
| `pause_audio()` / `resume_audio()` | Pause or resume the current background playback; returns `{"status": ...}`. |
| `stop_audio()` | Stop playback and release the Speaker; returns `{"status": "ready"}`. |
| `get_playback_state()` | `"playing"`, `"paused"` or `"ready"`. |
| `set_voice(voice)` | Set an EdgeTTS voice short name (`en-US-JennyNeural`, `zh-CN-XiaoxiaoNeural`, ...). |
| `set_gain(gain)` | Set software sample gain (1.0 = unchanged, values >=0). |
| `set_volume(value)` | Set speaker software volume on the legacy native scale 0..124 (mapped to Speaker's 0..100%). |
| `get_volume()` | Return the last native 0..124 value set by this object. |
| `EdgeTTS.available_voices()` | Dict of common Edge voice ids plus descriptions. |

## `Espeak(voice=None, speed=175, pitch=50, amp=100, gap=5, gain=1.0, speaker=None, lang=None)`

Creates the offline Espeak client. It uses the same `say`, `tts`, `play_audio`, pause/resume/stop, `set_gain`, `set_volume` and `get_volume` methods as `EdgeTTS`. No Internet connection is used.

| Parameter | Default | Range / meaning |
| --- | --- | --- |
| `voice` or `lang` | `en` | eSpeak language/voice code, for example `en`, `en-us`, `en-gb`, `zh`, `fr`, `de`. `lang` is an alias kept for the old API. |
| `speed` | `175` | Speaking speed, integer 80..260 words per minute. |
| `pitch` | `50` | Voice pitch, integer 0..99. |
| `amp` | `100` | eSpeak amplitude, integer 0..200. |
| `gap` | `5` | eSpeak word gap, integer 0..200. |
| `gain` | `1.0` | Software sample gain for playback. |
| `speaker` | from `TTS_SPEAKER` | Arduino `Speaker` selector; `auto` uses automatic selection. |

Use `Espeak(...)` instead of `EdgeTTS(...)` to synthesize offline. Example:

```python
from sunfounder.tts import Espeak

tts = Espeak(lang="zh", speed=150)
tts.set_pitch(50)
tts.set_amp(100)
tts.set_gap(5)
tts.say("你好，我是离线语音合成。")
```

| Method | Result |
| --- | --- |
| `set_voice(voice)` | Set the eSpeak language/voice code. |
| `set_speed(speed)` | Set speed, integer 80..260. |
| `set_pitch(pitch)` | Set pitch, integer 0..99. |
| `set_amp(amp)` | Set amplitude, integer 0..200. |
| `set_gap(gap)` | Set word gap, integer 0..200. |
| `Espeak.available_voices()` | Dict of common eSpeak language codes and descriptions. |

Out-of-range or non-integer control values raise `ValueError`.

## Brick variables

| Variable | Default | Description |
| --- | --- | --- |
| `TTS_VOICE` | `en-US-AriaNeural` | EdgeTTS voice short name (used by `EdgeTTS` only). |
| `TTS_SPEAKER` | `auto` | Speaker selector passed to Arduino's `Speaker`: auto, index, `usb:1`, `jack:1`, or explicit ALSA device. |

## Audio path

The App calls the synthesis sidecar through the Arduino Bridge (`__init__` + `synthesize` only). `EdgeTTS` requests MP3 from Microsoft's online service and the sidecar converts it with `sox` to 16-bit mono PCM WAV. If that EdgeTTS request or playback fails inside `EdgeTTS.say()`, the App makes a second synthesis request with the local `espeak` engine. `Espeak` runs the local `espeak` binary in the sidecar, which writes the WAV directly. Both return a path in the shared `/app/audio_output` folder. The App reads that WAV and writes PCM chunks to `arduino.app_peripherals.speaker.Speaker` in the App container.

On UNO Q the image leaves the LineOut playback route off (LO_RDAC and the MultiMedia2 DMA mixer), so the playback controller snapshots and enables those five mixer controls before playback and restores the exact saved values afterwards. The sidecar mounts no audio devices.

## Errors

- `TTSError` (RuntimeError): sidecar did not become ready after about 30s, online EdgeTTS or local Espeak synthesis failed, or the sidecar reported no output file.
- `PlaybackError` (RuntimeError): WAV is not 16-bit PCM, is empty, or the Speaker failed.
- `FileNotFoundError`: `play_audio()` path does not exist.
- `ValueError`: invalid gain, voice, volume or Espeak control value.
