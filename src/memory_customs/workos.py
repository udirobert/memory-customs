"""WorkOS AuthKit owner sign-in.

The sprite runs the OAuth2 authorization-code flow against WorkOS:

1. ``GET /auth/login`` redirects the owner to WorkOS AuthKit.
2. WorkOS redirects back to ``GET /auth/callback`` with a code.
3. The sprite exchanges the code at ``/user_management/authenticate``.
   WorkOS requires ``client_secret`` (the API key) in the JSON body — the
   Sprites gateway connectors can only inject transport credentials
   (headers/URL), not body fields, so ``WORKOS_API_KEY`` lives in the
   service environment and is never committed.
4. On success we mint our own session token (stored hashed in SQLite) and
   set an HttpOnly cookie. Owner-gated endpoints accept either that cookie
   or the legacy ``X-Owner-Token`` header.
"""

from __future__ import annotations

import httpx

AUTHORIZE_URL = "https://api.workos.com/user_management/authorize"
AUTHENTICATE_URL = "https://api.workos.com/user_management/authenticate"


def authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    from urllib.parse import urlencode

    return f"{AUTHORIZE_URL}?{urlencode({
        'client_id': client_id,
        'redirect_uri': redirect_uri,
        'response_type': 'code',
        'provider': 'authkit',
        'state': state,
    })}"


def authenticate_code(api_key: str, client_id: str, code: str) -> dict | None:
    """Exchange an AuthKit code; return the user profile or None."""
    try:
        resp = httpx.post(
            AUTHENTICATE_URL,
            json={
                "grant_type": "authorization_code",
                "client_id": client_id,
                "client_secret": api_key,
                "code": code,
            },
            timeout=30,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        user = data.get("user") or {}
        if not user.get("id") or not user.get("email"):
            return None
        return user
    except Exception:
        return None
