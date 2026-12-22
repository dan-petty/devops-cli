# Proposal: Ignore the Pillow finding GHSA-rr9w-vmjp-9cg9 of uv audit for 3 days

## Why

The check `Static Analysis` fails on each pull request that runs after 2026-12-22 00:26 UTC (#10968). The hook `uv-audit` reports GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940, severity medium) for `pillow` 13.0.0: integer division and modulo in `ImageMath` can trigger a hardware exception. The advisory names no patched version, and 13.0.0 is the newest release. So no update of `uv.lock` solves the finding.

## What Changes

- `pyproject.toml`: a table `[tool.uv.audit]` with one entry under `ignore-until-fixed`, the finding ID GHSA-rr9w-vmjp-9cg9. Its comment holds the package, the pinned version, the tracking issue #10969 and the expiry date 2026-12-25, 3 days ahead (`SECURITY.md`, section "A Finding with No Fix").
- `SECURITY.md` and `docs/ROUTINE_TASKS.md`: the form of an ignore entry of `uv audit`, and the fact that `devops scan report` does not read its date.
- `skip_specs: true`: the change alters no behavior that a consumer observes.
- The tracking issue #10969 asks for the bump of `pillow` and the removal of the entry.

## Capabilities

None.

## Impact

`uv audit` passes for this one finding. It hides no other finding of `pillow` and no finding of another package. uv stops the entry by itself when the advisory names a fixed version, and the check then fails until the lock holds that version. uv holds no expiry date for an entry, so no tool stops the entry on 2026-12-25: an agent renews or removes it on or before that day, from the comment on #10969. #10970 asks for a check that reads the date.

`uv.lock` holds `pillow` through `pydantic-ai-harness` (extra `coder`, `pillow>=12.3.0`). No file of devops-cli and no other installed package calls `PIL.ImageMath`.

## Feasibility

The premise was confirmed on 2026-12-22:

- `uv audit --frozen` on `origin/main` names the finding for `pillow` 13.0.0 with "No fix versions available", and exits 1. The failed run 50940533021 of `CI Quality Gate` shows the same in the job `Static Analysis`.
- The GitHub advisory database gives GHSA-rr9w-vmjp-9cg9 the severity medium, the range `<= 13.0.0` and no patched version (published 2026-12-22 00:26 UTC).
- PyPI names `pillow` 13.0.0 (2026-10-16) as the newest release.
- uv 0.13.15 reads `ignore-until-fixed` under `[tool.uv.audit]`: with the entry, `uv audit --frozen` exits 0 and `uv lock --check` passes.

## Existing Tool Considered

`uv audit` has the settings `ignore` and `ignore-until-fixed` under `[tool.uv.audit]`. This change adds one entry and no code. `uv lock --upgrade-package pillow` is no option: no released version has the fix.
