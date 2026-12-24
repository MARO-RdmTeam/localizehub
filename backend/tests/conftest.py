from __future__ import annotations

import os
import pathlib
import sys

BACKEND = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

TEST_DB = BACKEND / "test_localizehub.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["DEBUG"] = "true"
os.environ["DEFAULT_PLAN"] = "studio"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["SMTP_HOST"] = ""
os.environ["BREVO_API_KEY"] = ""
os.environ["MAILJET_API_KEY"] = ""
os.environ["MAILJET_API_SECRET"] = ""
os.environ["RATE_LIMIT_PER_MINUTE"] = "100000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import limiter  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    limiter.reset()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db_session():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def register(client, email="dev@example.com", name="Dev", password="password123"):
    resp = client.post("/api/auth/register", json={"email": email, "name": name, "password": password})
    assert resp.status_code == 201, resp.text
    return resp.json()


def auth_headers(client, email="dev@example.com", name="Dev", password="password123"):
    reg = register(client, email, name, password)
    token = reg.get("dev_verify_token")
    assert token, "DEBUG mode must return dev_verify_token when SMTP is not configured"
    verify = client.post("/api/auth/verify-email", json={"token": token})
    assert verify.status_code == 200, verify.text
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def make_project(client, headers, name="Test Game", source="en", targets=("ar",)):
    resp = client.post(
        "/api/projects",
        headers=headers,
        json={"name": name, "description": "desc", "source_language": source, "target_languages": list(targets)},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def upload(client, headers, project_id, filename, content):
    return client.post(
        f"/api/projects/{project_id}/files",
        headers=headers,
        files={"file": (filename, content.encode("utf-8"), "text/plain")},
    )


def set_translation(client, headers, string_id, lang, text=None, status=None):
    body = {"language_code": lang}
    if text is not None:
        body["text"] = text
    if status is not None:
        body["status"] = status
    return client.patch(f"/api/strings/{string_id}/translation", headers=headers, json=body)
