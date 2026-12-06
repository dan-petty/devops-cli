# Tasks

## 1. Behavior: a proposed record names the active change of its issue

- [x] 1.1 Write the failing cases in `tests/docs/test_docs_adr_records.py`: a proposed record with `issue: 4` and `active_issues=frozenset()` gives one problem that names the file and issue 4; the same record with `active_issues=frozenset({4})` gives no problem for that rule; a proposed record with no `issue` gives one problem; the records with `issue: 4` and `issue: 5` with `active_issues=frozenset({4})` give a problem for the record with issue 5 only; an accepted record with `issue: 5` and `active_issues=frozenset()` gives no problem for that rule; `record_problems(texts)` with no keyword raises `TypeError`; `active_change_issues(tmp_path)` with the folders `openspec/changes/12-a/` and `openspec/changes/archive/2026-01-01-13-b/` and the file `openspec/changes/14-c.md` gives `frozenset({12})`; and a root with no change folder gives `frozenset()`. Give the fixture `0004-draft` `issue: 4` and pass `active_issues=frozenset({4})` in its test, and pass `active_issues=frozenset()` in every other call of the file.
  - Verification: `$ uv run pytest -n 0 tests/docs/test_docs_adr_records.py`
- [x] 1.2 Add `active_change_issues`, the module constant `_CHANGE_NAME` on `CONST_OPENSPEC_CHANGE_NAME_RE`, the keyword `active_issues` of `record_problems`, and `_active_change_problems` with the two messages of `design.md` D1 to `src/devops_cli/docs/adr_records.py`, and name the rule in the module docstring and in `__all__`.
  - Verification: `$ uv run pytest -n 0 tests/docs/test_docs_adr_records.py`
- [x] 1.3 Pass `active_issues=active_change_issues(REPO_ROOT)` in `tests/invariants/test_adr_records.py`, import the function, and name the rule in the module docstring of that test.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py`

## 2. Behavior: a citation that wraps after ADR

- [x] 2.1 Write the failing case in `tests/invariants/test_adr_superseded_citations.py`: `_cited("(ADR\n    # 0016)", {16})` gives the citation on line 1, and `_cited` of the same text with no superseded record gives nothing. Write the text with the `\n` escape, in one source line, so the scan of this test file finds no wrap of its own.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_superseded_citations.py`
- [x] 2.2 Replace `_ADR` and the per-line loop of `tests/invariants/test_adr_superseded_citations.py` with the pattern and the helpers of `design.md` D2, so the test reads the whole text and counts the line from the offset of the match. Then move the two wrapped citations of a superseded record: `src/devops_cli/roadmap/status_sync.py:23` cites `ADR 0042`, and `tests/invariants/test_hermetic_floor.py:232` cites `ADR 0056`.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_superseded_citations.py tests/invariants/test_hermetic_floor.py`

## 3. Config: the template heading hook

- [x] 3.1 Add `.rumdl-adr.toml` with the `[global] enable` and the `[MD043] headings` list of `design.md` D3.
  - Verification: `$ uv run rumdl check --config .rumdl-adr.toml docs/adr/0056-tests-double-edges-and-ratchet-programs.md`
- [x] 3.2 Add the second `rumdl-check` hook with the name `rumdl check (ADR template headings)`, the alias `rumdl-adr-template`, the `args`, the `files` pattern and the comment of `design.md` D3 to the `rumdl-pre-commit` block of `.pre-commit-config.yaml`.
  - Verification: `$ uv run pre-commit run rumdl-adr-template --all-files`
- [x] 3.3 Prove the file set of each hook: an old record skips both hooks, and the README passes `rumdl check` and skips the template hook.
  - Verification: `$ uv run pre-commit run rumdl-check --files docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md && uv run pre-commit run rumdl-check --files docs/adr/README.md`
- [x] 3.4 Prove that a renamed heading fails: copy ADR 0056 to a temporary record after ADR 0055, rename `## Considered Options` to `## Options`, run the template hook on it, and delete the temporary file before the commit.
  - Verification: `$ cp docs/adr/0056-tests-double-edges-and-ratchet-programs.md docs/adr/0056-temp-record.md && sed -i 's/^## Considered Options$/## Options/' docs/adr/0056-temp-record.md && ! uv run pre-commit run rumdl-adr-template --files docs/adr/0056-temp-record.md && rm docs/adr/0056-temp-record.md`

## 4. Data: the three merged records and the budget of the records in force

- [x] 4.1 Set `status: accepted` and `body-hash` on ADR 0027, ADR 0030 and ADR 0036, and leave each body as it is (`design.md` D7).
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py`
- [x] 4.2 Write the count and the total of the records in force in the comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`, and raise the cap to 12,000 (`design.md` D7).
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_limit_classes.py`
- [x] 4.3 Regenerate the index of `docs/adr/README.md` from the new statuses.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 5. Documents: the rules page and the two specs

- [x] 5.1 Correct `docs/adr/README.md` with the eleven changes of `design.md` D4, and leave the generated index and the length paragraph as they are.
  - Verification: `$ uv run devops docs check`
- [x] 5.2 Write the Purpose lines of `design.md` D5 into `openspec/specs/adr-records/spec.md` and `openspec/specs/adr-rumdl-hook/spec.md`, in the commit that archives this change.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`
- [x] 5.3 Run the acceptance commands of #8476 and post the result: the four test files pass, `make lint` passes, the archived changes validate, `devops docs check` passes, and the release title check accepts `feat(adr): refuse a proposed record with no active change` for a change that touches `src/`.
  - Verification: `$ uv run pytest -n 0 tests/docs/test_docs_adr_records.py tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py && make lint && uv run pre-commit run openspec-archived --all-files && uv run devops docs check && mkdir -p .data/agent/scratch && git diff --name-only origin/main...HEAD > .data/agent/scratch/changed.txt && uv run python -m devops_cli.github.release_title --title "feat(adr): refuse a proposed record with no active change" --files .data/agent/scratch/changed.txt`

## Workflow follow-up

- Archive the change as the last commit of the pull request that closes the issue: `uv run devops openspec archive 8476-refuse-a-proposed-record-with-no`.
- The follow-up `test(adr): find superseded ADR citations in k8s and the docs` widens `_SCANNED` of `tests/invariants/test_adr_superseded_citations.py` to `k8s/`, `docs/` and the skills, and changes the same test file.
- Pending an agent: after the merge, run `uv run pytest -n 0 tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py` on `origin/main` and post in one comment on the item that both test files pass, and that `grep -l '^status: proposed' docs/adr/0*.md` lists only records whose issue has an active folder `openspec/changes/<issue>-*/`.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
