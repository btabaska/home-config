# whisperx:local = the Poppy-ebook image (2026-12-10): python:3.11-slim + ffmpeg + `pip install whisperx`.
# Rebuild it from Dockerfile.base if it's ever lost (WhisperX 3.8.6 / pyannote 4.2 / torch 2.8).
FROM whisperx:local
RUN pip install --no-cache-dir fastapi==0.115.6 uvicorn==0.34.0 python-multipart==0.0.20
