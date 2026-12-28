# Design

## Context

See `proposal.md` - Why. `CompiledGitleaksRule.matches` picks the secret candidate of each match: the group named by `secret_group` when it exists in the match, else the whole match (`src/devops_cli/roadmap/brain_gate.py:109-113`). It then skips the match when the candidate is empty (`:114-115`) and skips it when an allowlist regex of the rule matches the candidate (`:116-117`). A rule allowlist regex is compiled from `[[rules.allowlists]]` `regexes` (`:190-198`). The packaged public rules come through the same class (`src/devops_cli/roadmap/brain_gate.py:216-221`).

gitleaks 8.30.1 reports a match whose `secretGroup` capture is empty, and it does not read a rule allowlist regex against that empty candidate (proposal - Feasibility gives the probes).

The gate must stay offline: the module makes no network request and no subprocess call (`src/devops_cli/roadmap/brain_gate.py:1-5`).

## Goals / Non-Goals

**Goals:**

- Give a match with an empty secret candidate the same result as gitleaks 8.30.1: the match counts, and no rule allowlist regex reads the empty candidate.
- Keep the result of every match with a non-empty candidate, and the result of the 3 packaged public rules.
- Keep `gate_text`, `GateResult` and `load_private_rules` unchanged.

**Non-Goals:**

- Read the other limits of a rule allowlist (`paths`, `stopwords`, `condition`, `regexTarget`) or the top-level `[allowlist]` table (#12005, open).
- Change the fallback to `match.group(0)` when `secretGroup` is larger than the number of groups of the match (`src/devops_cli/roadmap/brain_gate.py:111`).
- Follow `extend.path`, or change the parse of a rule file in any letter case (#11996, merged).

## Decisions

### D1: An empty secret candidate is a match, and no allowlist regex reads it

In `CompiledGitleaksRule.matches`, replace the skip of `src/devops_cli/roadmap/brain_gate.py:114-115` with an early `return True`:

```python
            if not candidate:
                return True
```

The candidate comes from `secret_group`, which is `None` when the rule names no `secretGroup` and the whole match is then the candidate. A whole match of a regex that matched the empty string, such as `regex = 'a*'`, is therefore also a match. gitleaks 8.30.1 reports the same rule on `bbbb` (probe: `leaks found: 6`, exit 1), and with a rule allowlist of `['^$']` it reports it again (exit 1). The docstring of `matches` gains one sentence that names the empty candidate and the allowlist.

An early return and not a `continue` keeps the allowlist regexes away from the empty candidate: with `regexes = ['^$']`, `rx.search("")` matches, and the gate would skip a match that gitleaks reports (proposal - Feasibility, the seven prose probes each exit 1).

### D2: The non-empty candidate path stays as it is

gitleaks 8.30.1 agrees with the allowlist test on a candidate that is not empty: `regexes = ['www']` on `see www.example.test now` exits 0, and `regexes = ['example']` on the same text exits 1. The gate already gives the same result there (`src/devops_cli/roadmap/brain_gate.py:116-117`), so no line of that path changes.

### D3: The 3 packaged public rules keep their result

`.gitleaks.toml` holds 3 rules (`[[rules]]` entries: `local-network-name`, `local-network-name-python`, `device-path`). Each sets `secretGroup = 1` (`.gitleaks.toml:19`, `.gitleaks.toml:44`, `.gitleaks.toml:54`), and the capture group of each requires at least one character:

- `local-network-name` and `local-network-name-python`: `(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+local`, which ends in `local` (`.gitleaks.toml:18`, `.gitleaks.toml:43`).
- `device-path`: `/dev/[A-Za-z0-9](?:[A-Za-z0-9_.:+@/-]*[A-Za-z0-9_+@-])?`, which starts with `/dev/` and one character (`.gitleaks.toml:53`).

A plan-run probe read each rule of `.gitleaks.toml` and tested `fullmatch` of its group 1 subpattern against the empty string: `local-network-name gs= 1 group1 can be empty: False`, the same for `local-network-name-python` and `device-path`. So no match of those 3 rules has an empty candidate, and D1 cannot change a label or a refusal mark they give. `tests/roadmap/test_brain_gate.py` holds their checks (`test_gitleaks_rules_compile_and_match_examples_and_non_examples`).

## Rejected alternatives

- **Remove only the `if not candidate: continue` skip, and let the allowlist regexes read the empty string.** With gitleaks 8.30.1, the rule of the issue and `see example.test now` with a rule allowlist of `['^$']`, `['.*']`, `['^']`, `['\.']`, `['example\.test']`, `['now']` and `['see']` each gave `leaks found: 1` and exit 1. The gate would skip the match for each of the first three, so gate and hook would disagree on a file with `regexes = ['^$']`.
- **Run gitleaks from the gate.** The module docstring states that the gate makes no network request and no subprocess call (`src/devops_cli/roadmap/brain_gate.py:1-5`), and the requirement "devops brain gate checks a text and makes no request" holds `devops brain gate` to zero socket connects.
- **Decide at load time in `_compile_gitleaks_data`, by clearing `secret_group` of a rule whose group can be empty.** Whether the capture is empty depends on the match and not on the rule: the probe of the plan run gave `matches` `False` for `see example.test now` and `True` for `see www.example.test now` on the same rule, and gitleaks 8.30.1 reported both. So `matches` decides per match.
- **Set `public_allowed=False` for a rule file that holds an optional secret group.** The hook reports the text only when a match occurs, and the gate can have the same match offline (D1). A file with such a rule is not partial, so blocking public promotion would be wrong for every text the rule does not match.

## Risks / Trade-offs

- A private rule with an optional `secretGroup` group now labels a text that it did not label before. This is the wanted agreement with the hook: the text that gitleaks reports is `private_rule:<id>` and is not pushed as public.
- A private rule with an allowlist regex that matches the empty string, such as `^$` or `.*`, no longer stops a match with an empty candidate. That matches gitleaks 8.30.1 (D1), and a rule of that shape could not have stopped such a match in the hook either.

## Open Questions

None.
