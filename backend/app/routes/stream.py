import asyncio
import json
import logging

import numpy as np
from fastapi import APIRouter, WebSocket

from app.services import transcriber

log = logging.getLogger("vaaniai")
router = APIRouter()

SR = 16000
MAX_SECONDS = 15
PARTIAL_EVERY = 1.5
SILENCE_RMS = 0.01
MIN_RMS = 0.003


def _rms(a: np.ndarray) -> float:
    return float(np.sqrt(np.mean(a**2))) if len(a) else 0.0


async def _decode(ws: WebSocket, kind: str, buf: np.ndarray, language):
    if len(buf) < SR // 2 or _rms(buf) < MIN_RMS:
        return

    try:
        text, lang = await asyncio.to_thread(
            transcriber.transcribe, buf, language
        )
    except Exception:
        log.exception("Transcription failed")
        await ws.send_json({
            "type": "error",
            "message": "Transcription failed. Please try again."
        })
        return

    if text:
        await ws.send_json({
            "type": kind,
            "text": text,
            "language": lang
        })


@router.websocket("/ws/transcribe")
async def transcribe_socket(ws: WebSocket):
    """Client sends JSON config/flush messages and binary
    16 kHz mono int16 PCM audio.
    Server sends partial, final, flushed and error messages.
    """

    await ws.accept()
    language = None
    buf = np.zeros(0, dtype=np.float32)
    since = 0

    try:
        while True:
            msg = await ws.receive()

            if msg["type"] == "websocket.disconnect":
                break

            # Validate binary PCM audio
            if msg.get("bytes") is not None:
                raw = msg["bytes"]

                if (
                    not raw
                    or len(raw) % 2 != 0
                    or len(raw) > MAX_SECONDS * SR * 2
                ):
                    await ws.send_json({
                        "type": "error",
                        "message": "Invalid PCM audio data."
                    })
                    continue

                chunk = (
                    np.frombuffer(raw, dtype=np.int16)
                    .astype(np.float32) / 32768.0
                )

                buf = np.concatenate([buf, chunk])
                since += len(chunk)

                paused = (
                    len(buf) >= 3 * SR
                    and _rms(buf[-int(0.8 * SR):]) < SILENCE_RMS
                )

                if len(buf) >= MAX_SECONDS * SR or paused:
                    await _decode(ws, "final", buf, language)
                    buf, since = buf[:0], 0

                elif since >= PARTIAL_EVERY * SR:
                    since = 0
                    await _decode(ws, "partial", buf, language)

            # Validate JSON messages
            elif msg.get("text") is not None:
                try:
                    data = json.loads(msg["text"])
                except json.JSONDecodeError:
                    await ws.send_json({
                        "type": "error",
                        "message": "Invalid JSON message."
                    })
                    continue

                if not isinstance(data, dict):
                    await ws.send_json({
                        "type": "error",
                        "message": "Expected a JSON object."
                    })
                    continue

                if data.get("type") == "config":
                    lang = data.get("language")

                    # Validate language configuration
                    if lang is not None and (
                        not isinstance(lang, str)
                        or len(lang) > 20
                    ):
                        await ws.send_json({
                            "type": "error",
                            "message": "Invalid language configuration."
                        })
                        continue

                    if isinstance(lang, str):
                        lang = lang.strip().lower()

                    language = (
                        None if lang in (None, "", "auto") else lang
                    )

                elif data.get("type") == "flush":
                    await _decode(ws, "final", buf, language)
                    buf, since = buf[:0], 0

                    await ws.send_json({
                        "type": "flushed"
                    })

                else:
                    await ws.send_json({
                        "type": "error",
                        "message": "Unsupported message type."
                    })

    except Exception:
        log.exception("WebSocket closed with error")
