import asyncio
import json
import logging

import numpy as np
from fastapi import APIRouter, WebSocket

from app.services import transcriber

log = logging.getLogger("vaaniai")
router = APIRouter()

SR = 16000
MAX_SECONDS = 15        # force a final result after this much audio
PARTIAL_EVERY = 1.5     # seconds of new audio between live updates
SILENCE_RMS = 0.01      # tail quieter than this counts as a pause
MIN_RMS = 0.003         # whole buffer quieter than this is skipped


def _rms(a: np.ndarray) -> float:
    return float(np.sqrt(np.mean(a**2))) if len(a) else 0.0


async def _decode(ws: WebSocket, kind: str, buf: np.ndarray, language):
    if len(buf) < SR // 2 or _rms(buf) < MIN_RMS:
        return
    try:
        text, lang = await asyncio.to_thread(transcriber.transcribe, buf, language)
    except Exception as exc:
        log.exception("Transcription failed")
        await ws.send_json({"type": "error", "message": f"Transcription failed: {exc}"})
        return
    if text:
        await ws.send_json({"type": kind, "text": text, "language": lang})


@router.websocket("/ws/transcribe")
async def transcribe_socket(ws: WebSocket):
    """Client sends: JSON config/flush messages and binary 16 kHz mono int16 PCM.
    Server sends: partial, final, flushed and error messages as JSON."""
    await ws.accept()
    language = None
    buf = np.zeros(0, dtype=np.float32)
    since = 0

    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break

            if msg.get("bytes"):
                chunk = np.frombuffer(msg["bytes"], dtype=np.int16).astype(np.float32) / 32768.0
                buf = np.concatenate([buf, chunk])
                since += len(chunk)
                paused = len(buf) >= 3 * SR and _rms(buf[-int(0.8 * SR):]) < SILENCE_RMS
                if len(buf) >= MAX_SECONDS * SR or paused:
                    await _decode(ws, "final", buf, language)
                    buf, since = buf[:0], 0
                elif since >= PARTIAL_EVERY * SR:
                    since = 0
                    await _decode(ws, "partial", buf, language)

            elif msg.get("text"):
                data = json.loads(msg["text"])
                if data.get("type") == "config":
                    lang = data.get("language")
                    language = None if lang in (None, "", "auto") else lang
                elif data.get("type") == "flush":
                    await _decode(ws, "final", buf, language)
                    buf, since = buf[:0], 0
                    await ws.send_json({"type": "flushed"})
    except Exception:
        log.exception("WebSocket closed with error")
