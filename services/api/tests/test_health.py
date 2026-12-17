from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tm_api.config import get_settings
from tm_api.main import app


def test_health_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["service"] == "tm-api"
        assert body["curated_dataset_ready"] is False
    finally:
        get_settings.cache_clear()
