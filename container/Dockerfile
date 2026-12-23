FROM ghcr.io/arduino/app-bricks/python-apps-base:0.14.1

LABEL org.opencontainers.image.source="https://github.com/sunfounder/sunfounder-tts-brick" \
      org.opencontainers.image.licenses="MIT"

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends sox libsox-fmt-mp3 espeak \
    && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /app/.cache /app/audio_output \
    && chown -R 1000:1000 /app/.cache /app/audio_output

# Dependencies change less often than the source: keep them in a cacheable layer.
COPY container/requirements.txt /tmp/tts-requirements.txt
# python-apps-base 0.14.1 ships uv and no pip entry point.
RUN uv pip install --system --no-cache-dir -r /tmp/tts-requirements.txt

COPY src/sunfounder/tts /app/bricks/sunfounder/tts
ENV PYTHONPATH=/app/bricks

USER arduino
ENTRYPOINT ["python3", "-u", "/app/bricks/sunfounder/tts/server.py"]
