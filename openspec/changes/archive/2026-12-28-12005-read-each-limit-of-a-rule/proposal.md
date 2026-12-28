# Proposal

## Why

`_compile_rule_allowlists` in `src/devops_cli/roadmap/brain_gate.py:190-198` reads the `regexes` of a rule allowlist only. It leaves out `condition`, `paths`, `stopwords`, `regexTarget` and the rule `secretGroup`. So the gate permits a text that the hook `gitleaks-domain` (`.pre-commit-config.yaml:265`) stops, the text gets no private label, `public_allowed` stays true, and the text can leave the workstation through `devops brain memory push` (#12005). The related item #11996 closed after its change archived; it read rule-file keys in any letter case and did not read allowlist conditions.

## What Changes

- `CompiledGitleaksRule` and `_compile_rule_allowlists` in `src/devops_cli/roadmap/brain_gate.py` compile each `[[rules.allowlists]]` entry into an allowlist object that holds its condition (`and` or `or`), its target (`secret`, `match` or `line`), its regexes and its stopwords, in place of the tuple `allowlist_regexes` of plain regexes.
- The gate applies an `and` allowlist only when every condition that is present and not empty matches. An allowlist with no `condition`, or with `condition = 'or'`, applies when one condition matches.
- A stopword is a literal and case-insensitive substring of the secret candidate (the `secretGroup` capture; with no `secretGroup`, or with 0, the first group that is not empty, else the full match).
- `regexTarget = 'match'` tests the full rule match in place of the secret candidate. `regexTarget = 'line'` tests the line or lines that the rule match touches. An absent `regexTarget`, or `regexTarget = 'secret'`, tests the secret candidate as today.
- An allowlist that holds a non-empty `paths` or `commits` list is left out. The gate has no file path or commit for a plain text, and an allowlist that it cannot evaluate in full must not permit a text.
- An allowlist that gitleaks refuses to load makes the rule file invalid for the gate: `condition` or `regexTarget` outside the values that gitleaks accepts, or an allowlist with no non-empty `regexes`, `stopwords`, `paths` or `commits`. `load_private_rules` returns `(), False`, as it does today for a malformed regex (`src/devops_cli/roadmap/brain_gate.py:254-255`).
- Add offline tests in `tests/roadmap/test_brain_gate.py` for the four files of the issue, for a regex-only allowlist, for `regexTarget = 'secret'`, for stopwords, for an invalid allowlist and for the packaged public rules.
- Add the requirements to the `project-brain/gate` capability delta; the archive writes them into `openspec/specs/project-brain/gate/spec.md`.
- The change alters observable gate behavior (`private_rule:<id>` labels and `public_allowed`), so it carries a spec delta.
- No document describes how the gate reads an allowlist: the rows of `docs/CONFIGURATION.md:673` and `docs/ENV_VARS.md:264` describe the setting only. No document changes.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/gate`: the gate reads every condition of a rule allowlist, the `regexTarget` and the rule `secretGroup`, and omits an allowlist that it cannot evaluate for plain text.

## Impact

- Changed source: `src/devops_cli/roadmap/brain_gate.py`.
- Tests: `tests/roadmap/test_brain_gate.py`.
- Spec delta: `openspec/changes/12005-read-each-limit-of-a-rule/specs/project-brain/gate/spec.md`; the archive updates `openspec/specs/project-brain/gate/spec.md`.
- `CompiledGitleaksRule.allowlist_regexes` goes away. Its only reader outside the module is `tests/roadmap/test_brain_gate.py:387`. The call sites of `gate_text` and `load_private_rules` keep their shapes.
- The packaged `.gitleaks.toml` goes through the same compiler. Its 6 `[[rules.allowlists]]` entries are 3 with `description` and `regexes` and 3 with `description` and `paths`; the 3 `paths` entries compile to no regex today and are left out after the change, so the public results do not change.
- No new package, setting, command, manifest or network egress.

## Feasibility

**Premise verdict:** holds

- On the plan run, `gitleaks dir a.txt --config <file>` with gitleaks 8.30.1 (the version that `gitleaks version` prints) on `x foo-bar1 y` and the rule `foo-(bar[0-9])` gave: no allowlist exit 1; `regexes = ['bar1']` exit 0; `condition = 'AND'` with `regexes = ['bar1']` and `paths = ['nowhere']` exit 1; with `stopwords = ['other']` exit 1; `secretGroup = 1` with `regexTarget = 'match'` and `regexes = ['^bar1$']` exit 1; with `regexTarget = 'line'` exit 1. This is the table of the issue.
- A plan-run probe of `load_private_rules` on the same 6 files printed `allowlist_regexes=['bar1'] matches=False` for the two `AND` files and `allowlist_regexes=['^bar1$'] matches=False` for the two `regexTarget` files, and `matches=False` for the regex-only file. So the gate permits 4 texts that gitleaks stops.
- `_compile_rule_allowlists` reads `allowlist.get("regexes")` only (`src/devops_cli/roadmap/brain_gate.py:190-198`), and `matches` tests the secret candidate only (`:106-119`).
- gitleaks 8.30.1 names the 4 allowlist conditions in its own error for a `[[rules.allowlists]]` entry that holds none of them: `must contain at least one check for: commits, paths, regexes, or stopwords`. A probe with only `description` and `condition` printed that error and exited 1.
- gitleaks 8.30.1 accepts `condition` in any letter case (`and`, `OR`, `And` gave no config error) and rejects `condition = 'XOR'` with `unknown allowlist |condition| 'XOR' (expected 'and', 'or')`. It rejects `regexTarget = 'MATCH'` and `regexTarget = 'bogus'` with `unknown allowlist |regexTarget| ... (expected 'match', 'line')`, and accepts `regexTarget = 'secret'`.
- gitleaks 8.30.1 counts an empty list as no condition: `condition = 'AND'` with `regexes = []` and `stopwords = ['bar']` exited 0, with `regexes = ['bar1']` and `stopwords = []` exited 0, with `regexes = ['bar1']` and `paths = []` exited 0. An allowlist with only `paths = []` gave the error above.
- gitleaks 8.30.1 tests a stopword as a literal and case-insensitive substring of the secret candidate: `stopwords = ['BAR1']` excluded `bar1`, `stopwords = ['b.r1']` did not, and with `secretGroup = 1` and `regexTarget = 'match'` the stopword `foo` (in the match `foo-bar1`, not in the candidate `bar1`) did not exclude while `bar` did. A stopword `''` excluded nothing.
- gitleaks 8.30.1 ignores an unknown allowlist key (`foo = 'bar'`) and a rule-level `targetRules`; neither takes part in the condition.
- The line target of `gitleaks dir` and `gitleaks stdin` at 8.30.1 holds the newline of the line before the match. With `first\nx foo-bar1 y\nlast\n`, `regexes = ['^x foo-bar1 y$']` exited 1 and `regexes = ['\nx foo-bar1 y$']` exited 0, in both commands; on `x foo-bar1 y` alone, `^x foo-bar1 y$` exited 0. `gitleaks git --pre-commit --staged` gave the bare line instead: `^x foo-bar1 y$` exited 0 and `'\nx foo-bar1 y$'` exited 1. For a rule regex that spans 2 lines, the target is the text of both lines (`f.txt`, `g.txt` probes).
- Fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-28 in the #12005 body records `none`, and its 3 searches found no library that reads gitleaks rule allowlists for an offline gate. The gate stays offline (zero network and zero subprocess, `src/devops_cli/roadmap/brain_gate.py:1-5`), and gitleaks itself is a Go binary of the hook, so this change builds the allowlist evaluation in the project parser instead. Cost: about 6,000 tokens to write the allowlist compiler, the target and condition evaluation and the tests, about 1,000 tokens to keep, and about 4,000 tokens to fix it until it matches gitleaks, with about 45 minutes of elapsed time. Internal code deleted: the `allowlist_regexes` field of `CompiledGitleaksRule` and the loop of `_compile_rule_allowlists` that collects plain regexes (`src/devops_cli/roadmap/brain_gate.py:103`, `:190-198`).
