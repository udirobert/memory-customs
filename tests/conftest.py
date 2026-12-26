"""Shared fixtures: in-memory store + static scanner app factory."""

from __future__ import annotations

import os

os.environ.setdefault("MC_DB_PATH", "/tmp/mc-test-default.db")

import pytest
from fastapi.testclient import TestClient

from memory_customs.app import create_app
from memory_customs.config import Settings
from memory_customs.scanner import StaticScanner
from memory_customs.store import Store


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return Settings(
        db_path=tmp_path / "test.db",
        elcaro_base_url="http://unused.local",
        elcaro_timeout_s=1.0,
        owner_token="test-owner-token",
    )


@pytest.fixture()
def store(tmp_path) -> Store:
    s = Store(tmp_path / "test.db")
    yield s
    s.close()


@pytest.fixture()
def client(settings, store):
    app = create_app(settings=settings, scanner=StaticScanner(), store=store)
    with TestClient(app) as c:
        yield c


OWNER = {"X-Owner-Token": "test-owner-token"}
