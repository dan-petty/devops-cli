# Design

## Decisions

- Ruff holds the rule. `ruff-check` already runs in the stages `pre-commit`, `pre-push` and `manual`, so the rule needs no new hook.
- Each entry of `[tool.ruff.lint.per-file-ignores]` ignores only the rules that its file has. The list comes from `uv run ruff check src tests --select BLE001,S110,S112 --output-format json`, sorted by path. A file with only `BLE001` hits gets an `S110` or `S112` hit refused.
- `tests/` keeps the rules, with an entry for each of its 17 files. The hits are few (29), and some of them hide a failed call from the test: the fakes at `tests/roadmap/refine/test_roadmap_refine_alert.py:76` and `tests/support/roadmap_github_store.py:83` drop a parse error with `except Exception: pass`.
- `S110` and `S112` keep Ruff's default `check-typed-exception = false`, as Bandit's B110 and B112 do. An `except OSError: pass` passes, and the `BLE001` hit of a broad `except` stays.
- `.bandit` keeps the skips of B110 and B112. Ruff's `S110` and `S112` are the same rules, and Ruff has the ignore for each file that Bandit does not have.
- `LOG`, `G004`, `PLE1205` and `PLE1206` have 0 hits, so they need no entry. Each of these rules is stable in Ruff 0.17.6, so `explicit-preview-rules` does not change them.
- To count the hits of the listed files, override the table: `uv run ruff check --config pyproject.toml --config 'lint.per-file-ignores = {}' --select BLE001,S110,S112 --statistics src tests`.

## Rejected alternatives

- A `# noqa` on each line, written by `ruff check --add-noqa`, as `C901` does: it also stops more hits in a listed file, and the review advisory keeps `BLE001` there. But it writes a `# noqa` at each of the 325 sites in 125 files under `src/` and `tests/`, and other changes edit those files now. Each `except` line becomes a changed line, and coverage counts an `except` line as missed when no test enters the handler, so the `Changed-Line Coverage` step can fall under 90 %. #8416 tracks this change.
- Restore the ratchet of #1347 (`tests/gate/swallowed_failures.py`, deleted by #8127): the owner direction of 2026-12-01 keeps a rule only where a standard tool expresses it, and the ratchet was custom code.
- One entry `"tests/**"` for the three rules: it would hide a new fake that drops an error, and the 17 entries cost 17 lines.
- Remove B110 and B112 from the skips of `.bandit`: `bandit -r src -t B110,B112` reports 38 sites, and Bandit can skip a rule only in all files or on one line with `# nosec`.
