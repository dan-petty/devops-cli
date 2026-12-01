"""The image of a Python container that a command starts when the caller names none (#6410)."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from devops_cli.config.defaults import default_python_image


def test_the_default_python_image_is_the_slim_image_of_the_running_python(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An update of the interpreter moves the image with no edit of the source."""
    monkeypatch.setattr(sys, "version_info", SimpleNamespace(major=3, minor=13))

    assert default_python_image() == "python:3.13-slim"
