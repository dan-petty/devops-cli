# Proposal: #11938

## Why

Three commands report a good result when nothing ran (#11938). A person, a hook or an agent takes it for a check that passed.

- `devops k8s check-deprecated` says that the check passed and exits 0 when Pluto is not installed, when Pluto fails, and when the target holds no Kubernetes object. It also exits 0 after it prints a removed API (`src/devops_cli/commands/k8s/security_audit.py:321-343`).
- `devops scan report` prints "✓ No findings at or above the configured threshold" when no scanner is installed (`src/devops_cli/commands/scan.py:612`).
- `devops review path`, `branch` and `pr` say "0 findings (Clean)" on a host that cannot start bubblewrap, where no scanner runs (`src/devops_cli/review/report.py:1132`). For a manifest and a Dockerfile they also say that Kube-linter, Pluto and Trivy ran (`src/devops_cli/ai/review/pipeline.py:1293`). Each review says "No external dependencies declared in review scope: Pass.", and no stage fills that list (`report.py:441`).

`devops k8s lint`, `devops k8s validate` and `devops tf lint` exit 1 when their tool did not run, and give the reason.

## What Changes

- `devops k8s check-deprecated` exits 1 on a finding, when Pluto did not run or failed, and when the target holds no Kubernetes object. In the last two cases it prints the status and the reason of the scan.
- The success line of `devops scan report` names the scanners that ran. The command warns about each scanner that failed, is not installed or has a coverage gap. When no scanner ran, it says that nothing was checked, gives the reason of each scanner and prints no success line. Its exit code stays.
- The JSON and YAML output of `devops scan report` holds `outcomes`: the status and the reason of each scanner. For a folder with no lock file, osv-scanner has the status `not_applicable`.
- The report of a review with no finding calls its result clean only when a static analyzer ran, no analyzer has a gap and no file was skipped. Otherwise `review.md`, the terminal line and the summary table say what the review left unchecked. The exit code of a review stays.
- In a review, Kube-linter, Pluto and Trivy have the worst state of their files when no file failed. A host with no sandbox gives a coverage gap, and a host with no Trivy gives `not installed`.
- When a review looked up no dependency at OSV.dev, or no network reference at Shodan or Cloudflare, `review.md` and the terminal say so.

## Capabilities

### New Capabilities

- `k8s-check-deprecated`: what `devops k8s check-deprecated` says and how it exits for a scan that did not run, a finding, a clean scan and a target with no object.

### Modified Capabilities

- `security-scan-surface`: what `devops scan report` says with no finding, and the outcomes in its JSON.
- `review-coverage-gaps`: what a review report says about a gap, about an analyzer that scanned no file, and about dependencies and network references that no stage looked up.

## Impact

- A script or a hook that runs `devops k8s check-deprecated` gets exit 1 for a deprecated or removed API, on a host with no Pluto, and for a target with no Kubernetes object. No workflow, hook, script or MCP tool of this repository runs the command.
- A script that searches the output of `devops scan report` or of a review for the old texts finds the new ones. No code of this repository reads these texts.
- A review of a manifest in a tree with no `kubernetes_version` in `.devops/review.toml` lists a coverage gap for Pluto. Before, it said that Pluto ran. This repository declares the version.
- The sections of a review report on dependencies and network references stay, with a true text. No stage of a review fills them.
- No option, dependency, manifest or workflow changes.

The change fits one pull request.

## Feasibility

Each defect was seen on `main` at `737f5ed9b`, on a host with no bubblewrap:

- With no scanner on PATH, `devops k8s check-deprecated <folder>` printed that the check passed and exited 0. With Pluto 5.24.7 it exited 0 on a Deployment on `extensions/v1beta1`, on a missing folder and on an empty folder.
- With no scanner on PATH, `devops scan report <folder>` printed the check mark and exited 0.
- `devops review path app.py --no-pre-analysis --no-group-analysis` printed "No static analyzer ran" during the scan, then "0 findings (Clean)" and "All clean" in its summary, and exited 0.
- For a folder with a `requirements.txt`, `review.md` said "No external dependencies declared in review scope: Pass." With `--full` the terminal said "✓ Clean (0 dependencies)".
- `devops review path . --no-group-analysis`, for a folder with a ConfigMap and a Dockerfile, said "Kube-linter, Pluto, Trivy ran". The coverage table of `review.md` said `scanned` for both files. With the setting of a runner pod, `DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER=true`, it said the same.

The same commands ran again with the change. Not run: a review on a host where bubblewrap starts, a review with a model, a review of a pull request, and a review in a real runner pod.

## Existing Tool Considered

kube-linter fails for a target with no object when it gets `--fail-if-no-objects-found`, and `devops k8s lint` gives it that option. `pluto detect-files --help` of Pluto 5.24.7 lists no such option. So `check-deprecated` looks for an object itself, with the YAML loader of the project. Cost: about 30 lines in `src/devops_cli/security/pluto.py`, about 5,000 tokens and less than 1 hour. The search can go when Pluto gets the option. The other parts use the scan outcomes and the analyzer states that exist. The change deletes no internal code but one entry of `CONST_AGENT_SCAN_STATUS_WORDS`, for the status `clean`.
