import logging
import os
import threading

import numpy as np

log = logging.getLogger("vaaniai")
_model = None
_lock = threading.Lock()


def get_model():
    """Load the Whisper model once and reuse it."""
    global _model
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel

            name = os.getenv("WHISPER_MODEL", "base")
            log.info("Loading Whisper model '%s' (first run downloads it)...", name)
            _model = WhisperModel(name, device="cpu", compute_type="int8")
            log.info("Model ready.")
    return _model


def transcribe(audio: np.ndarray, language: str | None = None) -> tuple[str, str]:
    """audio: mono float32 at 16 kHz. language=None means auto-detect."""
    segments, info = get_model().transcribe(
        audio,
        language=language,
        beam_size=1,
        vad_filter=True,
        condition_on_previous_text=False,
    )
    text = " ".join(s.text.strip() for s in segments).strip()
    return text, info.language
