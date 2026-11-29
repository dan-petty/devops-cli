# Proposal: #5373

## Why

The OpenSpec version gate tests leave two branches unproven and one check flawed. Deleting the unreadable-version branch in `version_finding` still passes `test_the_gate_reports_a_binary_that_prints_no_version`, because that test checks only the binary path and install command. The gate also ignores a nonzero exit code from `openspec --version` when stdout holds text. Finally, `test_the_gate_names_the_version_the_binary_prints` asserts that `"regenerate"` is absent from the finding without editing any committed skill.

## What Changes

1. Update `version_finding` in `src/devops_cli/openspec/gate.py` so a nonzero return code from `openspec --version` sets the printed version to `None` even when stdout holds text.
2. Tighten `test_the_gate_reports_a_binary_that_prints_no_version` in `tests/openspec/test_openspec_gate.py` to assert the full formatted `MESSAGES.openspec.version_unreadable` detail inside `GateFinding(GateCheck.VERSION, ...)`.
3. Add a test in `tests/openspec/test_openspec_gate.py` verifying that `openspec --version` exiting `1` with version stdout (`1.17.0` or an older version) produces the unreadable finding instead of passing or reporting `version_differs`.
4. Hand-edit `.claude/skills/openspec-explore/SKILL.md` in `test_the_gate_names_the_version_the_binary_prints` so the absence of `"regenerate"` proves the early return before the skill check.

Note from 2026-11-26: `devops install-tools` and `tools_lock` were removed in #6555, so the legacy CLI, `path_version`, `S1`, `S3`, and `S4` items no longer apply.

## Capabilities

### Modified Capabilities

- `openspec-check`: Require the gate to treat nonzero `openspec --version` exits as unreadable, report the full unreadable finding detail, and verify early return on a hand-edited skill.

## Impact

- Code: `src/devops_cli/openspec/gate.py` (`version_finding`)
- Tests: `tests/openspec/test_openspec_gate.py`
- Spec: `openspec/specs/openspec-check/spec.md`

## Feasibility

Verified directly against `src/devops_cli/openspec/gate.py` (`version_finding`, line 143) and `tests/openspec/test_openspec_gate.py` (lines 202-249).

## Existing Tool Considered

Extends the existing `pytest` suite and `OpenSpecFake` fixture (`tests/support/fakes/openspec.py`). No external tool applies or replaces these gate assertions.
