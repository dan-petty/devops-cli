# Tasks

## 1. Behavior

- [x] 1.1 Update rules `AW-T6` and `AW-G1` in `docs/guidelines/agentic-jobs.md` and `AW-G1` row plus remove `## Planned changes` in `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ git grep -n -i "command gate" -- docs` (exits 1 / no match)

## 2. Documents

- [x] 2.1 Validate documentation and project lint checks
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
