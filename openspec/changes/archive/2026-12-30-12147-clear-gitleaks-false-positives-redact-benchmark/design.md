# Design

## Context

See proposal.md — Why. Three constraints shape the design:

- gitleaks 8.30.1 treats the conditions of one allowlist entry as alternatives by default. A probe with the default condition, with an entry holding `paths = ['''^a/one\.md$''']` and `regexes = ['''(?i)settings\.local''']` against a folder of two files reported 0 findings: it allowed every name in `a/one.md` and the same name in `b/two.md`. A second probe with `condition = "AND"` allowed the exact identifier in its named file only: the identifier in another file stayed refused, and another `.local` name in the named file stayed refused.
- The global `[allowlist]` of `.gitleaks.toml` names paths only (`.gitleaks.toml:8-13`), and each rule has its own `[[rules.allowlists]]` (`.gitleaks.toml:21-37`, `.gitleaks.toml:46-48`, `.gitleaks.toml:56-69`).
- `redact_text` is the redaction function of the project (`src/devops_cli/security/sanitizer.py`). `src/devops_cli/ai/rag/investigator.py:222` calls it on `str(exc)`.

## Goals / Non-Goals

Goals: clear the code-scanning alerts that #12147 names, without hiding any real secret.

Non-Goals: the other findings that a directory scan of this checkout reports — `docs/commands/tls.md:44` and the entries of `src/devops_cli/config/defaults.py` — stay refused by the rules.

## Decisions

### A global path allowlist entry for bytecode caches

The global `[allowlist] paths` of `.gitleaks.toml` gets `'''__pycache__/'''` and `'''\.pyc$'''`. A probe with these two entries changed a scan of a folder that holds a synthetic GitHub token in a cache file from `leaks found: 3` to `no leaks found`.

### Rule-scoped allowlists with `condition = "AND"`

The three identifiers are allowed by three `[[rules.allowlists]]` entries, each with `condition = "AND"`, one anchored file path and one anchored regex for the exact identifier: one under `local-network-name` and two under `local-network-name-python`. A probe showed that such an entry allows the exact identifier in its named file only.

The three paths stay out of the global path allowlist: a path entry of the global allowlist hides every rule in that file, including a real secret.

The three entries are:

- `settings.local` in `openspec/specs/web-search/spec.md`, under `local-network-name`;
- `source.local` in `src/devops_cli/config/constants.py:3055`, under `local-network-name-python`;
- `self.local` in `src/devops_cli/k8s/app_sources.py:149`, under `local-network-name-python`.

### The calibration record names a placeholder

`docs/agent/archive/calibration-records.md:194` names `<gpu-device>` in place of the GPU device path. AGENTS.md rule 10 keeps device paths out of the repository, so the placeholder is the whole fix.

### Redaction in `_generate_single_task_response`

`src/devops_cli/ai/benchmark/runner.py:361` logs the exception and line 375 returns it. The handler assigns `text = redact_text(str(exc))` and uses `text` in the `logger.warning` call and in `response=f"Error generating response: {text}"`. The module imports `redact_text` from `devops_cli.security.sanitizer`, as `src/devops_cli/ai/rag/investigator.py:41` does.

- **The log names a failed model by its position, not by its name.** Two independent checks of CodeQL alert 1885 showed that a wrong model value can put a part of a password into the model name. The terminal shows the name at the same moment, so the log needs only the position. Rejected: a dismissal of the alert, because the alert is true, and one more filter for the name, because a filter must know each wrong form.

## Rejected alternatives

- **One allowlist entry naming both the file path and the identifier regex with the default condition.** Rejected: the first gitleaks 8.30.1 probe reported 0 findings for both files; the default condition ORs `paths` and `regexes` in one entry.
- **A rule-scoped allowlist entry with only a regex.** Rejected: the entry allows the identifier in every file the rule reads. The `condition = "AND"` form ties the identifier to its file.
- **A global path allowlist entry for the three files.** Rejected: the global allowlist hides every rule in a path (`.gitleaks.toml:6-13`), so a real secret in `src/devops_cli/config/constants.py` would pass.
- **A global regex allowlist for every name ending in the dotted suffix.** Rejected: it hides real internal host names, which AGENTS.md rule 10 and the rule `local-network-name` (`.gitleaks.toml:15-19`) refuse.
- **Deleting the cache files instead of allowlisting them.** Rejected: `__pycache__/` is gitignored (`.gitignore:2`), so the next Python run writes them again.
- **A new redaction helper.** Rejected: `redact_text` already masks the secret patterns of the project for every other caller (`src/devops_cli/ai/rag/investigator.py:222`).

## Risks / Trade-offs

- [A future gitleaks version changes how `condition = "AND"` combines `paths` and `regexes`] → The scenarios name `gitleaks dir . --config .gitleaks.toml --redact`, which fails if a finding returns, and a scratch scan fails if an allowed identifier is refused outside its file or another `.local` name is allowed inside it.

## Open Questions

None.
