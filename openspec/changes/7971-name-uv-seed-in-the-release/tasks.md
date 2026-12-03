# Tasks

## 1. The gate names a release image that the requirement omits

Kind: behavior. Reads: `src/devops_cli/openspec/gate.py`, `tests/openspec/test_openspec_gate.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/refine/test_roadmap_refine_tracker.py`, `openspec/specs/release-images/spec.md`, `.github/workflows/publish.yml`. Changes: `src/devops_cli/openspec/gate.py`, `src/devops_cli/lang/en/messages.py`, `tests/openspec/test_openspec_gate.py`.

- [ ] 1.1 Write the failing tests `test_gate_names_the_image_that_the_requirement_omits` and `test_gate_passes_when_the_requirement_names_each_image` in `tests/openspec/test_openspec_gate.py`, on a tree whose requirement `One build per image` of `openspec/specs/release-images/spec.md` names three images and whose matrix of `.github/workflows/publish.yml` names four
  - Verification: `$ uv run devops ci test tests/openspec/test_openspec_gate.py`
- [ ] 1.2 Add `_release_image_findings` and a `GateCheck` member to `src/devops_cli/openspec/gate.py`, and the finding text to `src/devops_cli/lang/en/messages.py`: read the matrix of the job `image` of `.github/workflows/publish.yml` and the statement of the requirement `One build per image` of `openspec/specs/release-images/spec.md`, report each matrix image that the statement does not name, and keep the message table whole for `tests/roadmap/refine/test_roadmap_refine_tracker.py`
  - Verification: `$ uv run devops ci test tests/openspec/test_openspec_gate.py tests/roadmap/refine/test_roadmap_refine_tracker.py`
- [ ] 1.3 Regenerate the documents with `uv run devops docs generate`, so that `docs/CLI_REFERENCE.md` keeps the text of `devops openspec check`
  - Verification: `$ uv run devops ci docs`

## Criteria

- Group 1: `openspec/specs/release-images/spec.md` names the four images of the matrix.
- Group 1: `uv run devops ci --check --only openspec,docs` passes.

## Workflow follow-up

- The Purpose of `release-images` names the four images: #8025 records how a Purpose changes.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
