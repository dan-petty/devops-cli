# Design

## Decisions

### 1. One Make target holds the check
`make web-ui-check` has `web-ui` as its prerequisite. Then it runs `git add --intent-to-add --ignore-removal` and `git diff --exit-code --stat` on `src/devops_cli/roadmap/project_review/assets/ui`. A person, an agent and the CI job run the same command. The option `--stat` keeps the minified lines out of the log. `emptyOutDir: true` of `web/vite.config.mjs:30` deletes a file that the build does not write. `git add` with a folder also records each deleted file in the index, and the diff then shows nothing: a scratch run with a file `extra.txt` in the index exited 0. The option `--ignore-removal` keeps the file in the index, so the diff shows it as deleted. `git add --intent-to-add` makes a new file of the build show in the diff.

Proof on `origin/main` (e3179526b): the target exits with `make: *** [Makefile:111: web-ui-check] Error 1` and prints `1 file changed, 53 insertions(+), 42 deletions(-)` and the two message lines. A scratch build with `sourcemap: true` also fails and lists `devops-ui.iife.js.map`. A scratch run with a file `extra.txt` in the index fails and prints `1 file changed, 1 deletion(-)`.

### 2. The message names the two commands
On a difference, the target prints `Run 'npm ci --ignore-scripts' and 'make web-ui', then commit src/devops_cli/roadmap/project_review/assets/ui.` to standard error. This is the instruction for a Renovate pull request that updates a package of the bundle.

### 3. A workflow of its own with a path filter
`.github/workflows/web-ui-bundle.yml` has the form of `design-tokens.yml`: the native `on.pull_request.paths` filter, one job in the devtools image, and the release pull request condition. `docs/SDLC.md` ("Where a check runs") gives this form to a check that is not required and applies to some paths. The filter holds each input of the bundle: `web/**`, `package.json`, `package-lock.json`, the token CSS files `src/devops_cli/design/tokens-*.css` (`web/src/styles.css:6-9`), the bundle folder, the `Makefile` and the workflow file. The `@source` lines of `web/src/styles.css:10-12` add no input: their paths resolve under `web/src/` and match no folder. A probe class in `review.html.j2` and one in `store/indexes.py` did not reach the build, and one in `ThemeSwitcher.vue` did.

### 4. The job installs the packages of the lock file
The job runs `npm ci --ignore-scripts`, then `make web-ui-check`. Node, npm, `make` and git come from the devtools image, so the job has no setup action. The packages of the bundle are its sources. A pull request that changes `package-lock.json` must build with that lock file, as a pull request that changes `uv.lock` must test that lock file (`docs/SDLC.md`, #8930). The devtools image holds none of these packages: `npm/package.json` of dan-petty/devtools lists 7 tools, and none is a package of the bundle.

### 5. The dead code goes with the first equal build
The two blocks of `web/src/main.ts` and the rules of the old shell classes of `web/src/styles.css` match no element of a page. The component `OpenUiExecutiveSlot.vue` has no other importer, and Tailwind CSS reads its classes while the file exists: its deletion changes `devops-ui.css` from 79178 to 78858 bytes. The change deletes them before the build, so the first equal bundle holds no code of them.

## Rejected alternatives

- **A job in `pr-checks.yml` on each pull request.** `docs/SDLC.md:225-226` says that a check that does not apply to a change does not run for it, and that a check that is not required gets a workflow of its own with a path filter. `pr-checks.yml:15` also starts on `edited`, so each title edit would pull the devtools image again (53 s in run 51056693194 of `Design Tokens`).
- **A comparison script.** `git diff --exit-code` gives the exit code and the list of files. A script would add code to keep and no result that git does not give.
- **A build with packages of the devtools image.** The image has its own lock file. A Renovate update of `package-lock.json` of this repository would then not change the result of the check, and the bundle would not be the build with the lock file of git.
- **`actions/setup-node` as in the job `Semantic PR title`.** `docs/SDLC.md:227` names that form as temporary until #9839, and the devtools image already holds Node 24.24.0.
- **A Renovate `postUpgradeTasks` entry that builds the bundle.** The instance of the environment repository allows one command, `@devcontainers/cli upgrade` (`allowedCommands` of `k8s/renovate/values.yaml`), with `allowShellExecutorForPostUpgradeCommands: false`. A build task needs a change of that repository and runs the code of the updated packages in the Renovate pod. The issue allows the instruction of the check as the other way.
- **A pytest test that runs the target.** The test jobs hold no `node_modules`, so the test would skip in CI. The CI job runs the target itself.
- **A pre-commit hook.** A Renovate pull request runs no local hook, and the job `Static Analysis` holds no `node_modules`.

## Limits

- The check `UI Bundle` is not a required check of the ruleset `main`. GitHub auto-merge of a Renovate pull request reads only the required checks, so such a pull request can merge while the check fails. The next pull request that changes an input of the bundle then fails the check and names the build commands.
- The path filter repeats the `@import` lines of `web/src/styles.css`. A new `@import` or `@source` line that reads another folder needs a new path in the workflow.
