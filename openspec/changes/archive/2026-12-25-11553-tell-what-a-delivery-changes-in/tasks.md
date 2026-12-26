# Tasks

## 1. Delivery body tests and composition

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/roadmap/pull_form.py`, `src/devops_cli/roadmap/step_files.py`, `tests/support/roadmap_implement.py`, `tests/roadmap/implement/test_roadmap_implement_phases.py`. Changes: `tests/roadmap/implement/test_roadmap_implement_body.py`, `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/lang/en/messages.py`.

- [x] 1.1 Write the failing tests first in `tests/roadmap/implement/test_roadmap_implement_body.py`. Call `implement_phases._body` with an `Item`, a change folder, and the section texts. Cover: a proposal with both sections asserts that the `## What Changes` text occurs before the `## Why` text and that `Closes #<n>` and `Change:` follow; sections whose combined text exceeds `BODY_MAX_CHARS` assert that the body text is at most `BODY_MAX_CHARS`, holds complete list points or sentences from each section in order, cuts no sentence, and is not the issue title; a `## Why` with no unit that fits asserts that the body holds the points of `## What Changes` that fit; a `## What Changes` with no unit that fits asserts that the body holds the `## Why` text alone; two sections with no unit that fits assert that the body text is the title and that a WARNING log record names the sections and the limit; a code span with a sentence end, a fenced block, a fence that never closes and a stray backtick before a handle assert that the unit stays whole, that `Closes #<n>` stays text and that the handle stays in code; a section with a closing keyword such as `Closes #123` asserts that the body text is the title of the issue and that a WARNING log record names the section and the keyword; a missing or empty `## What Changes` or `## Why` asserts that the body text is the title and that a WARNING log record names the missing section. Use `caplog.at_level(logging.WARNING)` for the log records. On the base, `_body` takes one `why` argument, ignores `## What Changes`, silently uses the title for an over-limit why and writes no log record, so the tests fail.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_body.py` (fails before 1.2, passes after)
- [x] 1.2 In `src/devops_cli/roadmap/implement/implement_phases.py`, add `import logging` and `logger = logging.getLogger(__name__)`. Add private helpers for whole units and fitting: mask each section, split it with markdown-it-py into whole list points, whole sentences and other whole blocks, apply `sanitize_text` to the joined text, keep `## What Changes` before `## Why`, and drop whole trailing units while each section keeps at least one unit until the joined text is at most `BODY_MAX_CHARS`. Change `_body(item, change, what_changes, why)` to fall back to the issue title with a WARNING record naming the missing section, the closing keyword, the two sections with no unit that fits, or the `build_body` refusal, and to hold one section alone when no unit of the other one fits. Change `_describe` at `:758` to read both `_WHAT_CHANGES_HEADINGS` and `_WHY_HEADINGS` and pass both texts to `_body`. Add the warning message strings to `MESSAGES.roadmap` in `src/devops_cli/lang/en/messages.py`. Keep `build_body` and the title rules unchanged.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_body.py tests/roadmap/implement/test_roadmap_implement_phases.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/implement/implement_phases.py src/devops_cli/lang/en/messages.py tests/roadmap/implement/test_roadmap_implement_body.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/implement/implement_phases.py`

## 2. Document the delivery body

Kind: documents. Reads: `docs/roadmap/implement.md`, `CONTRIBUTING.md`. Changes: `docs/roadmap/implement.md`, and the generated pages that `uv run devops docs generate` changes.

- [x] 2.1 Update step 4 of `docs/roadmap/implement.md:44`: the body is the `## What Changes` text first, then the `## Why` text, then `Closes #<issue>` and `Change:`. When the two texts exceed 1,000 characters, whole trailing list points or sentences go, first of `## Why`, and each section keeps one whole unit when one of each fits, else the body holds `## What Changes` alone, or `## Why` alone when no unit of `## What Changes` fits; no sentence and no code span is cut. A missing or empty section, or a section with a closing keyword, gives way to the title of the issue and writes a WARNING record that names the reason. Write the prose in ASD-STE100. Do not change the title rules.
  - Verification: `$ ! git grep -n "The body is the Why of the proposal" docs/roadmap/implement.md`
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Run `uv run devops docs generate` and commit each generated page that changes. The warning messages are internal `MESSAGES.roadmap` strings and no command, option or help entry changes, so no generated page is expected to change.
  - Verification: `$ uv run pre-commit run docs-check --all-files --hook-stage manual`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/11553-tell-what-a-delivery-changes-in/.openspec.yaml`. Changes: none.

- [x] 3.1 Run the targeted tests, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_body.py tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/implement/test_roadmap_implement_job.py`
  - Verification: `$ make lint`
  - Verification: `$ uv run devops openspec validate 11553-tell-what-a-delivery-changes-in --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11553-tell-what-a-delivery-changes-in` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_body.py tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/implement/test_roadmap_implement_job.py` on `origin/main` and post in one comment on #11553 that the delivery body tests pass.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
