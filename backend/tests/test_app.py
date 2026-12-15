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
def test_empty_transcript_validation():
    with TestClient(app) as c:
        invalid_inputs = [
            {"title": "   ", "text": "Hello"},
            {"title": "Test", "text": ""},
            {"title": "Test", "text": "   "},
            {"title": "Test"},
            {"title": "a" * 201, "text": "Hello"},
            {"title": "Test", "text": "a" * 100001},
        ]

        for body in invalid_inputs:
            response = c.post("/api/transcripts", json=body)
            assert response.status_code == 422


def test_transcript_normalization():
    with TestClient(app) as c:
        response = c.post(
            "/api/transcripts",
            json={
                "title": "  Sample Title  ",
                "text": "  Hello World  ",
                "language": " EN "
            }
        )

        assert response.status_code == 201

        data = response.json()
        tid = data["id"]

        try:
            assert data["title"] == "Sample Title"
            assert data["text"] == "Hello World"
            assert data["language"] == "en"
        finally:
            c.delete(f"/api/transcripts/{tid}")


def test_nonexistent_transcript():
    with TestClient(app) as c:
        tid = 999999

        assert c.get(
            f"/api/transcripts/{tid}"
        ).status_code == 404

        assert c.put(
            f"/api/transcripts/{tid}",
            json={"title": "Test", "text": "Hello"}
        ).status_code == 404

        assert c.delete(
            f"/api/transcripts/{tid}"
        ).status_code == 404

        assert c.get(
            f"/api/transcripts/{tid}/export"
        ).status_code == 404


def test_invalid_transcript_update():
    with TestClient(app) as c:
        response = c.post(
            "/api/transcripts",
            json={"title": "Original", "text": "Original text"}
        )

        assert response.status_code == 201
        tid = response.json()["id"]

        try:
            response = c.put(
                f"/api/transcripts/{tid}",
                json={"title": "Updated", "text": "   "}
            )

            assert response.status_code == 422

            saved = c.get(f"/api/transcripts/{tid}").json()

            assert saved["title"] == "Original"
            assert saved["text"] == "Original text"
        finally:
            c.delete(f"/api/transcripts/{tid}")


def test_websocket_invalid_json():
    with TestClient(app) as c:
        with c.websocket_connect("/ws/transcribe") as ws:
            ws.send_text("{invalid json")

            response = ws.receive_json()
            assert response["type"] == "error"

            ws.send_json(["invalid", "object"])
            assert ws.receive_json()["type"] == "error"

            ws.send_json({"type": "flush"})
            assert ws.receive_json()["type"] == "flushed"


def test_websocket_invalid_message_type():
    with TestClient(app) as c:
        with c.websocket_connect("/ws/transcribe") as ws:
            ws.send_json({"type": "unknown"})

            response = ws.receive_json()
            assert response["type"] == "error"
            assert response["message"] == "Unsupported message type."


def test_websocket_invalid_language():
    with TestClient(app) as c:
        with c.websocket_connect("/ws/transcribe") as ws:
            ws.send_json({
                "type": "config",
                "language": 123
            })

            response = ws.receive_json()
            assert response["type"] == "error"


def test_websocket_invalid_pcm():
    with TestClient(app) as c:
        with c.websocket_connect("/ws/transcribe") as ws:
            ws.send_bytes(b"\x01")

            response = ws.receive_json()
            assert response["type"] == "error"
            assert response["message"] == "Invalid PCM audio data."

            ws.send_json({"type": "flush"})
            assert ws.receive_json()["type"] == "flushed"
