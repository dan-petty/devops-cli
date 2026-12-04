# Proposal: #8409

## Why

No check limits swallowed errors in this repository since #8127 deleted `tests/gate/` on 2026-12-02 (#8409). The `swallowed-failures` ratchet of #1347 kept a ceiling for each file of `src/` over the hits of Ruff's `BLE001`, `S110` and `S112`. The design of #8041 marked the drop as a decision of the owner. The owner direction of 2026-12-01 keeps a rule where a standard tool expresses it, and Ruff expresses this one. Now a new swallowed error fails no check, and the count can only grow. `tests/fixtures/swallowed_failures_ceilings.json` stays in the tree, and nothing reads it. `.bandit` skips B110 and B112 and names the deleted ratchet as the reason. The comment of `[tool.ruff.lint]` names #423, which is closed, as the owner of `BLE001`.

## What Changes

- `[tool.ruff.lint]` of `pyproject.toml` selects `BLE001`, `S110` and `S112`, and the log rules `LOG`, `G004`, `PLE1205` and `PLE1206`, which have no hit today.
- `[tool.ruff.lint.per-file-ignores]` lists each file of `src/` and `tests/` that has a hit of `BLE001`, `S110` or `S112` today, with only the rules that the file has: 108 files of `src/` and 17 files of `tests/`. A comment above it names #8409, and tells a person not to add a new file and to remove the entry of a fixed rule.
- The comment that names #423 goes.
- `tests/fixtures/swallowed_failures_ceilings.json` goes.
- `.bandit` keeps the skips of B110 and B112, and its comment says that Ruff's `S110` and `S112` hold the rule.
- `CONTRIBUTING.md`, `docs/SDLC.md` and `docs/TESTING.md` name the new rules. `docs/TESTING.md` no longer lists the deleted `test_swallowed_failures_check.py`.
- The capability `check-definitions` gets two requirements: Ruff refuses a new swallowed error, and Ruff checks the log calls. The change has a spec delta because the hook `ruff-check` now refuses a commit that it accepted before, and a contributor sees that.

## Capabilities

Modified: `check-definitions`.

## Impact

- The hooks `ruff-check` (pre-commit, pre-push and manual stages), `make lint` and the job `Static Analysis` refuse a swallowed error in a file that the table does not list, and a log call with an f-string message or with the wrong number of arguments.
- A listed file can still get more hits of its listed rules. Ruff has no count for each file. The `devops review` advisory adds `BLE001` with `--extend-select` (`src/devops_cli/security/ruff.py`), and Ruff applies the table there too, so the advisory no longer reports a new blind `except` in a listed file. #8416 replaces the table with a `# noqa` on each line, which closes both gaps.
- The change touches no file under `src/`.

## Feasibility

- Ruff 0.17.6 (the pin of `uv.lock`), `uv run ruff check src --select BLE001,S110,S112 --statistics`: `BLE001` 257, `S110` 30, `S112` 9 in 108 files. Over `tests`: `BLE001` 22, `S110` 5, `S112` 2 in 17 files (after #8404 deleted one file). Over `.github`: 0.
- `uv run ruff check src tests --select LOG,G004,PLE1205,PLE1206`: "All checks passed!".
- Before the change, `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/probe_8409.py -` on a module with `except Exception: continue`, `except Exception: pass` and `log.warning(f"failed: {exc}")` exits 0. After the change, it reports `S112`, `S110`, `BLE001` and `G004` and exits 1. With the name of a listed file that has only `BLE001`, it reports `S112`, `S110` and `G004`.
- `git grep -n swallowed_failures_ceilings` finds the name only in `CHANGELOG.md` and archived changes.
- `uv run bandit -r src -t B110,B112 --severity-level low` reports 29 B110 and 9 B112, so the skips stay.
- The change fits one pull request.

## Existing Tool Considered

Ruff covers the need: `BLE001` (flake8-blind-except), `S110` and `S112` (flake8-bandit), `LOG` (flake8-logging), `G004` (flake8-logging-format), and `PLE1205` and `PLE1206` (Pylint). Ruff's `per-file-ignores` holds the files with old hits. No code is built. The change deletes the orphan fixture `tests/fixtures/swallowed_failures_ceilings.json`.
