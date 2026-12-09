# Tasks

## 1. Read the Trivy categories that `main` holds

Kind: data. Reads: none. Changes: none.

- [ ] 1.1 Run the census of the code scanning analyses of `main` for the tool `Trivy` and record each category with its decision: `trivy-image-service`, `trivy-image-runner`, `trivy-image-mcp-server` and `trivy-image-devcontainer` stay, because a workflow uploads each of them (`.github/workflows/ci.yml:486-505`, `:566-576`, `.github/workflows/publish.yml:272-275`, `.github/workflows/image-rescan.yml:49-55`); `trivy-image-uv-seed` goes, because `grep -rn uv-seed .github/` exits 1 after #8775 deleted its image. Write the output and the count of the categories into the pull request. The count of this plan is unverified: no GitHub credential reaches the code scanning API in the plan run, and the issue reports 5 categories with the newest `trivy-image-uv-seed` analysis at 2026-12-06T14:32:54Z
  - Verification: `$ uv run devops gh api --paginate --slurp 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/heads/main&tool_name=Trivy&per_page=100' --jq '[.[][].category] | unique'` prints the categories, each of which the answer of the task decides

## 2. Add the pull request image scan

Kind: workflows. Reads: `.github/workflows/ci.yml`, `.github/workflows/image-rescan.yml`, `.github/actions/image-scan/action.yml`, `.github/workflows/devcontainer-image.yml`, `docs/SDLC.md`. Changes: `.github/workflows/image-scan-pr.yml`.

- [ ] 2.1 Add `.github/workflows/image-scan-pr.yml`. Name it `Image Scan (Pull Request)`. Give it `on.pull_request` with `branches: [main]` and `paths` that name the 14 paths of `IMAGE_CONTENT_PATHS` (`.github/workflows/ci.yml:491-505`), with `/**` after the three directories `src`, `.github/actions/image-scan` and `.github/actions/image-smoke`, and a comment above `paths` that names `.github/workflows/ci.yml` as the owner of the list; give it `workflow_dispatch` beside `pull_request`, `permissions: {}` at the top, the concurrency group `${{ github.workflow }}-${{ github.ref }}` with `cancel-in-progress: true`, and `DO_NOT_TRACK: "1"`. Add the job `devcontainer-image-scan`, named `DevContainer Image Scan`, with `runs-on: ubuntu-26.04`, `timeout-minutes: 5`, the permissions `contents: read`, `packages: read` and `security-events: write`, and the skip of the release pull request `!(startsWith(github.head_ref, 'release-please--') && github.event.pull_request.head.repo.full_name == github.repository)`. Its steps check out the repository with `persist-credentials: false`, log in to `ghcr.io` with `docker/login-action` pinned by commit, and run `.github/actions/image-scan` with `image-ref: ghcr.io/${{ github.repository }}/devcontainer:latest`, `category: trivy-image-devcontainer`, `exit-code: "0"` and `timeout-minutes: 4`, as `.github/workflows/image-rescan.yml:49-55` does. The step that uses the action is named `Scan the DevContainer Image`
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` exits 0 with no finding for `.github/workflows/image-scan-pr.yml`
- [ ] 2.2 Prove that `paths` of the new workflow names the same paths as `IMAGE_CONTENT_PATHS` of `ci.yml`, since a workflow `paths` filter cannot read the `env` of `ci.yml` and a drift makes the `Trivy` check `neutral` again. Correct the workflow until the command prints its line
  - Verification: `$ uv run --no-sync python -c "import yaml,pathlib;c=[v for s in yaml.safe_load(pathlib.Path('.github/workflows/ci.yml').read_text())['jobs']['service-image']['steps'] for k,v in (s.get('env') or {}).items() if k=='IMAGE_CONTENT_PATHS'][0].split();w=[p.removesuffix('/**') for p in yaml.safe_load(pathlib.Path('.github/workflows/image-scan-pr.yml').read_text())[True]['pull_request']['paths']];assert sorted(c)==sorted(w),(sorted(c),sorted(w));print('the two lists match')"` prints `the two lists match`
- [ ] 2.3 Dispatch the workflow on the branch and read the analysis that it uploads, because no pull request of this change changes an image input and its `pull_request` run therefore never starts. Run `uv run devops gh api --method POST 'repos/dan-petty/devops-cli/actions/workflows/image-scan-pr.yml/dispatches' -f ref=<branch>`, wait for the run to end, and read the analysis of the category `trivy-image-devcontainer` for `refs/heads/<branch>`. Write the id of the run and the id of the analysis into the pull request. Stop and return the item when the run fails or uploads no analysis
  - Verification: `$ uv run devops gh api 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/heads/<branch>&tool_name=Trivy&per_page=100' --jq '.[] | select(.category=="trivy-image-devcontainer") | .id'` prints one analysis id

## 3. Delete the stale uv-seed analyses of `main`

Kind: data. Reads: none. Changes: none.

- [ ] 3.1 After 2.3 uploads and reads back the analysis, read the analyses of the category `trivy-image-uv-seed` on `refs/heads/main`, from the newest, and delete each one with `uv run devops gh api --method DELETE 'repos/dan-petty/devops-cli/code-scanning/analyses/<id>'`. Follow the `confirm_delete_url` of each reply with the same method until it is null. Delete one analysis per command, and stop and return the item when a delete fails or when the id that the reply names is not one that the census named. Write the ids that it deleted into the pull request. The image of the category left the repository in #8775, so no workflow uploads it again and the deletion lowers no coverage
  - Verification: `$ uv run devops gh api --paginate 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/heads/main&tool_name=Trivy&per_page=100' --jq '.[] | select(.category=="trivy-image-uv-seed") | .id'` prints nothing

## 4. Record the pull request image scan in the CI document

Kind: documents. Reads: `docs/SDLC.md`, `.github/workflows/image-scan-pr.yml`. Changes: `docs/SDLC.md`.

- [ ] 4.1 Add the section `#### The Pull Request Image Scan` to Phase 4 of `docs/SDLC.md`, after the section of the DevContainer Image (`docs/SDLC.md:262`), with the heading pair `image-scan-pr.yml` and `devcontainer-image-scan` that the other sections hold. Name the trigger and the paths that mirror `IMAGE_CONTENT_PATHS` of `ci.yml`, the scan of `ghcr.io/.../devcontainer:latest` under the category `trivy-image-devcontainer` at exit code 0, and the skip of the release pull request that `docs/SDLC.md:228` requires of a new job that no rule of `main` reads
  - Verification: `$ uv run devops docs check` exits 0

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 7654-align-code-scanning-configs-a-pull`.
- Pending an agent: run `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[] | select(.name=="Trivy") | {conclusion, title: .output.title}'` on the head of a pull request that changes only files under `src/` after the merge, and post in one comment on #7654 the conclusion and the title, which must read `success` or `failure` with no `configurations not found` in the title.
- Pending an agent: run `uv run devops gh api --paginate --slurp 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/heads/main&tool_name=Trivy&per_page=100' --jq '[.[][].category] | unique'` after the merge, and post the list in the same comment on #7654, which must hold `trivy-image-devcontainer`, `trivy-image-mcp-server`, `trivy-image-runner` and `trivy-image-service`, and no `trivy-image-uv-seed`.
