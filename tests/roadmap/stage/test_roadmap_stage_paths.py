"""`devops roadmap stage`: the callers of a function in the files of a commit (#3307)."""

from __future__ import annotations

import pytest

# The files under `src/` that hold the name of a function as a word, and whether each calls it
# (#4467). `asyncio.TaskGroup` and `scan_fix` were callers of the refused replies.
_CALLER_CASES = [
    pytest.param("build_plan", "problems = build_plan(plan)\n", True, id="call"),
    pytest.param("_fix", "self._fix(check, log)\n", True, id="call-of-a-method"),
    pytest.param("build_plan", '"""Run build_plan(plan) first."""\n', False, id="string"),
    pytest.param("_fix", "result = scan_fix(log)\n", False, id="longer-name"),
    pytest.param("build_plan", "from a import build_plan\n", False, id="import-only"),
]


@pytest.mark.parametrize(("name", "text", "calls"), _CALLER_CASES)
def test_a_caller_is_a_file_that_calls_the_function(name: str, text: str, calls: bool) -> None:
    from devops_cli.roadmap.stage.stage_paths import calling_files

    defined = f"class Run:\n    def {name}(self) -> None: ...\n"

    found = calling_files({"src/a.py": defined, "src/b.py": text}, name)

    assert found == (["src/b.py"] if calls else [])


def test_a_class_has_no_caller() -> None:
    """`TaskGroup` of `step_files.py` is a class, and `asyncio.TaskGroup()` called another one."""
    from devops_cli.roadmap.stage.stage_paths import calling_files

    modules = {
        "src/step_files.py": "class TaskGroup: ...\n",
        "src/pool.py": "async with asyncio.TaskGroup() as group: ...\n",
    }

    assert calling_files(modules, "TaskGroup") == []
