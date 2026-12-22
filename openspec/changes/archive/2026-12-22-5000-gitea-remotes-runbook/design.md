# Design

## Decisions
- Mark check 1 as person-run when `gitea.url` or `gitea.username` is unset because `devops repos gitea connect` edits user `config.yaml`.
- Use a parentless commit in check 8 because `HEAD~1` is a fast-forward when Gitea `main` is behind.
- Keep check 6 on a current checkout without `--no-pull`.

## Rejected alternatives
- Keep `HEAD~1` in check 8: could fast-forward or fail to test non-fast-forward rejection.
