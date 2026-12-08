"""FastAPI backend auth and endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from api.server import app

client = TestClient(app)


def test_auth_login_and_protected_endpoints():
    # Unauthenticated request to /api/meta should return 401
    r_unauth = client.get("/api/meta")
    assert r_unauth.status_code == 401

    # Demo accounts endpoint returns available demo credentials
    r_demo = client.get("/api/auth/demo-accounts")
    assert r_demo.status_code == 200
    demos = r_demo.json()
    assert len(demos) >= 2

    # Wrong password rejected
    r_bad = client.post("/api/auth/login", json={"email": "owner@receiptbooks.ai", "password": "wrong"})
    assert r_bad.status_code == 401

    # Valid demo login succeeds and unlocks protected endpoints
    r_ok = client.post("/api/auth/login", json={"email": "owner@receiptbooks.ai", "password": "Demo@2026"})
    assert r_ok.status_code == 200
    token = r_ok.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/meta", headers=headers).status_code == 200
    assert client.get("/api/dashboard", headers=headers).status_code == 200
    assert client.get("/api/statements", headers=headers).status_code == 200
    assert client.get("/api/reconcile", headers=headers).status_code == 200
    assert client.post("/api/ask", headers=headers, json={"question": "What is our cash balance now?"}).status_code == 200
