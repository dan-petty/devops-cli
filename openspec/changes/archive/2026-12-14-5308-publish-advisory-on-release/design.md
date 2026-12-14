# Design: Security advisory publication policy (#5308)

## Decisions

1. **Workflow caller**: Keep `.github/workflows/release.yml` rendered by `dan-petty/github-workflows` (v0.19.1), which invokes `advisories.yml` after `release` and `publish` succeed.
2. **Policy wording**: Document in `SECURITY.md` both the automatic publication condition (`patched_versions` at or below the released version) and the workstation preparation rule run by an agent with the owner's `gh` login only after the public fix merges to `main`.
