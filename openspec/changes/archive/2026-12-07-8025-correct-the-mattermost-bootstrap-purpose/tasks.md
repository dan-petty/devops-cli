# Tasks

## 1. The Purpose and the rule (documents)

- [x] 1.1 Remove "slash commands" from the Purpose of `mattermost-bootstrap`, add the sentence to the **Spec** entry of `CONTEXT.md` and the dated line to ADR 0010.
  - Verification: `$ ! git grep -n -F 'slash commands' -- openspec/specs/mattermost-bootstrap/spec.md && git grep -n -F '(#8025)' -- docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md`
- [x] 1.2 Validate the change artifacts and the documents.
  - Verification: `$ uv run devops openspec validate 8025-correct-the-mattermost-bootstrap-purpose --strict && uv run devops docs check`
