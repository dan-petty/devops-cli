# Design: #8261

## Context

Under `SECURITY.md` (`Agent Steps`), agents execute every project or post-merge verification step that a command can perform, with a second agent posting one review comment against the acceptance criteria, and only specific steps remain with a person. Currently `openspec/config.yaml` instructs plans to write any post-merge check as `Pending a person:`, and `src/devops_cli/ai/tasks/roadmap_stage_coder.md` does not distinguish `Pending an agent:` from `Pending a person:`.

## Goals / Non-Goals

- **Goals:**
  - Instruct OpenSpec task authors in `openspec/config.yaml` to write `Pending an agent:` for post-merge checks a named command can run, specifying the command and the result the second review agent posts.
  - Restrict `Pending a person:` in `openspec/config.yaml` and `roadmap_stage_coder.md` to checks that `SECURITY.md` (`Agent Steps`) leaves to a person (while preserving the `tuicr` review bullet for `src/` changes).
  - Assert both bullet prefixes and rules in `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` and keep the prompt snapshot updated.
- **Non-Goals:**
  - Adding a markdown pending-prefix parser or rewriting archived/existing plans (no live code parses `Pending person:` after #8249; deferred work lives in #8609).
  - Modifying `docs/roadmap/refine.md` (`Pending a person after the merge` criterion handling).

## Decisions

1. **Edit `openspec/config.yaml` `rules.tasks` directly:** Keep the existing plain-bullet structure (no checkboxes so `openspec` counts neither as an uncompleted task), introducing `Pending an agent:` alongside `Pending a person:` and retaining `"Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD)."` for changes under `src/`.
2. **Add an explicit rule bullet in `src/devops_cli/ai/tasks/roadmap_stage_coder.md`:** State when to use `Pending an agent:` (command-checked post-merge step with the named command and the result the review agent posts in one comment) and when to use `Pending a person:` (only steps `SECURITY.md` `Agent Steps` leaves to a person).
3. **Add a dedicated test assertion in `test_roadmap_stage_agent_workspace.py`:** Rather than relying solely on the syrupy snapshot, explicitly assert both prefixes and their rules so future prompt edits cannot drop them unnoticed.

## Rejected alternatives

- **Add stage reply schema fields `pending-agent` / `pending-person`:** Rejected because #8249 removed the stage reply criteria schema and replaced it with neutral OpenSpec planning via `roadmap_stage_coder.md` and `openspec/config.yaml`.
- **Add a `read_criteria` prefix parser in `plan_read.py`:** Rejected because `src/devops_cli/roadmap/plan_read.py` reads plan files directly and has no pending-prefix caller after #8249.
- **Validate with `uv run devops ci --check --only openspec`:** Rejected because #8578 deleted `src/devops_cli/commands/ci.py`; `uv run openspec validate --strict` validates `openspec/config.yaml` directly.
