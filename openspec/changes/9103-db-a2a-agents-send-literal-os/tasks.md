# Tasks

## 1. Add the upstream report to the existing row

Kind: documents. Reads: `src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` (row 39 and row 54), `openspec/specs/litellm-a2a-kb/spec.md`. Changes: `src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md`.

- [ ] 1.1 In row 39 (`os.environ/` resolution in agent entry), append `[BerriAI/litellm#57192](https://github.com/BerriAI/litellm/issues/57192)` after the existing `dan-petty/devops-cli#9103` link, with `, ` between the two links. Keep the Check, Result and Measured Behavior cells, the `reviewed` date and operational rule 4 unchanged.
  Verification: `$ git grep -n -E 'POST /v1/agents.*57192' -- src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` prints exactly one line.
- [ ] 1.2 Run the Markdown hooks on the changed file.
  Verification: `$ uv run pre-commit run --files src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` exits 0.
- [ ] 1.3 Run the generated-document and path check.
  Verification: `$ uv run devops docs check` exits 0.
- [ ] 1.4 Run the knowledge base metadata and loader tests.
  Verification: `$ uv run pytest -n 4 tests/ai/test_kb.py tests/review/test_kb_manuals_metadata.py` passes.
- [ ] 1.5 Run the secret scan of the manual.
  Verification: `$ uv run devops scan secrets src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` exits 0 with no finding.

## Workflow follow-up

- Pending an agent: after the merge, run `git grep -n -E 'POST /v1/agents.*57192' -- src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` on `main` and post the printed row in one comment on #9103.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
