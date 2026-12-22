# Design

## Decisions

### 1. The job `semantic-title` hosts the step
The ruleset of `main` requires four checks by the name of a job (`devops gh api repos/dan-petty/devops-cli/rulesets/21466414`). They are `OpenSpec`, `Semantic PR title`, `Static Analysis` and `Tests & Coverage`. No gate job joins them, so a new job is not a required check, and the step must be in one of these jobs. `rg -n "npm ci|setup-node" .github/workflows` shows that only `semantic-title` has Node and the packages of `package-lock.json` (`.github/workflows/pr-checks.yml:46-52`). The step there adds no install, no runner and no container. The owner rule "a workflow installs no package" thus holds with no new exception.

The Node of the job is the Node of `.node-version`, 24.24.0. The devtools image that built the bundle of git has the same Node (#10939, decision 4 of its design).

### 2. The step runs on each pull request, with no path filter
The step is `make web-ui-check` with no `if`. A required check must report on each pull request, and the job runs on each one already. The build and the diff took 0.96 s in a worktree at `origin/main` and 1 s in run 51070625102. So the step adds about 2 seconds to a job of 43 seconds (run 51074524147).

A filter in the step saves these 2 seconds on a pull request that changes no input. It costs a list of input paths in the workflow. A list that misses an input lets a stale bundle merge, which is the defect of #11039. The old workflow had this risk: its header told the reader to add each new `@import` folder to the filter.

The workflow also starts on `edited` (`.github/workflows/pr-checks.yml:15`), so each edit of a title or a body builds the bundle again, for the same 2 seconds.

### 3. The step is the last step, and it writes an annotation
The steps that read the title run first, because the title is the first purpose of the job. The name `Semantic PR title` does not name the bundle. So the step has the plain name `Check the Packaged UI Bundle`, and the target prints its two message lines (`Makefile:112-113`). The step also writes one `::error` annotation.

GitHub shows an annotation on the summary of the run and on the page of the checks, with no need to open the log. The annotation tells that the title is not the cause and names `npm ci --ignore-scripts` and `make web-ui`. The step exits 1 after the annotation, so it hides no error.

### 4. The workflow `web-ui-bundle.yml` goes
The required job runs the same target on each pull request. That set holds each pull request that the path filter of `web-ui-bundle.yml` matched. A second run of the same target in the devtools container gives no other result. Both runs use Node 24.24.0 and the packages of the lock file of the pull request.

The second run costs 67 s, of which 58 s start the container (run 51070625102). So one check owns the rule.

### 5. A contract test holds the rule
`tests/invariants/test_workflow_contracts.py` fails for each of these states:

- The job has no step that runs `make web-ui-check`.
- No step runs `npm ci --ignore-scripts` before it.
- The step has `if` or `continue-on-error`.
- The trigger has a path filter.
- The file `web-ui-bundle.yml` exists.

The work of #9839 removes the Node setup of this job. The test then fails and names the missing install, so that change cannot drop the packages of the bundle step without a decision.

## Rejected alternatives

- **The job `OpenSpec` (`ci.yml:140-188`).** It runs in the devtools image, which has Node, on each pull request. It has no `node_modules` of the lock file: `rg -n "npm ci" .github/workflows/ci.yml` finds no line. The step would need a new `npm ci` step (3 s to 5 s) in a job that has none. The name `OpenSpec` names the bundle no better than `Semantic PR title`.
- **The job `Static Analysis` as a hook of `make lint` (`ci.yml:43-138`).** The job runs on the runner host with no Node setup and no `node_modules`. It would need `actions/setup-node` and `npm ci`, two new installs. The change of #10939 rejected a pre-commit hook for the same cause.
- **The job `Tests & Coverage` (`ci.yml:346-461`).** It joins the coverage data of the shards and holds no Node packages. The six shards hold none also.
- **A new job in `pr-checks.yml` or the check `UI Bundle` as a required check.** The ruleset reads the name of a job, so each of them needs a change of the ruleset, which this item does not allow. The path filter of `web-ui-bundle.yml` also makes the check absent on most pull requests, and a required check that is absent holds the merge.
- **A filter in the step (`dorny/paths-filter`, `git diff` or the file list of `gh pr view`).** Decision 2 gives the numbers: the filter saves about 2 seconds and adds a list of paths that can miss an input.
- **A rule of `.github/renovate.json` that turns off auto-merge for the packages of the bundle.** `openspec/specs/renovate-service/spec.md` and `test_renovate_config_enables_automerge_without_approval_gates` refuse it (#9307).
- **Renovate `postUpgradeTasks` that builds the bundle (option 2 of #11039).** The owner chose option 1.
- **A second run of `UI Bundle` on each push to `main` (option 3 of #11039).** It shows a stale bundle only after the merge, and the owner chose option 1.
- **`if: ${{ !cancelled() }}` on the step, so it runs after a failed title step.** The step would then also run after a failed `npm ci` and fail with `./node_modules/.bin/vite: No such file or directory`, which hides the first cause.

## Limits

- The name of the failed check is `Semantic PR title`. `classify_failure` reads the name of a check and gives `ci_infra` for this name (`src/devops_cli/roadmap/failure.py:431-440`). So the watch row of the Roadmap Service starts no fix unit for it and stops the item. The scenario "A failed title check gets no fix unit" of `openspec/specs/roadmap-watch-row/spec.md` holds this. The name `UI Bundle` gave `ci_infra` also, so this does not change.
- A failed title step hides the result of the bundle step until the title is correct.
- The ruleset does not require a branch that holds the head of `main` (`strict_required_status_checks_policy: false`). Two pull requests that each change the bundle and that git merges with no conflict can leave a bundle that is not the build. The step then fails on each next pull request and names the commands.
- The job `semantic-title` installs packages until #9839. The bundle must be the build with the lock file of the pull request. The devtools image holds the packages of its own lock file. So the bundle step needs `npm ci --ignore-scripts` also after that move, or the owner moves the step. The contract test of decision 5 makes this visible.
