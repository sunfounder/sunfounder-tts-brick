"""Smoke-check the built TTS brick image before its digest is pinned."""

def main():
    from sunfounder.tts import EdgeTTS, Espeak, __version__
    import edge_tts
    import shutil
    assert __version__ == "0.2.0", __version__
    assert EdgeTTS is not None and Espeak is not None and edge_tts.Communicate is not None
    assert shutil.which("sox") and shutil.which("espeak")
    print("TTS brick image smoke test OK")

if __name__ == "__main__":
    main()
