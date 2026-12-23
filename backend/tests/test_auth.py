from __future__ import annotations

from conftest import auth_headers, register


def test_register_verify_login_flow(client):
    reg = register(client, "alice@example.com", "Alice")
    assert "dev_verify_token" in reg

    # Login is blocked before verification
    blocked = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "password123"})
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "email_not_verified"

    # Invalid token is rejected
    bad = client.post("/api/auth/verify-email", json={"token": "not-a-real-token-123"})
    assert bad.status_code == 400

    ok = client.post("/api/auth/verify-email", json={"token": reg["dev_verify_token"]})
    assert ok.status_code == 200
    # Token cannot be reused
    again = client.post("/api/auth/verify-email", json={"token": reg["dev_verify_token"]})
    assert again.status_code == 400

    login = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "password123"})
    assert login.status_code == 200
    body = login.json()
    assert body["user"]["email"] == "alice@example.com"
    assert body["workspace"]["role"] == "owner"
    assert body["workspace"]["plan"] == "studio"

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["user"]["name"] == "Alice"


def test_duplicate_email_and_wrong_password(client):
    register(client, "bob@example.com", "Bob")
    dup = client.post("/api/auth/register", json={"email": "BOB@example.com", "name": "Bob2", "password": "password123"})
    assert dup.status_code == 409
    client.post("/api/auth/verify-email", json={"token": register(client, "carl@example.com", "Carl")["dev_verify_token"]})
    bad = client.post("/api/auth/login", json={"email": "carl@example.com", "password": "wrong-password"})
    assert bad.status_code == 401
    assert "Invalid" in bad.json()["detail"]


def test_password_reset_flow(client):
    register(client, "dana@example.com", "Dana")
    forgot = client.post("/api/auth/forgot-password", json={"email": "dana@example.com"})
    assert forgot.status_code == 200
    token = forgot.json()["dev_reset_token"]

    reset = client.post("/api/auth/reset-password", json={"token": token, "new_password": "newpassword456"})
    assert reset.status_code == 200
    # Reset link is single-use
    reuse = client.post("/api/auth/reset-password", json={"token": token, "new_password": "anotherpassword"})
    assert reuse.status_code == 400

    old = client.post("/api/auth/login", json={"email": "dana@example.com", "password": "password123"})
    assert old.status_code in (401, 403)
    new = client.post("/api/auth/login", json={"email": "dana@example.com", "password": "newpassword456"})
    assert new.status_code == 200

    # Unknown email returns the same generic message (no account enumeration)
    unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert "dev_reset_token" not in unknown.json()


def test_profile_and_change_password(client):
    headers = auth_headers(client, "erin@example.com", "Erin")
    upd = client.patch("/api/auth/me", headers=headers, json={"name": "Erin M."})
    assert upd.status_code == 200
    assert upd.json()["user"]["name"] == "Erin M."

    wrong = client.post("/api/auth/change-password", headers=headers, json={"current_password": "nope", "new_password": "brandnew123"})
    assert wrong.status_code == 400
    ok = client.post("/api/auth/change-password", headers=headers, json={"current_password": "password123", "new_password": "brandnew123"})
    assert ok.status_code == 200
    login = client.post("/api/auth/login", json={"email": "erin@example.com", "password": "brandnew123"})
    assert login.status_code == 200


def test_protected_routes_require_auth(client):
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.token.value"}).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer "}).status_code == 401


def test_weak_password_rejected(client):
    resp = client.post("/api/auth/register", json={"email": "weak@example.com", "name": "W", "password": "short"})
    assert resp.status_code == 422
