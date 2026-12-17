"""Shared fixtures: redirect the JSON data dirs to a throwaway temp folder so tests
never read or write the real collections/study files."""
from __future__ import annotations

import pytest

from app.services import collections, study


@pytest.fixture(autouse=True)
def _tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(collections, "COLLECTIONS_DIR", tmp_path / "collections")
    monkeypatch.setattr(study, "STUDY_DIR", tmp_path / "study")
    yield
