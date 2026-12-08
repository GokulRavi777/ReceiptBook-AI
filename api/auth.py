"""Authentication & session token helpers for ReceiptBooks AI."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

SECRET_KEY = os.getenv("AUTH_SECRET", "receiptbooks-ai-local-secret-2026")
TOKEN_TTL_SECONDS = 60 * 60 * 24  # 24 hours

DEMO_USERS: Dict[str, Dict[str, str]] = {
    "owner@receiptbooks.ai": {
        "password": "Demo@2026",
        "name": "Gokul R",
        "role": "Owner",
        "avatar": "GR",
    },
    "cfo@receiptbooks.ai": {
        "password": "Books@2026",
        "name": "Sairam S",
        "role": "Accountant",
        "avatar": "SS",
    },
}

security = HTTPBearer(auto_error=False)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def create_token(email: str) -> str:
    user = DEMO_USERS[email]
    payload = {
        "sub": email,
        "name": user["name"],
        "role": user["role"],
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(SECRET_KEY.encode("utf-8"), raw, hashlib.sha256).digest()
    return f"{_b64(raw)}.{_b64(sig)}"


def verify_token(token: str) -> Dict[str, Any]:
    try:
        raw_b64, sig_b64 = token.split(".", 1)
        raw = _unb64(raw_b64)
        sig = _unb64(sig_b64)
        expected = hmac.new(SECRET_KEY.encode("utf-8"), raw, hashlib.sha256).digest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("Invalid signature")
        payload = json.loads(raw.decode("utf-8"))
        if payload.get("exp", 0) < time.time():
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired session: {exc}",
        )


def authenticate_user(email: str, password: str) -> Optional[Dict[str, Any]]:
    user = DEMO_USERS.get(email.strip().lower())
    if not user or not hmac.compare_digest(user["password"], password):
        return None
    return {
        "email": email.strip().lower(),
        "name": user["name"],
        "role": user["role"],
        "avatar": user["avatar"],
        "token": create_token(email.strip().lower()),
    }


def get_current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> Dict[str, Any]:
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return verify_token(creds.credentials)
