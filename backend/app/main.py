import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.database import Base, engine
from app.models import transcript  # noqa: F401  (registers the table)
from app.routes import stream, transcripts
from app.services import transcriber

logging.basicConfig(level=logging.INFO)
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    if os.getenv("PRELOAD_MODEL", "1") == "1":
        threading.Thread(target=transcriber.get_model, daemon=True).start()
    yield


app = FastAPI(title="VaaniAI", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    return {"status": "healthy"}


app.include_router(transcripts.router)
app.include_router(stream.router)
# Must be last so it does not shadow the API routes.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
