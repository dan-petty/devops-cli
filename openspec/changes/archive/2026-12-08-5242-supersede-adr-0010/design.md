# Design

## Decisions

1. **Superseding record number and form:** Assign ADR `0062` (`docs/adr/0062-openspec-changes-plan-each-item.md`), set `kind: tool` with `## Leaving the Tool`, apply the post-`#8578` / `#6555` / `#6409` / `#8349` corrections from `#5242` comment triage, and keep body word count `<= 1,000`.
2. **Bidirectional supersession:** Set `supersedes: ["0010"]` on ADR `0062` and `status: superseded` + `superseded-by: ["0062"]` + `- 2026-12-08: Superseded by ADR 0062.` on ADR `0010`, leaving ADR `0010` body untouched (`body-hash` preserved).
3. **Citation routing:** Move active rule/implementation citations (`src/devops_cli/`, `tests/commands/`, `.gitignore`, `.pre-commit-config.yaml`, `openspec/config.yaml`, `docs/SDLC.md`, `docs/agent/README.md`, `docs/roadmap/alternatives.md`, census test in `test_roadmap_adr.py`) to ADR `0062`; point trial citations (`defaults.py`, `test_openspec_scaffold.py` Design note) to `#1753`; keep historical fixtures and `openspec/specs/adr-rumdl-hook/spec.md` intact; update `verdicts/spec.md` scenario wording to name "an ADR".

## Rejected alternatives

- **Editing ADR 0010 in place:** Prohibited by `docs/adr/README.md` (`body-hash` check) and would retain outdated rules.
- **Amending ADR 0010 a second time:** Leaves its 9,120-word body and 662 option tokens in force (`docs/adr/README.md:74`).
