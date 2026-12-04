"""Verify that pytest turns unexcepted warnings into errors (#1878)."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _pyproject_filterwarnings() -> list[str]:
    pyproject = tomllib.loads((_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return list(pyproject["tool"]["pytest"]["ini_options"]["filterwarnings"])


def test_unexcepted_warning_fails_under_project_filterwarnings(pytester: pytest.Pytester) -> None:
    """Negative control: an unexcepted DeprecationWarning fails with non-zero exit code."""
    filters = _pyproject_filterwarnings()
    pytester.makepyprojecttoml(
        "[tool.pytest.ini_options]\n"
        'asyncio_mode = "auto"\n'
        'asyncio_default_fixture_loop_scope = "function"\n'
        f"filterwarnings = {json.dumps(filters)}\n"
    )
    pytester.makepyfile(
        test_sample="""
        import warnings

        def test_emits_deprecation_warning() -> None:
            warnings.warn(
                "unexpected deprecation for policy check",
                DeprecationWarning,
                stacklevel=1,
            )
        """
    )

    result = pytester.runpytest("-q")

    assert result.ret != 0
    result.stdout.fnmatch_lines(["*DeprecationWarning: unexpected deprecation for policy check*"])
