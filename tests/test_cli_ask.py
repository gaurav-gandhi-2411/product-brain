from __future__ import annotations

import hashlib
from pathlib import Path

from fixture_db import build

from brain import retrieve
from brain.cli import scratch_copy


def test_ask_style_open_leaves_the_original_file_untouched(tmp_path: Path) -> None:
    p = build(tmp_path / "pub.db")
    before = hashlib.sha256(p.read_bytes()).hexdigest()
    with scratch_copy(p) as c:
        assert c != p
        retrieve.ensure_fact_fts(c)  # builds the search tables, writing to the copy
        assert c.stat().st_size > 0
    assert hashlib.sha256(p.read_bytes()).hexdigest() == before
    assert not c.exists()
