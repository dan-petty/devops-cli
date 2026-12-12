"""Shard the test suite by recorded module durations: `python -m devops_cli.core.test_shards <shard> <shards>`.

`make test SHARD=<k> SHARDS=<n>` passes the list to pytest (#3050, #2371, #5247, #7577).
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

from pydantic import NonNegativeFloat, TypeAdapter

from devops_cli.config.constants import (
    CONST_CI_TEST_DURATIONS_PATH,
    CONST_PYTHON_FILE_SUFFIX,
    CONST_SOURCE_ROOT_DIR,
    CONST_TEST_FILE_PREFIX,
    CONST_TESTS_ROOT_DIR,
)

# The record of `CONST_CI_TEST_DURATIONS_PATH`: the path of each test module and its seconds.
_DURATIONS: TypeAdapter[dict[str, float]] = TypeAdapter(dict[str, NonNegativeFloat])


def is_test_module(path: Path | str) -> bool:
    """Whether a path names a test module, a `test_*.py` file."""
    named = Path(path)
    return (
        named.name.startswith(CONST_TEST_FILE_PREFIX) and named.suffix == CONST_PYTHON_FILE_SUFFIX
    )


def directory_modules(directory: str, root: Path) -> list[str]:
    """The files a directory argument stands for, as sorted repo-relative paths: the test modules
    inside a directory of tests/, and the Python modules inside a directory of src/, at any depth.
    The list is empty for a directory elsewhere, and for one that holds no such file (#2868)."""
    tree = next(iter(Path(os.path.normpath(directory)).parts), "")
    if tree not in (CONST_SOURCE_ROOT_DIR, CONST_TESTS_ROOT_DIR):
        return []
    found = (root / directory).rglob(f"*{CONST_PYTHON_FILE_SUFFIX}")
    return sorted(
        file.relative_to(root).as_posix()
        for file in found
        if file.is_file() and (tree == CONST_SOURCE_ROOT_DIR or is_test_module(file))
    )


def recorded_durations(root: Path) -> dict[str, float]:
    """The recorded seconds of each test module, as paths from the repository root, from the file
    `CONST_CI_TEST_DURATIONS_PATH` under `root` that `devops test durations` writes (#5247); none
    when the tree holds no such file. A file that is no map of paths to seconds raises
    `pydantic.ValidationError`."""
    path = root / CONST_CI_TEST_DURATIONS_PATH
    if not path.is_file():
        return {}
    return _DURATIONS.validate_json(path.read_bytes())


def shard_test_files(shard: int, shards: int, root: Path) -> list[str]:
    """The sorted repo-relative paths of the test modules of shard `shard` of `shards` (#2371).

    A module weighs its recorded seconds (`recorded_durations`, #5247). A module that the record
    does not hold weighs its lines at the seconds per line of the recorded modules, and with no
    recorded module every module weighs its lines. The modules go one by one, heaviest first
    (then by path), to the shard with the least weight so far, and a tie goes to the lower shard.
    Every runner reads the same tree and the same record, so every runner computes the same lists.
    A stale record only unbalances the shards: each module of the tree is in one shard, and a
    recorded module that the tree no longer holds is in none.
    """

    def line_count(module: str) -> int:
        with (root / module).open("rb") as handle:
            return sum(1 for _ in handle)

    lines = {module: line_count(module) for module in directory_modules(CONST_TESTS_ROOT_DIR, root)}
    recorded = {
        module: seconds for module, seconds in recorded_durations(root).items() if module in lines
    }
    recorded_lines = sum(lines[module] for module in recorded)
    rate = math.fsum(recorded.values()) / recorded_lines if recorded_lines else 1.0
    weighted = sorted(
        ((recorded.get(module, count * rate), module) for module, count in lines.items()),
        key=lambda item: (-item[0], item[1]),
    )
    weights = [0.0] * shards
    parts: list[list[str]] = [[] for _ in range(shards)]
    for weight, module in weighted:
        lightest = weights.index(min(weights))
        weights[lightest] += weight
        parts[lightest].append(module)
    return sorted(parts[shard - 1])


def main(argv: list[str]) -> int:
    """Print the sorted test files of shard `argv[0]` of `argv[1]`, one line, space separated."""
    shard, shards = int(argv[0]), int(argv[1])
    print(*shard_test_files(shard, shards, Path.cwd()))
    return 0


__all__ = [
    "directory_modules",
    "is_test_module",
    "main",
    "recorded_durations",
    "shard_test_files",
]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
