# Proposal: Find superseded ADR citations in k8s and the docs (#8552)

## Why

`tests/invariants/test_adr_superseded_citations.py` scanned only `src/`, `tests/`, and `.github/` across `.py`, `.md`, `.yml`, and `.yaml` files. Stale citations to superseded ADRs (0015, 0016, 0019, 0020, 0021) remained in `k8s/devops/`, `k8s/README.md`, `docs/`, root Markdown files, and `.agents/skills`.

## What Changes

- Widen `_SCANNED` in `tests/invariants/test_adr_superseded_citations.py` to include `k8s/devops`, `docs` (excluding `docs/adr`), `.agents/skills`, `k8s/README.md`, and root `*.md` files (excluding `CHANGELOG.md`), and add `.conf` to the scanned suffixes.
- Add a per-`(relative_path, adr_number)` history exception table (`_HISTORY_EXCEPTIONS`) seeded with `("docs/SELF_IMPROVEMENT.md", 1)` without skipping the file or pinning line numbers.
- Update all active citations to superseded ADRs across `k8s/devops/`, `k8s/README.md`, `docs/`, `CONTEXT.md`, `README.md`, and the three skill roots (`.agents`, `.claude`, `.kilocode`) to the ADRs in force (0042, 0044, 0047, 0049, 0059).
- Update `docs/adr/README.md` and living spec `openspec/specs/adr-records/spec.md` with the widened scope and `.conf` suffix.

## Existing Tool Considered

No open tool scans project-specific MADR front matter against repository citations. The change extends the existing pytest invariant using `devops_cli.roadmap.adr.adr_of` and adds no dependency.

## Impact

- Affected specs: `adr-records`
- Affected files: `tests/invariants/test_adr_superseded_citations.py`, `docs/adr/README.md`, `k8s/devops/`, `k8s/README.md`, `docs/`, `CONTEXT.md`, `README.md`, `.agents/.claude/.kilocode/skills/ask-jev/SKILL.md`
