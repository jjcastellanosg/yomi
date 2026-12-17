"""Path-traversal hardening for slug-keyed JSON files.

A transfer bundle is a file from another machine, so a hostile `slug` must not be
able to steer a write outside the data directory. These tests pin that guard.
"""
from __future__ import annotations

import pytest

from app.services import collections, study, transfer

SAFE_SLUGS = ["jlpt-n2", "gesu_test", "会議-pool", "a", "A1_b-2"]
HOSTILE_SLUGS = ["../evil", "a/b", "..", ".", "foo/../bar", "", "with space", None, 123]


def test_is_safe_slug():
    for s in SAFE_SLUGS:
        assert collections.is_safe_slug(s), s
    for s in HOSTILE_SLUGS:
        assert not collections.is_safe_slug(s), s


def test_path_rejects_unsafe_slug():
    for s in ["../evil", "a/b", "..", ""]:
        with pytest.raises(ValueError):
            collections._path(s)
        with pytest.raises(ValueError):
            study._path(s)


def test_read_tolerates_unsafe_slug():
    # A read with a hostile slug must not crash and must not reach another file.
    assert collections._read("../../etc/passwd") is None
    assert study._read("../../x")["cards"] == {}


def _bundle(slug, items=None):
    return {
        "yomi_export": transfer.BUNDLE_VERSION,
        "exported_at": "2026-12-17T00:00:00+00:00",
        "collections": [
            {"slug": slug, "name": slug, "items": items or [], "updated_at": "x"}
        ],
    }


def test_import_happy_path():
    res = transfer.import_bundle(
        _bundle("mydeck", items=[{"term": "猫", "reading": "ねこ", "meaning_en": "cat"}])
    )
    assert res["collections_added"] == 1
    assert collections._read("mydeck")["items"][0]["term"] == "猫"


def test_import_rejects_hostile_collection_slug():
    with pytest.raises(ValueError, match="invalid collection id"):
        transfer.import_bundle(_bundle("../../pwned"))


def test_import_rejects_hostile_study_slug():
    b = _bundle("ok")
    b["study"] = {"../evil": {"cards": {}, "daily": {}}}
    with pytest.raises(ValueError, match="invalid study id"):
        transfer.import_bundle(b, restore_study=True)


def test_hostile_bundle_writes_nothing():
    # A good collection sharing a bundle with a hostile one is NOT written:
    # validation happens up front, so the whole import is rejected atomically.
    bundle = _bundle("good", items=[{"term": "犬", "meaning_en": "dog"}])
    bundle["collections"].append(
        {"slug": "../../pwned", "name": "x", "items": [], "updated_at": "x"}
    )
    with pytest.raises(ValueError):
        transfer.import_bundle(bundle)
    assert collections._read("good") is None
    assert list(collections.COLLECTIONS_DIR.glob("*.json")) == []
