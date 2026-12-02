"""The settings of the test suite that no test can show by starting a process (#2173)."""

from __future__ import annotations

from tests.support.check_test_settings import check_test_settings


def test_the_timeout_and_the_environment_of_the_test_suite_are_set() -> None:
    """`pyproject.toml` bounds each test and `tests/conftest.py` sets the hermetic environment.
    The check ran as the `test-settings` row of the quality gate."""
    assert check_test_settings() == 0
