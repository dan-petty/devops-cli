# Design

## Context

`_compile_gitleaks_data` reads `entry.get("allowlists")` and passes the list to `_compile_rule_allowlists`, which returns the regexes of every entry as one flat tuple (`src/devops_cli/roadmap/brain_gate.py:165`, `:190-198`). `CompiledGitleaksRule.matches` then skips a match when one of those regexes searches the secret candidate (`:106-119`). The keys `condition`, `paths`, `stopwords` and `regexTarget` of an entry, and the rule `secretGroup` as the target of the allowlist, have no reader. The keys of the parsed file are already in lower case at that point (`_lowercase_keys`, `:128-151`), so the lookups here are lower-case: `condition`, `regexes`, `stopwords`, `paths`, `commits`, `regextarget`.

gitleaks 8.30.1 names the 4 conditions of a rule allowlist in its own validation message: `must contain at least one check for: commits, paths, regexes, or stopwords`. The gate can evaluate `regexes` for a plain text. It can evaluate `stopwords`, whose target is the secret candidate. It has no file path for `paths` and no commit for `commits`.

## Goals / Non-Goals

**Goals:**

- Make the gate permit no text that the hook `gitleaks-domain` stops with the allowlist keys that gitleaks 8.30.1 reads.
- Keep the gate offline, keep the cache and the call sites of `load_private_rules`, and keep the result of the packaged public rules.

**Non-Goals:**

- Read the top-level `[allowlist]` and `[[allowlists]]` tables, or the default rules that `extend.useDefault` adds. The gate reads neither today, and an allowlist that the gate does not read makes it stricter than the hook, not looser.
- Change how the gate reads `extend.path` or the letter case of keys.
- Add a gitleaks dependency, a subprocess or a network call.

## Decisions

### D1: One compiled allowlist entry, and the rule holds its entries

Add a frozen dataclass `CompiledAllowlist` in `src/devops_cli/roadmap/brain_gate.py` with the fields `condition` (`"and"` or `"or"`), `regex_target` (`"secret"`, `"match"` or `"line"`), `regexes` (compiled patterns) and `stopwords` (lower-case strings). `CompiledGitleaksRule` holds `allowlists: tuple[CompiledAllowlist, ...]` in place of `allowlist_regexes`, and its `matches(text)` calls `allowlist.allows(secret, full_match, line_target)` for each match. The allowlist object owns the condition, so a rule with two entries of different conditions evaluates each entry on its own, as gitleaks does: a match is excluded when one entry allows it (probe: `regexes = ['bar1']` beside a `paths = ['nowhere']` entry exited 0).

### D2: Leave out an entry that has a condition the gate cannot evaluate

`_compile_rule_allowlists` leaves out an entry when its `paths` or `commits` list is not empty, and compiles no condition of the entry at all. The other entries of the rule stay in use.

With `condition = 'AND'`, an entry that the gate evaluates on `regexes` alone would allow text that gitleaks stops, because gitleaks also needs the `paths` or `commits` condition to match. Leaving the whole entry out makes the gate stricter than the hook, which is the direction the issue accepts: "The gate can leave out an allowlist that it cannot evaluate in full. The rule then stops the text, as with no allowlist."

An empty `paths` or `commits` list is no condition at gitleaks (D4), so an entry whose `paths` or `commits` list is empty stays in use.

### D3: The allowlist target comes from `regexTarget` and the rule `secretGroup`

The secret candidate is `match.group(secret_group)` when the rule sets `secretGroup` and the group exists. With no `secretGroup`, or with 0, it is the first group that is not empty, and the full match only when there is no such group. gitleaks 8.30.1 does this: the rule `foo-(bar[0-9])` reports the secret `bar1`, and `regexes = ['^foo']` exits 1. Before the change, the gate used the full match in this case and permitted that text.

- `regexTarget` absent or `"secret"`: the target of the entry regexes is the secret candidate.
- `regexTarget = "match"`: the target is `match.group(0)`, the full rule match. `secretGroup` does not narrow it.
- `regexTarget = "line"`: the target is the text of the line or lines that the match touches, with the newline that ends the line before it when the match does not start on the first line of the text. So for a match at `[start, end)` of `text`: `line_start = text.rfind("\n", 0, start + 1) + 1`, so a match that starts with a newline starts on the line after it, `line_end = text.find("\n", end - 1)` (or `len(text)` when that is `-1`), and the target is `text[max(0, line_start - 1) : line_end]`.

The newline in the line target is what `gitleaks dir` and `gitleaks stdin` at 8.30.1 do (probe in `## Feasibility` of the proposal): on `first\nx foo-bar1 y\nlast\n`, `regexes = ['^x foo-bar1 y$']` exits 1 and `regexes = ['\nx foo-bar1 y$']` exits 0. The hook runs `gitleaks stdin` over the commit messages and names of a push, and `gitleaks git` over its diffs (`.pre-commit-config.yaml:309-310`). `gitleaks git --pre-commit --staged` uses the bare line instead. The gate takes the target that both `dir` and `stdin` give, so the gate can be stricter than the `git` mode of the hook and never looser than the `stdin` mode.

A stopword always tests the secret candidate, whatever `regexTarget` says: with `secretGroup = 1` and `regexTarget = 'match'`, the stopword `foo` of the match `foo-bar1` did not exclude while `bar` did.

### D4: Combine the conditions as gitleaks does

A condition is present when its list is not empty. The 4 conditions are `regexes`, `stopwords`, `paths` and `commits`; `paths` and `commits` are gone by D2, so the gate combines `regexes` and `stopwords`.

- A regex condition matches when one regex searches the target of D3.
- A stopword condition matches when one stopword is a literal substring of the lower-cased secret candidate. An empty stopword matches nothing: `stopwords = ['']` excluded nothing at gitleaks 8.30.1. The list is still a condition: `condition = 'AND'` with `regexes = ['bar1']` and `stopwords = ['']` exits 1.
- `condition` is read without regard to letter case: `and`, `OR` and `And` are values that gitleaks accepts. An absent `condition` means `or`.
- Under `or`, the entry allows a match when one present condition matches. Under `and`, the entry allows a match only when every present condition matches.

An empty list is no condition at gitleaks 8.30.1: `condition = 'AND'` with `regexes = []` and `stopwords = ['bar']` exited 0.

### D5: An allowlist that gitleaks refuses to load makes the rule file invalid

gitleaks 8.30.1 refuses the whole config when a `[[rules.allowlists]]` entry has a `condition` outside `and` and `or`, a `regexTarget` outside `match`, `line` and `secret` in lower case, or no non-empty list among its 4 conditions. gitleaks changes a text or a number in place of one of the 4 lists to a list of strings. The gate refuses such a file too, so it does not lose the condition. `_compile_rule_allowlists` raises `ValueError` for each of these, and `load_private_rules` adds `ValueError` to the exceptions that give `(), False` (`src/devops_cli/roadmap/brain_gate.py:254-255`), as it already does for a malformed regex.

The alternative, to leave such an entry out and keep `public_allowed = True`, would report a file as usable that the hook cannot load at all. `load_gitleaks_rules` has no such guard; the packaged `.gitleaks.toml` holds only `regexes`, `paths` and `description` in its 6 allowlists, so it cannot raise.

### D6: The packaged public rules keep their result

The 6 `[[rules.allowlists]]` entries of `.gitleaks.toml` are 3 with `description` and `regexes`, and 3 with `description` and `paths` (a plan-run read of the parsed file). The 3 `paths` entries hold no regex today, so `_compile_rule_allowlists` returns no pattern from them (`src/devops_cli/roadmap/brain_gate.py:190-198`), and D2 leaves them out after the change. The 3 `regexes` entries have no `condition` and no `regexTarget`, so they take the `or` condition and the secret target of today.

### D7: The cache and the call sites stay as they are

`_PRIVATE_RULES_CACHE` is keyed by path, mtime and size of the private file (`src/devops_cli/roadmap/brain_gate.py:234-260`), and the return shape `(rules, public_allowed)` keeps its meaning, so `src/devops_cli/roadmap/brain_memory_push.py:230`, `src/devops_cli/roadmap/brain_status.py:80` and `src/devops_cli/roadmap/brain_evidence.py:305` stay unchanged.

## Rejected alternatives

- **Treat a `paths` or `commits` condition as false and evaluate the other conditions.** With `condition = 'OR'`, a matching regex still allows the match, so the gate permits a text that gitleaks stops: probe `gitleaks dir` with `regexes = ['bar1']` and `paths = ['nowhere']` under `or` exits 0 while the hook needs the path. The gate has no path for a plain text, so it cannot know the value of that condition.
- **Treat a `paths` or `commits` condition as true.** Under `and`, the entry then allows when the regexes match, and again the gate permits a text that gitleaks stops: the issue's `paths = ['nowhere']` file exits 1 at gitleaks 8.30.1.
- **Test `regexTarget = 'match'` against the `secretGroup` capture.** gitleaks tests the full match: `secretGroup = 1`, `regexTarget = 'match'`, `regexes = ['^bar1$']` exits 1 and `regexes = ['^foo-bar1$']` exits 0. The capture target would make the gate permit the first text.
- **Test the bare line for `regexTarget = 'line'`.** `printf 'first\nx foo-bar1 y\nlast\n' | gitleaks stdin --config <file>` exits 1 with `regexes = ['^x foo-bar1 y$']` and exits 0 with `regexes = ['\nx foo-bar1 y$']`. The hook runs `gitleaks stdin` over the commit messages of a push (`.pre-commit-config.yaml:310`), so a bare line would make the gate permit that text.
- **Keep a flat tuple of allowlist regexes and read `condition` only when it is `and`.** `condition` of one entry would then apply to the regexes of another entry of the same rule; the probe with `regexes = ['bar1']` beside `paths = ['nowhere']` shows that entries are independent.
- **Leave out an allowlist that gitleaks refuses to load and keep `public_allowed = True`.** gitleaks stops the whole run with `FTL Failed to load config` on `condition = 'XOR'`; `public_allowed = True` would let a text leave the workstation as public.

## Risks / Trade-offs

- The line target holds the newline of the previous line, as `gitleaks dir` and `gitleaks stdin` at 8.30.1 do. If a later gitleaks version removes that newline, the gate stays stricter than the hook: a rule with an anchored line regex would give a private label where the hook permits the text.
- `gitleaks git --pre-commit --staged` gives the bare line, so a rule with a `^`-anchored line regex and a match on a later line gives a private label in the gate where the staged scan of the hook permits it. The gate takes the stricter of the two modes.
- A rule file that gitleaks refuses to load makes the gate return `(), False` (D5). The gate then gives no private label from that file and blocks public promotion.
- The gate still ignores the top-level `[allowlist]` and `[[allowlists]]` tables and the rules that `extend.useDefault` adds. An allowlist that the gate does not read gives more private labels, not fewer.

## Open Questions

- Is the newline in the line target of `gitleaks dir` and `gitleaks stdin` a defect of gitleaks 8.30.1? The plan-run probes show it in both commands and not in `gitleaks git --pre-commit --staged`. The gate follows the stricter result until a gitleaks version states which target it keeps.
