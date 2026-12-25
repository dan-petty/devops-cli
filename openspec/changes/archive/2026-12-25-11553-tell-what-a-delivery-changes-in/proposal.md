# Proposal: #11553

## Why

`_body` of the implement job builds the pull request body from the `## Why` section of the proposal only (#11553). The `## Why` section describes the fault on the base; it does not say what the change does. `CONTRIBUTING.md` section 4 says that the squash commit takes the pull request body as its message, so `git log` on the default branch then does not tell what the change does. `_describe` reads only `_WHY_HEADINGS` (`src/devops_cli/roadmap/implement/implement_phases.py:758`), while the `## What Changes` section is in the same proposal (`_WHAT_CHANGES_HEADINGS`, `:154`, is read only by `proposal_summary`, `:313`). `_body` (`:715-729`) also replaces a `## Why` longer than `BODY_MAX_CHARS` (`src/devops_cli/roadmap/pull_form.py:52`; 1,000 characters, `src/devops_cli/config/constants.py:4323`) or one with a closing keyword with the issue title, and writes no log line. A body that repeats the title tells neither what nor why.

## What Changes

- `_describe` reads both `## What Changes` and `## Why` of the proposal and passes both texts to `_body` (`src/devops_cli/roadmap/implement/implement_phases.py`). `_body` builds the body with the `## What Changes` text first, then the `## Why` text, then `Closes #<issue>` and `Change:`.
- When the two texts together exceed `BODY_MAX_CHARS`, `_body` shortens them by whole list points or whole sentences. It drops whole trailing units, first of `## Why` and then of `## What Changes`, keeps one whole unit of each section and cuts no sentence and no code span. A code block becomes one code span. If one whole unit of each section cannot fit, the body holds `## What Changes` alone, or `## Why` alone when no unit of `## What Changes` fits. If no unit fits, `_body` uses the issue title and writes a WARNING log record. The length of a section stops no finished delivery.
- When `## What Changes` or `## Why` is missing, empty, or holds a closing keyword, `_body` falls back to the issue title and writes a WARNING log record that names the section and the reason. A title that is empty, too long or holds a closing keyword stops the item with the class `refused_reply` as today.
- Add the warning message strings to `src/devops_cli/lang/en/messages.py` and the module logger to `src/devops_cli/roadmap/implement/implement_phases.py`.
- Add tests in `tests/roadmap/implement/test_roadmap_implement_body.py` that call `_body` for a proposal with both sections, a section over the limit, a section with a closing keyword and a missing section, and assert the order, the limit, whole units, the title fallback and the WARNING record.
- Update `docs/roadmap/implement.md` because it states that the body is the `## Why` only and that an over-limit `## Why` gives way to the title.
- The pull request body and the job log change for a consumer, so the change carries a spec delta on `roadmap-implement-job/pull-request`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/pull-request`: the requirement `The job writes the title and the body of the draft` takes the `## What Changes` text before the `## Why` text, and new requirements define whole-unit shortening over `BODY_MAX_CHARS` and the WARNING record of each title fallback.

## Impact

- Source: `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/roadmap/implement/test_roadmap_implement_body.py` (new).
- Documentation: `docs/roadmap/implement.md`. No generated command page changes, because no command, option or help entry changes.
- Spec: delta for `roadmap-implement-job/pull-request`.
- No new dependency, option, setting or manifest.

## Feasibility

**Premise verdict:** holds

The statements of #11553 hold in the tree at `origin/main` `f3fc6107d` (`openspec --version` 2.4.1, Python 3.15.3):

- `_describe` reads only `_WHY_HEADINGS` of `proposal.md` and passes the text to `_body` (`src/devops_cli/roadmap/implement/implement_phases.py:758-759`). `_WHAT_CHANGES_HEADINGS` (`:154`) is read only by `proposal_summary` (`:313`).
- `_body` (`:715-729`) takes one `why` argument, accepts a text only when it is non-empty, at most `BODY_MAX_CHARS` and holds no closing keyword, and sends the next candidate (the issue title) to `build_body`. `grep -n "logger" src/devops_cli/roadmap/implement/implement_phases.py` prints no line, so a fallback writes no log record.
- A probe called `_body(Item(number=7, title="fix(roadmap): the job drops a comment", url="https://example.com/7"), "openspec/changes/archive/2026-12-25-7-x", "The job drops the last comment. It must keep it.")` and printed a body that starts with that why text. The same call with a why of 1,100 `x` characters printed `fix(roadmap): the job drops a comment` as the body text.
- `BODY_MAX_CHARS` is `CONST_ROADMAP_IMPLEMENT_BODY_MAX_CHARS` (`src/devops_cli/roadmap/pull_form.py:52`), which is 1000 in `src/devops_cli/config/constants.py:4323`. `build_body` joins its text, `Closes #<issue>` and `Change:` (`src/devops_cli/roadmap/pull_form.py:353-368`).
- The test proposal `PROPOSAL` already holds both `## Why` and `## What Changes` (`tests/support/roadmap_implement.py:75-80`).
- `docs/roadmap/implement.md:44` states the current Why-only behavior and the title fallback for an over-limit Why.

## Existing Tool Considered

The alternatives check of 2026-12-25 records verdict `none` in the body of #11553: no open, maintained tool composes this repository's internal OpenSpec sections into a pull request body. The change uses tools the repository already holds: `section_text` with the CommonMark parser (`src/devops_cli/roadmap/step_files.py:161`) reads the two sections, `build_body` (`src/devops_cli/roadmap/pull_form.py:353`) writes the body, and the standard `logging` module writes the warning records. Written cost: about 15,000 tokens to write the shortening, extraction, logging and tests, about 2,000 tokens for each later change to keep and fix the code, and about 1 hour elapsed. No internal code is deleted; `_body` and `_describe` change in place.
