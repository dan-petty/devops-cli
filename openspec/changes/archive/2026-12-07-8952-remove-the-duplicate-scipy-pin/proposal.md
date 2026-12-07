# Remove the duplicate scipy pin in pyproject.toml

## Why

Closes #8952. `pyproject.toml` lists `"scipy==1.18.1"` twice in `[project].dependencies` (lines 75 and 76): #8622 added the first and #8664, which branched after it, added the second. The duplicate does not change the install, since `uv.lock` holds one entry and the wheel metadata one requirement, but a person who changes one line must also find the other.

## What Changes

- Delete the second `"scipy==1.18.1"` line. `uv.lock` does not change.

## Capabilities

None. The change removes one line of a manifest, so it carries no spec delta (`skip_specs`).

## Impact

No install change. A drift between two pins would stop `uv lock`, and an identical duplicate stays quiet, so the line has no function.

## Feasibility

After the change `grep -c '"scipy==' pyproject.toml` prints 1, `uv lock --check` exits 0, `git diff --stat -- uv.lock` prints nothing, and `uv run deptry src` finds no problem (`src/devops_cli/roadmap/effect.py` and `version_compare.py` import scipy, so the pin stays).

## Existing Tool Considered

uv (`uv lock --check`, a pre-commit hook), deptry, validate-pyproject and pyproject-fmt: none reports an identical duplicate requirement, and a custom check costs more than this one-line problem, so the change builds nothing.
