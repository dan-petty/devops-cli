## 1. Documentation

- [x] 1.1 Add the `review` row to the jobs table in `docs/roadmap/jobs.md` without modifying `docs/adr/`.

## 2. Verification

- [x] 2.1 Verify `git grep -n '^| review ' -- docs/roadmap/jobs.md` and run `uv run pre-commit run docs-check --hook-stage manual --all-files`.
