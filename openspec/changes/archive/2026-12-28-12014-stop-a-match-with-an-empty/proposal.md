# Proposal

## Why

`CompiledGitleaksRule.matches` in `src/devops_cli/roadmap/brain_gate.py` goes on to the next match when the capture of `secretGroup` is empty (`src/devops_cli/roadmap/brain_gate.py:114-115`), and gitleaks 8.30.1 reports the same match. A private rule that names an optional group, such as `(?:(www)\.)?example\.test` with `secretGroup = 1`, therefore gives no `private_rule:<id>` label, `public_allowed` stays true, and a text that the hook `gitleaks-domain` (.pre-commit-config.yaml:265) stops can leave the workstation through `devops brain memory push` (#12014).

## What Changes

- `CompiledGitleaksRule.matches` in `src/devops_cli/roadmap/brain_gate.py:106-118` counts a match whose secret candidate is empty instead of going on to the next match, and does not test the rule allowlist regexes against that empty candidate. gitleaks 8.30.1 reports the match whatever the rule allowlist regexes hold.
- Add offline tests in `tests/roadmap/test_brain_gate.py` for the rule and the two texts of the issue: `see example.test now` (empty capture) and `see www.example.test now` (capture `www`) both give the label `private_rule:r`; a rule allowlist regex that matches the empty string does not stop the match; a rule allowlist regex that matches a non-empty capture still stops it.
- Add the requirement to the `project-brain/gate` capability delta; the archive writes it into `openspec/specs/project-brain/gate/spec.md`.
- The change alters observable gate behavior (the `private_rule:<id>` label of a private rule file), so it carries a spec delta.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/gate`: the gate labels a text `private_rule:<id>` for a private gitleaks rule match whose `secretGroup` capture is empty, and its rule allowlist regexes do not read that empty candidate.

## Impact

- Changed source: `src/devops_cli/roadmap/brain_gate.py`.
- Tests: `tests/roadmap/test_brain_gate.py`.
- Spec delta: `openspec/changes/12014-stop-a-match-with-an-empty/specs/project-brain/gate/spec.md`; the archive updates `openspec/specs/project-brain/gate/spec.md`.
- The packaged public rule file `.gitleaks.toml` holds 3 rules, and the capture of the `secretGroup` of each of the three cannot be empty (design D3), so no label and no refusal mark of the packaged public rules changes.
- No call site changes: `gate_text` keeps its signature and `GateResult` keeps its fields, so `src/devops_cli/roadmap/brain_memory_push.py:196`, `src/devops_cli/roadmap/brain_store.py:707`, `src/devops_cli/roadmap/brain_evidence.py:448` and `src/devops_cli/roadmap/brain_review.py:363` stay as they are.
- No new package, setting, command, manifest or network egress.
- Related: the open issue #12005 reads the other limits of a rule allowlist (`paths`, `stopwords`, `condition`, `regexTarget`). This change keeps the reading of `regexes` only that the gate has today.

## Feasibility

**Premise verdict:** holds

- With gitleaks 8.30.1 (`gitleaks version` prints `8.30.1`), the rule file of the issue (`[[rules]]` with `id = 'r'`, `regex = '(?:(www)\.)?example\.test'`, `secretGroup = 1`) and the text `see example.test now` give `leaks found: 1` and exit 1; the text `see www.example.test now` gives the same result.
- A plan-run probe through `uv run python` on the same rule file printed `([CompiledGitleaksRule(id='r', pattern=..., secret_group=1, ...)], True)`, then `see example.test now [False]` and `see www.example.test now [True]`. So `load_private_rules` already returns the rule with `public_allowed=True` and `matches` skips the empty capture (`src/devops_cli/roadmap/brain_gate.py:114-115`).
- With gitleaks 8.30.1, the same rule and text with a rule allowlist of `['^$']`, `['.*']`, `['^']`, `['\.']`, `['example\.test']`, `['now']` and `['see']` each gave `leaks found: 1` and exit 1, while `['www']` on `see www.example.test now` gave exit 0. So gitleaks does not read a rule allowlist regex against an empty candidate.
- Fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-28 in the #12014 body records verdict `none` and names no tool: gitleaks reports the match and the defect is in the internal `CompiledGitleaksRule.matches`. gitleaks-py is a scanner wrapper and rule editor, not an offline matcher for a gate that runs with zero subprocess calls (`src/devops_cli/roadmap/brain_gate.py:1-5`). This change therefore edits one branch of `matches` and adds its tests. Cost: about 2,000 tokens to write the branch and its tests, about 500 tokens to keep and fix it, and under 30 minutes of elapsed time. Internal code deleted: the empty-candidate skip at `src/devops_cli/roadmap/brain_gate.py:114-115`.
