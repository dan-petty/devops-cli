# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: a second run keeps one pair of helper entries, repairs a clone that holds two pairs, makes only GET calls and starts no push; a failed seed gives `failed`, the last lines of the git output and exit code 1 for a failed hook, a refusal by Gitea, an unreachable remote and a missing source ref, and the run goes on; the entries of the old URL go before the URL changes, a missing key is no error, another git failure ends only its clone (message, table, exit 1), and a failed unset leaves the old URL for the next run; every matching origin branch is seeded in one push, and a branch that Gitea holds is left out of the seed and of `repos sync`.
  - Verification: `$ uv run pytest -q tests/commands/test_repos_remotes.py tests/commands/test_repos_sync_gitea.py`
- [x] 1.2 Replace the helper entries, remove the entries of the old URL, seed each matching branch, and report a failed seed in the table, the message and the exit code. Print the same message as a warning in the clone step.
  - Verification: `$ uv run pytest -q tests/commands/test_repos_remotes.py tests/commands/test_repos_sync_gitea.py tests/commands/test_repos_gitea.py`
- [x] 1.3 Prove that the new tests fail on `origin/main`.
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`

## 2. Documents

- [x] 2.1 Name the token scopes in `docs/repos/gitea-remotes.md` and in the help of `devops repos remotes`, describe the `seeded` column. Regenerate `docs/commands/repos.md`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release of this change is live, run `devops repos remotes` with the keyring token, show that the second run starts no push and keeps 2 helper entries in each clone, and post the result on #5000.
- Whether the seed push skips the hooks of the clone is an owner decision, tracked in #9763.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
