# Design: #5330

## Decisions

1. **Placement**: Add `## Move a repository to another owner` to `docs/ROUTINE_TASKS.md` so all routine operational procedures stay in one manual.
2. **Pause mechanism**: Remove the repository from `service.repos` in `dan-petty/homelab` through git and wait for running Jobs to finish, rather than using the cluster-wide stop switch.
3. **Transfer actor**: Name the owner as the only caller of `uv run devops gh api -X POST repos/<owner>/<repo>/transfer -f new_owner=retric-ai` (ADR 0026 decision 6).
4. **Source state cleanup**: Use `uv run devops tf state tf/github/dan-petty rm 'module.repository["<repo>"]'` followed by `uv run devops tf converge tf/github/dan-petty`, because OpenTofu refuses instance keys in `from` addresses.
5. **Target apply**: Use `devops tf converge tf/github/retric-ai` when `CONST_TF_CONVERGE_ROOTS` holds that root; otherwise a person runs `devops tf apply tf/github/retric-ai`.
6. **Package visibility**: Name the owner to set each new container package public on GitHub after the first release and an agent to verify with `skopeo inspect --no-creds`.
7. **Before/after comparison**: Compare the before and after reads in every move rather than relying on a static probe table.
