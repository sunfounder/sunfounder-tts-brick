# SPDX-FileCopyrightText: Copyright (C) SunFounder
# SPDX-License-Identifier: MIT

"""Offline TTS example: local Espeak synthesis without an Internet connection."""

import time

from arduino.app_utils import App
from sunfounder.tts import Espeak

tts = Espeak(lang="en", speed=160, pitch=50, amp=100, gap=5)
tts.set_volume(84)


def loop():
    print("Speaking offline with Espeak...", flush=True)
    try:
        tts.say("Hello! This voice is generated locally on the board. No Internet connection is needed.")
        print("Done.", flush=True)
    except Exception as error:
        print(f"TTS error: {error}", flush=True)
    time.sleep(10)


loop()
App.run()
