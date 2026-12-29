"""WorkOS AuthKit owner sign-in: login redirect, state check, session auth."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from memory_customs import workos
from memory_customs.app import create_app
from memory_customs.config import Settings
from memory_customs.scanner import StaticScanner
from memory_customs.store import Store


@pytest.fixture()
def workos_settings(tmp_path) -> Settings:
    return Settings(
        db_path=tmp_path / "test.db",
        elcaro_base_url="http://unused.local",
        elcaro_timeout_s=1.0,
        owner_token="",
        workos_client_id="client_test_123",
        workos_api_key="sk_test_fake",
        workos_owner_email="owner@example.com",
        public_url="https://mc.example.com",
    )


@pytest.fixture()
def wstore(tmp_path) -> Store:
    s = Store(tmp_path / "wos.db")
    yield s
    s.close()


def test_login_disabled_by_default(client):
    assert client.get("/auth/login", follow_redirects=False).status_code == 404


def test_login_redirects_to_workos(workos_settings, wstore):
    app = create_app(settings=workos_settings, scanner=StaticScanner(), store=wstore)
    with TestClient(app, base_url="https://testserver") as c:
        r = c.get("/auth/login", follow_redirects=False)
        assert r.status_code == 302
        loc = r.headers["location"]
        assert loc.startswith("https://api.workos.com/user_management/authorize")
        assert "client_id=client_test_123" in loc
        assert "redirect_uri=https%3A%2F%2Fmc.example.com%2Fauth%2Fcallback" in loc
        assert "state=" in loc
        assert "mc_oauth_state" in r.headers.get("set-cookie", "")


def test_callback_rejects_bad_state(workos_settings, wstore):
    app = create_app(settings=workos_settings, scanner=StaticScanner(), store=wstore)
    with TestClient(app, base_url="https://testserver") as c:
        r = c.get("/auth/callback?code=x&state=y", follow_redirects=False)
        assert r.status_code == 400


def test_full_flow_issues_session(workos_settings, wstore, monkeypatch):
    monkeypatch.setattr(
        workos,
        "authenticate_code",
        lambda *a, **k: {"id": "user_1", "email": "Owner@Example.com"},
    )
    app = create_app(settings=workos_settings, scanner=StaticScanner(), store=wstore)
    with TestClient(app, base_url="https://testserver") as c:
        login = c.get("/auth/login", follow_redirects=False)
        state_cookie = login.cookies.get("mc_oauth_state")
        state = state_cookie.rsplit(".", 1)[0]
        r = c.get(
            f"/auth/callback?code=good&state={state}", follow_redirects=False
        )
        assert r.status_code == 303
        assert "mc_session" in r.headers.get("set-cookie", "")
        home = c.get("/").text
        assert "signed in · owner@example.com" in home
        assert "Owner sign-in" not in home
        # session authorizes owner endpoints (empty owner_token + workos on)
        pend = c.get("/memory/pending?namespace=owner")
        assert pend.status_code == 200
        # owner namespace now visible: intake lands in owner ns
        resp = c.post(
            "/intake/text",
            json={"content": "Remember the owner prefers tea.", "kind": "text"},
        )
        assert resp.status_code == 200


def test_callback_denies_non_owner(workos_settings, wstore, monkeypatch):
    monkeypatch.setattr(
        workos,
        "authenticate_code",
        lambda *a, **k: {"id": "user_2", "email": "stranger@example.com"},
    )
    app = create_app(settings=workos_settings, scanner=StaticScanner(), store=wstore)
    with TestClient(app, base_url="https://testserver") as c:
        login = c.get("/auth/login", follow_redirects=False)
        state = login.cookies.get("mc_oauth_state").rsplit(".", 1)[0]
        r = c.get(f"/auth/callback?code=good&state={state}", follow_redirects=False)
        assert r.status_code == 403
        assert "mc_session" not in (r.headers.get("set-cookie") or "")


def test_logout_clears_session(workos_settings, wstore, monkeypatch):
    monkeypatch.setattr(
        workos,
        "authenticate_code",
        lambda *a, **k: {"id": "user_1", "email": "owner@example.com"},
    )
    app = create_app(settings=workos_settings, scanner=StaticScanner(), store=wstore)
    with TestClient(app, base_url="https://testserver") as c:
        login = c.get("/auth/login", follow_redirects=False)
        state = login.cookies.get("mc_oauth_state").rsplit(".", 1)[0]
        c.get(f"/auth/callback?code=good&state={state}", follow_redirects=False)
        r = c.get("/auth/logout", follow_redirects=False)
        assert r.status_code == 303
