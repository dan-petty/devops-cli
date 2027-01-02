# Proposal: Remove the ignore entry of the Pillow finding GHSA-rr9w-vmjp-9cg9

## Why

`[tool.uv.audit]` of `pyproject.toml` ignores GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940, severity medium) until 2027-01-05, because no release of `pillow` held a fix (#10969). `pillow` 13.1.0 came on 2027-01-02 and holds the fix, and #12452 put it into `uv.lock`. An entry with no finding hides nothing useful, and its expiry date fails the security check from 2027-01-04.

## What Changes

- `pyproject.toml`: the list `ignore-until-fixed` of `[tool.uv.audit]` is empty. The comment above it stays, because it gives the form of the next entry.
- `skip_specs: true`: the change alters no behavior that a consumer observes.

## Capabilities

None.

## Impact

`uv audit` reports each finding of each package again.

## Feasibility

**Premise verdict:** holds

The premise was confirmed on 2027-01-02:

- The example of the advisory divides the smallest 32-bit number by -1 in `ImageMath`. With `pillow` 13.0.0 the process ends with exit code 136 (SIGFPE). With 13.1.0 it ends with exit code 0.
- The advisory gives the range `<= 13.0.0` and names no patched version. OSV returns no finding for 13.1.0. The release notes of 13.1.0 do not name this CVE, so the example is the proof of the fix.
- `uv audit --frozen` without the entry finds no known vulnerability in 280 packages and exits 0.

## Existing Tool Considered

`uv audit` reads the list. The change removes one entry and adds no code.
