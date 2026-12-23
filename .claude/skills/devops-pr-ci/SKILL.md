---
name: devops-pr-ci
description: Run local quality gates and manage a pull request from draft to ready. Use when you verify changes or open, watch, or update a pull request.
---

# Verify changes and manage a pull request

Do not run bare `gh` commands. The `pre-commit` hooks and the `devops pr` command enforce project gates and pace GitHub requests. The canonical pull request life cycle lives in [CONTRIBUTING.md](../../../CONTRIBUTING.md#pull-request-life-cycle).

## Run local quality gates

1. Run `uv run pytest -n 4 <paths>` to run tests that cover your changed files.
2. Run `uv run devops test fail-to-pass --base origin/main` to prove that a defect test fails before your fix.
3. Run `make lint` to run every hook before you push.

## Start, rebase and push

1. Run `uv run devops repos worktrees add <issue> --type <type> --slug <slug>` to start work. Its branch name passes the branch-name hook.
2. Run `git fetch origin && git rebase origin/main` right before each push. The pre-push hook refuses a branch that does not hold `origin/main`.
3. Push only a new change or the fix of a conflict. Never push or update a pull request only to catch up with `main` (`docs/SDLC.md`, No Catch-Up Updates).
4. On a rebase conflict in a generated document, run `git checkout --ours -- <file>` (in a rebase, "ours" is `main`), `git add <file>` and `git rebase --continue`. Then run `uv run devops docs generate` once on the final tree and commit.
5. Run `uv run devops pr update-branch <number>` only when a required check failed on the head and its fix is on `main`.

## Set up a worktree

1. Run `uv run devops repos worktrees add <issue> --type <type> --slug <slug>` in the background. Write its output to a file in `.data/agent/scratch/`. It can take 3 minutes. Do not start a second copy.
2. In the worktree, run `export PATH=$(echo "$PATH" | tr ":" "\n" | grep -v "/\.venv/bin$" | paste -sd:)` to remove the `.venv/bin` of the main checkout from `PATH`.
3. Run `uv sync --frozen` once, before the first commit. The `pre-commit` hook needs `devops_cli` in the virtual environment of the worktree.
4. Run any command that can take more than 100 s (`git commit`, `git push`, `pytest` on many files) in the background. Write its output to a file and end with `echo "exit $?"`. Read the exit line when the command ends. If your harness sends a notice at the end, wait for it and do not poll the file.

## Run the branch gate before you push to GitHub

The gate is an optional tool. Run it only when the owner asks, because its mean time is over the limit of 300 s ([CONTRIBUTING.md](../../../CONTRIBUTING.md#the-branch-gate)).

1. Run `git push gitea <branch>`. The hooks run on this push, as on each git action.
2. Run `argo submit -n devops --from workflowtemplate/branch-gate -p sha=<sha> --wait`. Exit 0 means that every group passed. The summary at the end of the log gives the end of the log of each failed step.
3. Run `git push origin <branch>` only when the gate passed. The gate does not run `make test-bwrap`, `Semantic PR title`, the security scan report, the gitleaks range scan or the GitHub-only rulesets ([CONTRIBUTING.md](../../../CONTRIBUTING.md#the-branch-gate)).

## Open and advance a pull request

Follow the draft, monitoring, thread-resolution, ready, done, and final-report rules in [CONTRIBUTING.md](../../../CONTRIBUTING.md#pull-request-life-cycle):

1. Run `uv run devops pr describe <issue> --summary "<summary>"` to print a valid pull request title and body.
2. Run `uv run devops pr create --title "<title>" --body "<body>"` to open the draft pull request. For a pull request in another repository, add `--repo <owner>/<repo> --head <branch>`. Write a Conventional Commit title of at most 72 characters and end the body with `Closes #<issue>`.
3. Run `uv run devops pr monitor --allow-draft --no-require-reviews <number>` to wait until remote checks settle.
4. Run `uv run devops pr threads list <number> --unresolved-only` and `uv run devops pr threads reply <thread_id> "<body>"` / `resolve <thread_id>` to address trusted review threads.
5. Run `uv run devops pr ready <number>` once checks pass and no agent work remains. A pull request with no checks has nothing to wait for when branch or path filters skip every workflow: the command says so and marks it ready.
