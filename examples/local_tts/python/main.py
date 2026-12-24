# SPDX-FileCopyrightText: Copyright (C) SunFounder
# SPDX-License-Identifier: MIT

"""Online EdgeTTS example: synthesize and play a greeting (requires Internet access)."""

import os
import time

from arduino.app_utils import App
from sunfounder.tts import EdgeTTS

tts = EdgeTTS()
tts.set_voice(os.environ.get("TTS_VOICE", "en-US-JennyNeural"))
tts.set_volume(50)


def loop():
    print("Speaking...", flush=True)
    try:
        tts.say("Hello! Welcome to Arduino App Lab.")
        print("Done.", flush=True)
    except Exception as error:
        print(f"TTS error: {error}", flush=True)
    time.sleep(10)


loop()
App.run()
