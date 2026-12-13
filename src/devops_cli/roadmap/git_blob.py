"""The blobs of one commit, read in one `git cat-file --batch` process (#9476).

The source check of a refine item read each cited file again for each source that cited it, with
2 git processes and 2 spans for each read. The git spans of one item then held 0.71 MB and 1.07 MB
of 2 traces that went past the trace size limit of Tempo (#9476). This module reads many blobs in
one process, which is the batch mode of `git cat-file`, and keeps each result by path, so a file
costs at most one process.

The output of the batch mode is read as bytes and sliced by the size of each header, so a CRLF file
or a blob that is not UTF-8 cannot shift the entry of a later file. A path that the commit lacks,
and a path that is not a blob, map to no content.
"""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Final, cast

from devops_cli.config.constants import CONST_GIT_CLI
from devops_cli.core.process import run_subprocess

logger = logging.getLogger(__name__)

# The bound of one batch read: it reads the cited files of one item, which is one process.
_CAT_FILE_BATCH_TIMEOUT_SECONDS: Final[float] = 15
_MISSING_SUFFIX: Final[bytes] = b" missing"
_BLOB_TYPE: Final[bytes] = b"blob"


def read_blob(root: Path, sha: str, path: str) -> str | None:
    """The content of `path` at `sha` in `root`, read in one `git cat-file --batch` process, or
    None when the commit holds no blob there."""
    return _read_paths(root, sha, [path])[path]


class BlobReader:
    """The blobs of one item at one commit. Each path costs at most one `git cat-file --batch`
    process, and a result stays by path, so a later read of the same path starts no process."""

    def __init__(self, root: Path, sha: str) -> None:
        self.root = root
        self.sha = sha
        self._content: dict[str, str | None] = {}

    def read(self, path: str) -> str | None:
        """The content of `path` at the commit, or None when the commit holds no blob there."""
        if path not in self._content:
            self.prefetch([path])
        return self._content[path]

    def prefetch(self, paths: Iterable[str]) -> None:
        """Read each path that the cache does not hold, in one `git cat-file --batch` process."""
        wanted = list(dict.fromkeys(path for path in paths if path not in self._content))
        if wanted:
            self._content.update(_read_paths(self.root, self.sha, wanted))


def _read_paths(root: Path, sha: str, paths: Sequence[str]) -> dict[str, str | None]:
    """The content of each path of `paths` at `sha`, or None for a path that holds no blob."""
    specs = [f"{sha}:{path}" for path in paths]
    raw = _batch_output(root, specs)
    if raw is None:
        return dict.fromkeys(paths)
    content = _parse_batch(specs, raw)
    return {path: content[spec] for path, spec in zip(paths, specs, strict=True)}


def _batch_output(root: Path, specs: Sequence[str]) -> bytes | None:
    """The bytes that `git cat-file --batch` writes for `specs`, or None when the process failed."""
    try:
        proc = run_subprocess(
            [CONST_GIT_CLI, "-C", str(root), "cat-file", "--batch"],
            input="\n".join(specs) + "\n",
            env={"GIT_TERMINAL_PROMPT": "0"},
            text=False,
            quiet=True,
            timeout=_CAT_FILE_BATCH_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning(
            "The batch read of %d file(s) in %s failed (%s).",
            len(specs),
            root,
            type(exc).__name__,
        )
        return None
    if proc.returncode != 0:
        logger.warning(
            "The batch read of %d file(s) in %s failed with exit status %d.",
            len(specs),
            root,
            proc.returncode,
        )
        return None
    # The caller reads bytes, so `run_subprocess` gives bytes here, as the type of its
    # `CompletedProcess[str]` result does not say.
    return cast("bytes", proc.stdout)


def _parse_batch(specs: Sequence[str], raw: bytes) -> dict[str, str | None]:
    """The content of each spec of `raw`: the header of a spec is `<oid> <type> <size>`, and its
    content is the next `size` bytes, or `<spec> missing` for a spec that the commit lacks. A spec
    that holds no blob maps to None."""
    results: dict[str, str | None] = {}
    pos = 0
    for spec in specs:
        header_end = raw.find(b"\n", pos)
        if header_end == -1:
            results[spec] = None
            continue
        header = raw[pos:header_end]
        pos = header_end + 1
        fields = header.split()
        if header.endswith(_MISSING_SUFFIX) or len(fields) < 3 or not fields[2].isdigit():
            results[spec] = None
            continue
        size = int(fields[2])
        content = raw[pos : pos + size]
        pos += size + 1
        results[spec] = (
            content.decode("utf-8", errors="replace") if fields[1] == _BLOB_TYPE else None
        )
    return results
