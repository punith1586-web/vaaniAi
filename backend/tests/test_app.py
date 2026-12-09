import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["PRELOAD_MODEL"] = "0"

import numpy as np
from fastapi.testclient import TestClient

from app.main import app
from app.services import transcriber

transcriber.transcribe = lambda audio, language=None: ("hello world", "en")


def test_crud_search_export():
    with TestClient(app) as c:
        r = c.post("/api/transcripts", json={"title": "t1", "text": "namaste world", "language": "hi"})
        assert r.status_code == 201
        tid = r.json()["id"]
        assert len(c.get("/api/transcripts").json()) == 1
        assert len(c.get("/api/transcripts?q=namaste").json()) == 1
        assert c.get("/api/transcripts?q=zzz").json() == []
        r = c.put(f"/api/transcripts/{tid}", json={"title": "t2", "text": "edited"})
        assert r.json()["title"] == "t2"
        assert "edited" in c.get(f"/api/transcripts/{tid}/export").text
        assert c.post("/api/transcripts", json={"title": ""}).status_code == 422
        assert c.delete(f"/api/transcripts/{tid}").status_code == 204
        assert c.get(f"/api/transcripts/{tid}").status_code == 404
        assert c.get("/").status_code == 200


def test_websocket_flow():
    t = np.arange(32000) / 16000
    pcm = (np.sin(2 * np.pi * 220 * t) * 8000).astype(np.int16).tobytes()
    with TestClient(app) as c, c.websocket_connect("/ws/transcribe") as ws:
        ws.send_json({"type": "config", "language": "auto"})
        ws.send_bytes(pcm)
        ws.send_json({"type": "flush"})
        types = []
        while "flushed" not in types:
            types.append(ws.receive_json()["type"])
        assert "partial" in types and "final" in types
