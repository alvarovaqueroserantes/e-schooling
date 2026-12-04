"""Uploads that fit through the edge, and say so when they do not.

The Cloudflare Free plan cuts any request body over 100 MB by closing the
connection, with no response the product could explain (ADR 032). So on the
internet one file may weigh at most `ESCHOOLING_MAX_UPLOAD_MB`, the product
sends one file per request, and the server holds the line twice:

  * in `gate.UploadLimit`, as the body arrives, before FastAPI has written it to
    a temporary file;
  * in the route, per file, against the lower of the file kind's own cap and
    the hard one, with a message that names the file and the limit.
"""

import asyncio
import importlib
from pathlib import Path

import app
import gate
import product
import pytest
import settings
from fastapi import HTTPException
from fastapi.testclient import TestClient

MB = 1024 * 1024
UPLOAD = "/api/subjects/curriculum_unit:abc/documents"


# ------------------------------------------------------- the per-file caps


@pytest.fixture
def uploading(monkeypatch, tmp_path):
    """A signed-in family uploading into a temporary folder; returns what was queued."""
    monkeypatch.setattr(app, "UPLOADS", tmp_path)
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", None)
    queued: list[list[dict]] = []

    def add_documents(account, unit_id, saved):
        queued.append(saved)
        return {"task": "eschooling_task:t"}

    monkeypatch.setattr(app.product, "add_documents", add_documents)
    app.app.dependency_overrides[app.session_of] = lambda: {"id": "family_account:f"}
    yield queued
    app.app.dependency_overrides.clear()


def test_one_file_is_saved_and_queued(uploading, tmp_path):
    client = TestClient(app.app)
    answer = client.post(UPLOAD, files={"files": ("book.pdf", b"%PDF-1.7 a book", "application/pdf")})
    assert answer.status_code == 202
    assert answer.json() == {"task": "eschooling_task:t"}
    [[saved]] = uploading
    assert saved["filename"] == "book.pdf"
    assert Path(saved["path"]).read_bytes() == b"%PDF-1.7 a book"
    assert Path(saved["path"]).parent == tmp_path


def test_a_document_over_its_cap_is_refused_by_name(uploading, tmp_path, monkeypatch):
    monkeypatch.setattr(app, "MAX_FILE_MB", 1)
    client = TestClient(app.app)
    answer = client.post(UPLOAD, files={"files": ("book.pdf", b"x" * (MB + 1), "application/pdf")})
    assert answer.status_code == 413
    assert answer.json() == {"detail": "book.pdf is larger than 1 MB"}
    assert list(tmp_path.iterdir()) == []
    assert uploading == []


def test_the_hard_cap_lowers_a_recordings_cap(uploading, monkeypatch):
    """A recording may be 500 MB on the laptop; behind the edge it stops at the cap."""
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
    client = TestClient(app.app)
    answer = client.post(UPLOAD, files={"files": ("talk.mp3", b"x" * (MB + 1), "audio/mpeg")})
    assert answer.status_code == 413
    assert answer.json() == {"detail": "talk.mp3 is larger than 1 MB"}


def test_the_hard_cap_never_raises_a_kinds_own_cap(monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 95)
    assert app.upload_cap(recording=True) == 95
    assert app.upload_cap(recording=False) == 60
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", None)
    assert app.upload_cap(recording=True) == 500
    assert app.upload_cap(recording=False) == 60


def test_the_product_is_told_each_kinds_limit_before_it_uploads(monkeypatch):
    """So the size is checked in the browser, before the edge can cut the upload."""
    client = TestClient(app.app)
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", None)
    config = client.get("/api/auth/config").json()
    assert (config["max_document_mb"], config["max_recording_mb"]) == (60, 500)

    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 95)
    config = client.get("/api/auth/config").json()
    # A recording stops at the hard cap; a book keeps its own, lower one.
    assert (config["max_document_mb"], config["max_recording_mb"]) == (60, 95)


def test_a_failure_on_the_second_file_leaves_neither_behind(uploading, tmp_path, monkeypatch):
    """The first file used to stay in the uploads folder, where nothing looks."""
    monkeypatch.setattr(app, "MAX_FILE_MB", 1)
    client = TestClient(app.app)
    answer = client.post(
        UPLOAD,
        files=[
            ("files", ("small.pdf", b"%PDF small", "application/pdf")),
            ("files", ("big.pdf", b"x" * (MB + 1), "application/pdf")),
        ],
    )
    assert answer.status_code == 413
    assert list(tmp_path.iterdir()) == []
    assert uploading == []


def test_one_file_names_its_task_after_the_file(monkeypatch):
    """One file per request would otherwise have made every task "Reading 1 documents"."""
    headings: list[str] = []
    monkeypatch.setattr(
        product, "_unit_of_the_account", lambda account, unit: {"notebook": "notebook:n", "subject": "History"}
    )
    monkeypatch.setattr(
        product.tasks, "create", lambda kind, account, heading, target=None: headings.append(heading) or "eschooling_task:t"
    )
    monkeypatch.setattr(product.tasks, "launch", lambda task, job: None)

    product.add_documents({"id": "family_account:f"}, "curriculum_unit:u", [{"path": "p", "filename": "book.pdf"}])
    product.add_documents(
        {"id": "family_account:f"}, "curriculum_unit:u",
        [{"path": "p", "filename": "a.pdf"}, {"path": "q", "filename": "b.pdf"}],
    )
    assert headings == ["Adding “book.pdf” to “History”", "Adding 2 documents to “History”"]


# ------------------------------------------------------ the cap on the body


@pytest.fixture
def capped(monkeypatch):
    """The app rebuilt with a 1 MB cap, so the middleware is wired as in LIVE."""
    for name in ("ESCHOOLING_MAX_UPLOAD_MB", "ESCHOOLING_EDGE_SECRET", "ESCHOOLING_PUBLIC_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ESCHOOLING_MAX_UPLOAD_MB", "1")
    importlib.reload(settings)
    importlib.reload(app)
    yield TestClient(app.app)
    monkeypatch.undo()
    importlib.reload(settings)
    importlib.reload(app)


REFUSAL = "that upload is larger than 1 MB; send one file at a time, each at most 1 MB"


def test_a_declared_body_over_the_cap_is_refused_before_any_route(capped):
    """No session is even looked for: the size alone is enough to answer."""
    answer = capped.post(UPLOAD, files={"files": ("talk.mp3", b"x" * (MB + gate.FRAMING_BYTES), "audio/mpeg")})
    assert answer.status_code == 413
    assert answer.json() == {"detail": REFUSAL}


def test_a_body_without_a_length_is_counted_as_it_arrives(capped):
    def chunks():
        yield b"--b\r\nContent-Disposition: form-data; name=\"files\"; filename=\"talk.mp3\"\r\n\r\n"
        for _ in range(3):
            yield b"x" * (MB // 2)

    answer = capped.post(
        UPLOAD, content=chunks(), headers={"Content-Type": "multipart/form-data; boundary=b"}
    )
    assert answer.status_code == 413
    assert answer.json() == {"detail": REFUSAL}


def test_a_file_under_the_cap_goes_on_to_the_route(capped):
    # The route's own first question is the session, and there is none.
    answer = capped.post(UPLOAD, files={"files": ("book.pdf", b"x" * (MB // 2), "application/pdf")})
    assert answer.status_code == 401


def test_only_the_upload_route_is_capped(capped):
    big = {"email": "family@example.com", "password": "x" * (2 * MB)}
    # Validation answers, not the upload cap.
    assert capped.post("/api/auth/sign-in", json=big).status_code == 422


def test_the_declared_length_is_answered_without_reading_the_body():
    """Refused before a single byte of the body is asked for."""
    reached: list[str] = []
    sent: list[dict] = []

    async def route(scope, receive, send):
        reached.append("route")

    async def receive():
        raise AssertionError("the body must not be read")

    async def send(message):
        sent.append(message)

    limit = gate.UploadLimit(route, limit_mb=1, paths=app.UPLOAD_PATHS)
    scope = {
        "type": "http", "method": "POST", "path": UPLOAD,
        "headers": [(b"content-length", str(2 * MB).encode())],
    }
    asyncio.run(limit(scope, receive, send))
    assert reached == []
    assert sent[0]["status"] == 413


def test_a_stream_is_stopped_at_the_first_chunk_past_the_cap():
    chunks = [b"x" * (MB // 2)] * 4
    read: list[int] = []

    async def receive():
        chunk = chunks[len(read)]
        read.append(len(chunk))
        return {"type": "http.request", "body": chunk, "more_body": True}

    async def route(scope, receive, send):
        while True:
            await receive()

    async def send(message):
        raise AssertionError("nothing is sent from here; the route's error handling answers")

    limit = gate.UploadLimit(route, limit_mb=1, paths=app.UPLOAD_PATHS)
    scope = {"type": "http", "method": "POST", "path": UPLOAD, "headers": []}
    with pytest.raises(HTTPException) as refused:
        asyncio.run(limit(scope, receive, send))
    assert refused.value.status_code == 413
    # 1.5 MB read, and not a byte more.
    assert len(read) == 3


def test_the_upload_route_is_the_only_path_the_cap_matches():
    assert app.UPLOAD_PATHS.fullmatch(UPLOAD)
    assert not app.UPLOAD_PATHS.fullmatch("/api/subjects/curriculum_unit:abc/material")
    assert not app.UPLOAD_PATHS.fullmatch("/api/subjects/a/b/documents")
