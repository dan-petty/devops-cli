# Proposal

## Why

gitleaks reads the keys of its TOML rule file without regard to letter case, but the brain gate reads the keys `rules`, `id`, `regex`, `secretGroup`, `allowlists`, `regexes`, `extend` and `path` in one fixed case only (`src/devops_cli/roadmap/brain_gate.py:135-178`). A private rule file that a person writes with `Regex`, `ID`, `[Extend]` or `Path` gives the hook `gitleaks-domain` (.pre-commit-config.yaml:265) more rules than the gate. The gate leaves such a rule out with no message, `public_allowed` stays true, and a text that the hook stops can leave the workstation through `devops brain memory push` (#11996).

## What Changes

- `load_private_rules` and `_compile_gitleaks_toml` in `src/devops_cli/roadmap/brain_gate.py` lower-case every key of the parsed TOML table in one recursive pass before `_compile_gitleaks_data` and `_has_extend_path` read it. Every lookup reads a lower-case key, including the `secretGroup` lookup (`src/devops_cli/roadmap/brain_gate.py:143`), which becomes `secretgroup`.
- A private rule file with `Regex`, `ID`, `[[Rules]]`, `[Extend]` with `path`, or `[extend]` with `Path` gives the rule in use or `public_allowed=False`, as the hook gives it.
- A rule file whose keys use the usual case, among them `useDefault`, `secretGroup` and `regexTarget`, gives the same result as before.
- Add offline tests in `tests/roadmap/test_brain_gate.py` for the four files of the issue, for `[[Rules]]`, and for the usual-case regression file.
- Add the requirements to the `project-brain/gate` capability delta; the archive writes them into `openspec/specs/project-brain/gate/spec.md`.
- The change alters observable gate behavior (`private_rule:<id>` labels and `public_allowed` of a private rule file), so it carries a spec delta.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/gate`: the gate reads every key of a private rule file in any letter case, and keeps the result of a file whose keys use the usual case.

## Impact

- Changed source: `src/devops_cli/roadmap/brain_gate.py`.
- Tests: `tests/roadmap/test_brain_gate.py`.
- Spec delta: `openspec/changes/11996-read-rule-file-keys-in-any/specs/project-brain/gate/spec.md`; the archive updates `openspec/specs/project-brain/gate/spec.md`.
- No call site of `load_private_rules` changes: the return shape `(rules, public_allowed)` stays (`src/devops_cli/roadmap/brain_memory_push.py:230`, `src/devops_cli/roadmap/brain_status.py:80`, `src/devops_cli/roadmap/brain_evidence.py:305`).
- The public packaged `.gitleaks.toml` goes through the same pass and keeps the same rules, one per `[[rules]]` entry.
- No new package, setting, command, manifest or network egress.

## Feasibility

**Premise verdict:** holds

- `_compile_gitleaks_data` reads `data.get("rules")`, `entry.get("id")`, `entry.get("regex")`, `entry.get("secretGroup")`, `entry.get("allowlists")`, `entry.get("path")` (`src/devops_cli/roadmap/brain_gate.py:138-152`), `_compile_rule_allowlists` reads `allowlist.get("regexes")` (`:175`), and `_has_extend_path` reads `data.get("extend")` and `extend.get("path")` (`:163-166`). No lookup folds letter case.
- A plan-run probe of Python 3.15.3 through `uv run python` on the four files of the issue (rule `own` with `regex = 'zzz'`, plus a second rule with `Regex`, a second rule with `ID`, `[Extend]` with `path`, or `[extend]` with `Path`) printed `['own'] True` for each of the four.
- With gitleaks 8.30.1, `gitleaks dir a.txt --config <file> --no-banner --redact -v` on `x.example.org` exited 1 on each of the four files, and the run reported `leaks found: 1`. The hook and the gate thus read different rule sets today.
- On a rule with both `id` and `ID`, gitleaks 8.30.1 used the value of `ID` in both orders (12 of 12 runs each). With `ID` and `Id`, the value changed from run to run. So the gate cannot know the value that the hook uses, and such a file gives `public_allowed=False` (design D2).
- Fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-28 in the #11996 body records `none` and named `gitleaks-py` as the only candidate; its searches found no library that reads gitleaks rule keys without regard to letter case. `gitleaks-py` is a scanner wrapper and rule editor, not a reader of a partial rule file for a gate that stays offline (`src/devops_cli/roadmap/brain_gate.py:1-5`). This change builds one small recursive helper and its tests instead. Cost: about 3,000 tokens to write the helper and its tests, about 1,000 tokens to keep and fix it, and under one hour of elapsed time. Internal code deleted: none.
