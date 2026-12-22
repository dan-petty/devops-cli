# Tasks

## 1. Ignore entry

- [x] 1.1 Add the entry of GHSA-rr9w-vmjp-9cg9 under `ignore-until-fixed` in `[tool.uv.audit]` of `pyproject.toml`.
  - Verification: `$ uv run python -c "import tomllib; a = tomllib.load(open('pyproject.toml', 'rb'))['tool']['uv']['audit']; assert a == {'ignore-until-fixed': ['GHSA-rr9w-vmjp-9cg9']}, a"`
- [x] 1.2 Run the audit hook. It fails on `origin/main` and passes after 1.1.
  - Verification: `$ uv run pre-commit run uv-audit --hook-stage manual --all-files`

## 2. Documents

- [x] 2.1 Give the form of an entry of `uv audit` in `SECURITY.md` and `docs/ROUTINE_TASKS.md`.
  - Verification: `$ grep -c 'tool.uv.audit' SECURITY.md docs/ROUTINE_TASKS.md`
- [x] 2.2 Check the documents and the change.
  - Verification: `$ uv run devops docs check && openspec validate 10968-uv-audit-ignore-pillow --strict`

## Workflow follow-up

- Pending an agent: on or before 2026-12-25, check the newest release of `pillow` and the advisory in #10969. Bump the lock and drop the entry when a release holds the fix, and renew the entry with new evidence when none does (`SECURITY.md`, "A Finding with No Fix"). After 14 days in all (2027-01-05), ask the owner.
