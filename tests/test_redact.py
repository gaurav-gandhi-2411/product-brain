from __future__ import annotations

from brain.redact import mask, mask_with_count


def test_query_param_masked() -> None:
    t = "GET /file/a/b.png?thumbnail=true&share_token=AbC123xyz&x=1"
    out, n = mask_with_count(t)
    assert out == "GET /file/a/b.png?thumbnail=true&share_token=<share-token>&x=1"
    assert n == 1


def test_path_forms_masked() -> None:
    out, n = mask_with_count(
        "GET /api/v1/shares/EATi9LkbvX3oT/memo and DELETE /api/v1/memos/m1/shares/Bg12345678"
    )
    assert "EATi9" not in out and "Bg1234" not in out
    assert out.count("<share-token>") == 2
    assert n == 2


def test_collection_path_untouched() -> None:
    t = "POST /api/v1/memos/abc/shares -> 200"
    assert mask(t) == t


def test_json_credentials_masked() -> None:
    out, n = mask_with_count('{"name":"u","accessToken":"abc.def","password": "hunter2"}')
    assert "abc.def" not in out and "hunter2" not in out
    assert n == 2


def test_idempotent() -> None:
    once = mask("share_token=zzzzzz /shares/abcdefg")
    assert mask(once) == once
