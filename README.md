# VaaniAI
## 🚀 Live Demo

**Try VaaniAI:** [RENDER](postgresql://vaaniai_db_user:h4BPChyBl50KIxzep2HlYcTGy9mFQLM1@dpg-dccnkec9v7es73ddtcf0-a/vaaniai_db)

Speech-to-text web app. The browser sends microphone audio over a WebSocket, a FastAPI
backend transcribes it with Faster-Whisper, and transcripts are stored in PostgreSQL
(SQLite is used automatically if no database is configured).

## Run locally (Windows PowerShell)

    cd backend
    py -3.11 -m venv venv
    .\venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    copy .env.example .env
    uvicorn app.main:app --reload

Open http://127.0.0.1:8000. The first run downloads the Whisper model (about 150 MB for `base`).
FFmpeg is not needed: the browser sends raw 16 kHz audio.

## PostgreSQL

Create a database named `vaaniai`, then set this in `backend/.env`:

    DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/vaaniai

Tables are created on startup.

## How it works

- `frontend/js/worklet.js` converts mic audio to 16 kHz PCM.
- `backend/app/routes/stream.py` buffers the audio and transcribes it about every 1.5 s
  (live text), and again as a final result after a pause or 15 s of speech.
- Transcription is chunk-based, not word-by-word streaming.
- Language is detected automatically, or you can choose one. Hindi-English mixed speech
  works best with the `small` model (`WHISPER_MODEL=small`).

## API

- `GET /api/transcripts?q=text` list or search
- `POST /api/transcripts`, `GET/PUT/DELETE /api/transcripts/{id}`
- `GET /api/transcripts/{id}/export` download as .txt
- `WS /ws/transcribe` live audio
- `GET /docs` interactive API docs

## Tests

    pip install pytest httpx
    pytest

## Deploy on Render

Push to GitHub, create a new Blueprint on Render from the repo (`render.yaml`), and set
`DATABASE_URL` to a Render PostgreSQL URL. The free plan has little RAM, so keep
`WHISPER_MODEL=base` or `tiny`. The first request after a cold start is slow.
## System Architecture

```mermaid
flowchart TD
    A[User Microphone] --> B[Browser Audio Worklet]
    B --> C[WebSocket Connection]
    C --> D[FastAPI Backend]
    D --> E[Faster-Whisper Model]
    E --> D
    D --> F[Live Transcription UI]
    F --> G[Transcript CRUD API]
    G --> H[(PostgreSQL Database)]
```

## Current Limitations

- Transcription is chunk-based rather than word-by-word.
- Accuracy depends on audio quality and model size.
- Initial model loading may cause a delay.
- Free cloud hosting may introduce cold-start delays.

## Future Enhancements

- Speaker identification
- Additional language support
- Improved transcription accuracy
- User authentication
- Audio file upload and transcription
