# Tasks

## 1. Documents: point the archived change at #10270

Kind: documents

- [x] 1.1 In the archived change `2026-12-16-9688-brain-memory-notes-decisions`, say in `proposal.md` and `design.md` that the backlog run moved to #10270, and remove its two `Pending an agent:` bullets and the empty heading "Post-merge checks" from `tasks.md`.
  - Verification: `$ ! grep -rn "Pending an agent" openspec/changes/archive/2026-12-16-9688-brain-memory-notes-decisions/tasks.md`
- [x] 1.2 Check that the roadmap inbox no longer reads a bullet from that folder, and that the documents are current.
  - Verification: `$ uv run devops docs check`
