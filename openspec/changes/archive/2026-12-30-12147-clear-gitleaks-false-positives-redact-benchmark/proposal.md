# Proposal

## Why

Code Scanning reports gitleaks alerts that name no secret of the repository:

- Bytecode caches under `__pycache__/` hold compiled copies of Python files, so the scanner alerts on their paths.
- Three identifiers that a dotted-domain rule reads as host names are not host names: an example URL path in the web-search capability spec, a container image source key in `src/devops_cli/config/constants.py`, and a docstring attribute reference in `src/devops_cli/k8s/app_sources.py`.
- One calibration record row names a GPU character-device path, which AGENTS.md rule 10 keeps out of the repository.
- `_generate_single_task_response` in `src/devops_cli/ai/benchmark/runner.py` logs and returns the text of an exception with no redaction, so a secret in that text reaches the log and the benchmark report.

The work resolves the actionable alerts of #12147.

## What Changes

- `.gitleaks.toml` adds `__pycache__/` and `*.pyc` to the global path allowlist.
- `.gitleaks.toml` adds three rule-scoped allowlists, each with `condition = "AND"`, one anchored file path and one anchored regex for one exact identifier: one under `local-network-name` for `settings.local` in `openspec/specs/web-search/spec.md`, and two under `local-network-name-python` for `source.local` in `src/devops_cli/config/constants.py` and `self.local` in `src/devops_cli/k8s/app_sources.py`. The global path allowlist keeps no entry for those files. With `condition = "AND"`, an entry allows the identifier only in its named file. The identifier stays refused in another file, and another `.local` name stays refused in the named file.
- The table row of `docs/agent/archive/calibration-records.md` names `<gpu-device>` in place of the literal GPU device path.
- `_generate_single_task_response` calls `redact_text()` on the exception text before its `logger.warning` call and before it returns the text in `TaskResponse.response`.

The gitleaks configuration and the benchmark runner are observable: the hook refuses or passes a path, and the runner reports text. Both carry a spec delta. The calibration record is a document and carries none.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-gitleaks`: the requirement "Refuse .local hosts and device paths in commits" also allowlists bytecode caches and the three narrow identifier locations.
- `ai-benchmark`: a new requirement states that the benchmark runner redacts exception text before it logs or returns the text.

## Impact

`.gitleaks.toml`, `docs/agent/archive/calibration-records.md`, `src/devops_cli/ai/benchmark/runner.py`, and the tests of the benchmark runner under `tests/ai/benchmark/`. No dependency, no new module and no new command.

The change fits one pull request.

## Feasibility

The premise was confirmed against the real system, with gitleaks 8.30.1 installed in the checkout:

- `gitleaks dir . --config .gitleaks.toml --redact --report-format json` reported 18 findings in this checkout. Three of them name the locations that this change allowlists: `openspec/specs/web-search/spec.md:178` under `local-network-name`, `src/devops_cli/config/constants.py:3055` and `src/devops_cli/k8s/app_sources.py:149` under `local-network-name-python`. One more is `docs/agent/archive/calibration-records.md:194` under `device-path`.
- The line at `src/devops_cli/config/constants.py:3055` is a key of a list of container image sources, and the line at `src/devops_cli/k8s/app_sources.py:149` is prose that names a dataclass attribute. Each is a false positive of a rule that reads the dotted suffix as a host name.
- The other findings of that run stay outside the scope of #12147 and stay refused by the rules.
- `src/devops_cli/ai/benchmark/runner.py:361` logs `exc` with `logger.warning` and line 375 returns it in `response=f"Error generating response: {exc}"`, with no call of `redact_text`.
- `redact_text` exists at `src/devops_cli/security/sanitizer.py` and other modules already use it on exception text, for example `src/devops_cli/ai/rag/investigator.py:222`.
- Two probes with gitleaks 8.30.1 showed how an allowlist entry combines its conditions. The first probe, with the default condition, showed that an entry that named one file path and one regex allowed every finding in the file and the whole identifier in every other file. The second probe, with `condition = "AND"`, showed that an entry with one anchored path and one anchored regex allows the exact identifier in its named file only: the identifier stays refused in another file, and another `.local` name stays refused in the named file.
- A second probe with gitleaks 8.30.1 showed that the two path entries `__pycache__/` and `*.pyc` in the global path allowlist of `.gitleaks.toml` change a scan of a folder holding a synthetic token in a cache file from 3 findings to 0.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check of 2026-12-30 in the issue body gives the verdict `none` and names no tool. This change builds no code of its own: it edits `.gitleaks.toml`, edits one document line, and calls the existing `redact_text()`. The internal code it deletes is none.
