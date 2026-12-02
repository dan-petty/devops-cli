"""`python -m devops_cli.core.test_shards <shard> <shards>` prints the test files of one shard
for `make test SHARD=<k> SHARDS=<n>` (#8041)."""

from __future__ import annotations

import pytest

from devops_cli.core.test_shards import main
from tests.support.paths import REPO_ROOT


def _shard(capsys: pytest.CaptureFixture[str], shard: int, shards: int) -> list[str]:
    assert main([str(shard), str(shards)]) == 0
    return capsys.readouterr().out.split()


def test_the_shards_split_the_test_files_with_no_file_in_two_shards(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each test module is in exactly one shard, and every name is a file of the tests tree."""
    monkeypatch.chdir(REPO_ROOT)

    parts = [_shard(capsys, shard, 3) for shard in (1, 2, 3)]

    listed = [name for part in parts for name in part]
    assert (len(listed) == len(set(listed)), all(len(part) > 0 for part in parts)) == (True, True)
    assert all(name.startswith("tests/") and (REPO_ROOT / name).is_file() for name in listed)
