# Design

## Decisions
- Keep the full three-part untrusted-data rule in `SECURITY.md` (`17. Session Agent Untrusted Text`) and the concise single-sentence rule in `AGENTS.md` and `src/devops_cli/templates/AGENTS.md.j2`, tightening non-semantic phrasing in `AGENTS.md` to stay under `CONST_AGENTS_MD_MAX_CHARS`.
- Add the review-feedback author check directly in the review remediation section of `docs/SDLC.md` and enforce all requirements via `tests/invariants/test_agents_md.py`.

## Rejected alternatives
- Placing the full rule in `AGENTS.md`: exceeds `CONST_AGENTS_MD_MAX_CHARS` (4,500 characters).
- Updating `SECURITY.md` without `AGENTS.md` and `docs/SDLC.md`: leaves the short always-loaded instruction and the review remediation author check undocumented.
