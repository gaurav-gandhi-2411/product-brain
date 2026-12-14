from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fixture_db import build

from brain import retrieve
from brain.cli import PUBLIC_DB, ask_db_plan, scratch_copy


def test_ask_style_open_leaves_the_original_file_untouched(tmp_path: Path) -> None:
    p = build(tmp_path / "pub.db")
    before = hashlib.sha256(p.read_bytes()).hexdigest()
    with scratch_copy(p) as c:
        assert c != p
        retrieve.ensure_fact_fts(c)  # builds the search tables, writing to the copy
        assert c.stat().st_size > 0
    assert hashlib.sha256(p.read_bytes()).hexdigest() == before
    assert not c.exists()


def test_learn_writes_in_place_except_to_the_public_db(tmp_path: Path) -> None:
    work = str(tmp_path / "work.db")
    assert ask_db_plan(work, learn=False) is True  # read-only ask works on a copy
    assert ask_db_plan(work, learn=True) is False  # learning writes to the working copy
    assert ask_db_plan(None, learn=True) is False
    with pytest.raises(SystemExit, match="committed"):
        ask_db_plan(str(PUBLIC_DB), learn=True)
    assert ask_db_plan(str(PUBLIC_DB), learn=False) is True
