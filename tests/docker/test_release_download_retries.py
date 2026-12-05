"""The downloads of a release archive (#4223).

A GitHub outage with HTTP 504 answers failed the checks of two pull requests three or four times
in a row. Each release download of the `Dockerfile` keeps its pinned checksum.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from tests.support.dockerfile import stages
from tests.support.paths import REPO_ROOT

DOCKERFILE = REPO_ROOT / "Dockerfile"


def words_text(words: list[str]) -> str:
    """The words of one Dockerfile instruction as one text."""
    return " ".join(words)


def downloads_a_github_release(text: str) -> bool:
    """Whether a URL in the text has the host `github.com` and a release download path."""
    urls = (urlsplit(url) for url in re.findall(r"https?://[^\s'\"]+", text))
    return any(url.hostname == "github.com" and "/releases/download/" in url.path for url in urls)


def test_every_release_download_of_the_dockerfile_keeps_its_pinned_checksum() -> None:
    """The retry weakens no check: an instruction that names a GitHub release URL also checks a
    SHA-256 of 64 hexadecimal digits with `sha256sum`."""
    unchecked = [
        words_text(words)
        for stage in stages(DOCKERFILE.read_text(encoding="utf-8")).values()
        for words in stage
        if downloads_a_github_release(words_text(words))
        and not (
            "sha256sum" in words_text(words) and re.search(r"\b[0-9a-f]{64}\b", words_text(words))
        )
    ]

    assert unchecked == []


def test_a_release_download_is_told_by_the_host_of_its_url_and_not_by_a_substring() -> None:
    """A URL on another host that names `github.com/` and a release path in its query is no
    GitHub release download."""
    assert [
        downloads_a_github_release(text)
        for text in (
            "curl -fsSL https://github.com/o/r/releases/download/v1/a.tgz -o a.tgz",
            "curl https://example.com/?u=github.com/o/r/releases/download/v1/a.tgz",
            "curl https://github.com.example.com/o/r/releases/download/v1/a.tgz",
            "echo no url",
        )
    ] == [True, False, False, False]
