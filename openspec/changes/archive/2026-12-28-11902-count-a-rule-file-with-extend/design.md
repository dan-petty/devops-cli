# Design

## Context

See `proposal.md` - Why. `load_private_rules` reads one TOML file and returns `(rules, public_allowed)` (`src/devops_cli/roadmap/brain_gate.py:196-217`). It reads the text and calls `_compile_gitleaks_toml`, which parses with `tomllib.loads` and compiles only `[[rules]]` entries (`:126-149`). `_PRIVATE_RULES_CACHE` holds only the rule tuple (`:123`), and a cache hit returns `cached, bool(cached)` (`:208-210`). The public rules come from the packaged `.gitleaks.toml` through `load_gitleaks_rules` (`:178-183`), and that file sets `[extend] useDefault = true` (`gitleaks.toml:3-4`).

## Goals / Non-Goals

**Goals:**

- Mark a private rule file that has a non-empty `extend.path` as partial (`public_allowed=False`) and keep its own rules in use.
- Keep `extend.useDefault` allowed and keep the gate offline with one file read.
- Cache the compiled rules and the `public_allowed` mark together.

**Non-Goals:**

- Read the file that `extend.path` names, resolve relative or absolute paths, or follow nested `extend` entries.
- Change the handling of a missing, empty or malformed rule file, or of another wrong TOML form.
- Change the hook `gitleaks-domain`, the public packaged rules or the call sites of `load_private_rules`.

## Decisions

### D1: Detect a non-empty extend.path in the parsed TOML and return public_allowed=False

Parse the private TOML file once with `tomllib.loads`. Reuse the parsed table to compile its own `[[rules]]` entries, and inspect `data.get("extend")`. When `extend` is a table and `extend.get("path")` is a string with non-whitespace text, set `public_allowed=False`. In every other case keep `public_allowed=bool(rules)`. Return the compiled own rules in both cases.

A missing `extend`, a missing `path`, an empty string `path` or a non-string `path` keeps the current behavior. This is the narrow case that #11902 names. Put the `extend.path` check in a small helper beside `_compile_gitleaks_toml`, so `load_gitleaks_rules` stays unchanged.

### D2: Store rules and public_allowed together in the private cache

Change `_PRIVATE_RULES_CACHE` to map `(resolved, mtime_ns, size)` to `(rules, public_allowed)`. A cache hit returns the stored pair. Today a cache hit returns `cached, bool(cached)` (`src/devops_cli/roadmap/brain_gate.py:208-210`); with non-empty own rules that recomputes `True` and loses the partial mark. The change keeps `False` for a file with `extend.path` across repeated calls, including calls in the same process with different texts.

### D3: Keep the call sites unchanged and the result fail-closed

`brain_memory_push.local_notes` (`src/devops_cli/roadmap/brain_memory_push.py:230`) and `brain_status._gate_rule_file` (`src/devops_cli/roadmap/brain_status.py:79`) read the second value as a "has rules" mark. `brain_evidence` does the same (`src/devops_cli/roadmap/brain_evidence.py:305`). With `public_allowed=False`, an `extend.path` file takes the same path as a damaged rule file: a push raises `_NO_RULES` (`src/devops_cli/roadmap/brain_memory_push.py:82-85`), and status names no gate rule file. This is fail-closed: no text that a rule of the second file stops can leave the workstation. #11902 asks for the result of a damaged rule file, so these call sites stay unchanged.

## Rejected alternatives

- **Read the file that `extend.path` names and compile its rules.** The gate is documented as offline with one local read (`src/devops_cli/roadmap/brain_gate.py:1-5`), and `load_private_rules` takes one path (`:196`). A relative or absolute path can point outside the checkout or form a cycle. The probe output `['near'] True` shows the needed change is a fail-closed mark, not more rules.
- **Refuse the write with an error from `gate_text`.** Existing rule-file states never refuse a write: a missing, empty or malformed file returns `(), False` (`src/devops_cli/roadmap/brain_gate.py:201-215`), and `tests/roadmap/test_brain_gate.py:260-270` asserts `refused is None` with `public_allowed=False`. An exception would change the CLI error path and exit status for a rule-file state.
- **Treat `extend.useDefault = true` as partial.** The public packaged rules already set `[extend] useDefault = true` (`gitleaks.toml:3-4`), and `load_gitleaks_rules` loads and compiles the default rules (`src/devops_cli/roadmap/brain_gate.py:178-183`). The gate does not miss a default rule, so blocking this key breaks a valid rule file with no extra coverage.
- **Skip the own rules and load only the extended file.** The probe output `['near'] True` shows the own rule is in use today. Dropping it would remove its `private_rule:` label and adds the path read that D1 rejects.

## Risks / Trade-offs

- With an `extend.path` file, call sites that read the boolean as "has rules" refuse public work with the existing no-rules message (D3). This is the intended fail-closed cost of the partial mark.
- A file with `extend.path = ""` stays allowed because it names no file. If gitleaks treats an empty path as an invalid config, that is a malformed form outside this change.

## Open Questions

None.
