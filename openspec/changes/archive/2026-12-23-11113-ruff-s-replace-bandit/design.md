# Design

## Decisions
1. **Keep `explicit-preview-rules = true` and name preview `S4xx` codes explicitly.** Ruff 0.17.8 marks `S401`–`S409` and `S411`–`S415` as preview rules (`S410` is stable). Naming `S401`, `S402`, `S403`, `S405`–`S409`, `S411`–`S413`, and `S415` keeps the same coverage without enabling unrelated preview rules.
2. **Scope `S105` narrowly instead of ignoring it globally.** Of the 122 `S105` hits in `src/`, 90 are English UI/error/help keys under `src/devops_cli/lang/en/*.py`. Putting `S105` in `per-file-ignores` for `src/devops_cli/lang/en/*.py` and marking the remaining 32 non-secret constant labels keeps `S105` active for real credentials in `src/`.
3. **Ignore Bandit's low-severity rules in `tests/**`.** `per-file-ignores` ignores `S101`, `S105`, `S106`, `S107`, `S311`, and `S607` in `tests/**`. Medium-severity rules (`S102`, `S103`, `S104`, `S108`, `S602`) stay enabled in `tests/**` with `# noqa: SXXX` on the 17 existing test sites.
4. **Keep `.bandit` and `# nosec` markers.** `devops scan report` still runs Bandit with `.bandit` and honors `# nosec`. Each pre-existing line with `# nosec` keeps it alongside `# noqa: SXXX`.

## Rejected alternatives
- **Ignore `S105` across all of `src/`.** Rejected because 90 of 122 hits are concentrated in `src/devops_cli/lang/en/*.py`; keeping `S105` active elsewhere catches accidental hardcoded secrets in product code.
- **Keep `bandit-src` in `manual` alongside Ruff `S`.** Rejected because `B614` (`pytorch_load`) and `B615` (`huggingface_unsafe_download`) do not apply to this repository's dependencies, and keeping the hook defeats the ~48 s CI savings.
- **Disable `explicit-preview-rules`.** Rejected because it would silently turn on unrelated preview rules across all Ruff rule groups.
