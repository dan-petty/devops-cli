# Proposal

## Why

The brain gate reads only the first file of a private gitleaks rule set. A private rule file can take the rules of a second file with `[extend]` and `path`. The hook `gitleaks-domain` passes the private file to `gitleaks --config` (`.pre-commit-config.yaml:265-329`), and gitleaks 8.30.1 loads the rules of both files. The gate then has fewer rules than the hook: a text that a rule of the second file stops gets no `private_rule:` label, and `public_allowed` stays true, so the text can leave the workstation through `devops brain memory push` (#11902).

## What Changes

- In `src/devops_cli/roadmap/brain_gate.py`, `load_private_rules` reads `[extend]` in the private TOML file. When `extend.path` holds a non-empty string, it returns `public_allowed=False` and keeps the rules of the first file in use. The gate does not read the file that `extend.path` names.
- A private rule file that sets `extend.useDefault = true` and holds a valid rule keeps `public_allowed=True` and keeps its rules in use.
- The cache of private rules stores the rules and the `public_allowed` mark together, so a cached `False` result stays `False`.
- Add offline tests in `tests/roadmap/test_brain_gate.py` for both cases, including the `private_rule:<id>` label of an own rule.
- Add the two requirements to the `project-brain/gate` capability delta. The archive of the change writes them into `openspec/specs/project-brain/gate/spec.md`, so the living spec names the `extend.path` case.
- This changes observable gate behavior (`public_allowed` and the handling of the private rule file), so the change carries a spec delta.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/gate`: a private rule file with `extend.path` sets `public_allowed=False` and keeps its own rules; `extend.useDefault` stays allowed.

## Impact

- Changed source: `src/devops_cli/roadmap/brain_gate.py`.
- Tests: `tests/roadmap/test_brain_gate.py`.
- Spec delta: `openspec/changes/11902-count-a-rule-file-with-extend/specs/project-brain/gate/spec.md`; the archive updates `openspec/specs/project-brain/gate/spec.md`.
- Call sites that read the second return value as a "has rules" mark (`src/devops_cli/roadmap/brain_memory_push.py:230`, `src/devops_cli/roadmap/brain_status.py:79`, `src/devops_cli/roadmap/brain_evidence.py:305`) now treat an `extend.path` file as a file with no usable rule, as they do for a damaged file. They refuse public work instead of passing it, so the behavior stays fail-closed.
- No new package, setting, command, manifest or network egress.

## Feasibility

**Premise verdict:** holds

- `_compile_gitleaks_toml` compiles only `data.get("rules")` and ignores `[extend]` (`src/devops_cli/roadmap/brain_gate.py:126-149`). `load_private_rules` returns `bool(rules)` as the second value (`src/devops_cli/roadmap/brain_gate.py:196-217`).
- A plan-run probe with `uv run python` (Python 3.15.3) on `near.toml` with `[extend] path = 'far.toml'` and the rule `near` printed `['near'] True`; with `[extend] useDefault = true` it printed `['near'] True`.
- The hook `gitleaks-domain` passes the private file to `gitleaks ... --config "$config"` (`.pre-commit-config.yaml:265-329`). With gitleaks 8.30.1, `gitleaks dir a.txt --config near.toml --no-banner --redact` on `x.example.org` reported `leaks found: 1` and exit code 1. The hook and the gate thus read different rule sets today.
- Fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-28 in #11902 body records `none` with no tool. Its searches found gitleaks and gitleaks-py; both are secret scanners or rule editors and neither covers the internal brain-gate classification of a partial rule file. This change builds a small internal check. Cost: about 3,000 tokens to write the check and its tests, about 1,000 tokens to keep and fix the code, and less than one hour of elapsed time. Internal code deleted: none.
