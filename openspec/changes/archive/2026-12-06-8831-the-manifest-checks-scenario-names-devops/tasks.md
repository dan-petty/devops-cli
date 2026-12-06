# Tasks

## 1. The spec delta

Kind: other (documents). Reads: `openspec/specs/roadmap-service-deployment/spec.md:128-137`, `.pre-commit-config.yaml:286-305`. Changes: `openspec/changes/8831-the-manifest-checks-scenario-names-devops/specs/roadmap-service-deployment/spec.md`.

- [x] 1.1 Add `openspec/changes/8831-the-manifest-checks-scenario-names-devops/specs/roadmap-service-deployment/spec.md` with a `## MODIFIED Requirements` block that restates the requirement "The Service rolls with a surge release" of `openspec/specs/roadmap-service-deployment/spec.md:128-137` word for word, and change only the WHEN line of the scenario "The manifest checks" to `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`. Keep the scenario "A release of the Service" as it is, because `openspec archive` writes the whole requirement from the delta.
  - Verification: `$ npm exec --offline -- openspec validate --all --strict`
  - The command exits 0 and prints `0 failed`. Before the delta it prints `1 failed` and names this change.
- [x] 1.2 Confirm that the delta holds the two scenarios of the requirement.
  - Verification: `$ test "$(grep -c '^#### Scenario:' openspec/changes/8831-the-manifest-checks-scenario-names-devops/specs/roadmap-service-deployment/spec.md)" = 2`
  - The command exits 0. A delta that held one scenario would drop the other one at the archive.
- [x] 1.3 Confirm that the WHEN line names the two hooks and that the delta names no `devops ci`.
  - Verification: `$ grep -n 'uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files' openspec/changes/8831-the-manifest-checks-scenario-names-devops/specs/roadmap-service-deployment/spec.md && ! grep -n 'devops ci' openspec/changes/8831-the-manifest-checks-scenario-names-devops/specs/roadmap-service-deployment/spec.md`
  - The first command prints the WHEN line of the scenario "The manifest checks", and the second finds no match, so it exits 0 and the whole command exits 0.

## 2. The archive writes the living spec

Kind: other (documents). Changes: `openspec/specs/roadmap-service-deployment/spec.md`, and the folder `openspec/changes/8831-the-manifest-checks-scenario-names-devops/` moves to `openspec/changes/archive/<date>-8831-the-manifest-checks-scenario-names-devops/`.

- [x] 2.1 Run `uv run devops openspec archive 8831-the-manifest-checks-scenario-names-devops` after 1.1 to 1.3, in the last commit of the pull request that closes #8831, and commit the archived folder with the change to `openspec/specs/roadmap-service-deployment/spec.md`. Tick this task and 2.2 in the working tree first, because the wrapper stops with `ToolExecutionError` while a task of the change is unticked (`src/devops_cli/openspec/archive.py:93`). The wrapper archives the change, then runs `openspec validate --all --strict`.
  - Verification: `$ npm exec --offline -- openspec validate --archived`
  - The command exits 0 and reports the archived change `<date>-8831-the-manifest-checks-scenario-names-devops`.
- [x] 2.2 Confirm that the living spec names the two hooks in the scenario "The manifest checks" and that the file names no `devops ci`.
  - Verification: `$ sed -n '/#### Scenario: The manifest checks/,/^#### /p' openspec/specs/roadmap-service-deployment/spec.md && ! grep -n 'devops ci' openspec/specs/roadmap-service-deployment/spec.md`
  - The printed scenario names `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`, the scenario "A release of the Service" follows it, and the second command finds no match.

## 3. The checks

Kind: other (documents). Changes: none. The commands read the tree.

- [x] 3.1 Run the two validators of the issue over the whole tree.
  - Verification: `$ npm exec --offline -- openspec validate --all --strict && uv run devops docs check`
  - Both commands exit 0, and the validator prints `0 failed`.
- [x] 3.2 Run the static gate, which holds the hooks `openspec-validate`, `openspec-archived`, `docs-check` and `rumdl-check` at the stage `manual`.
  - Verification: `$ make lint`
  - The command exits 0 and reports no finding.

## Workflow follow-up

- The archived delta `openspec/changes/archive/2026-12-06-8461-replace-app-webhook-reads/specs/roadmap-service-deployment/spec.md:7` keeps its `devops ci` line, and `openspec/specs/tag-gateway-budgets/spec.md:27` keeps its own. No task repairs either: `devops pr check-readiness` refuses a write to the archive of a change that the pull request does not close (`src/devops_cli/roadmap/grounding.py:314-337`), and the second line is in a requirement of another capability. Follow-up: a later change of each capability repairs its line (ADR 0010:123). No issue tracks the second line yet, and this item files none.
- Pending an agent: after the merge, on `origin/main`, run `sed -n '/#### Scenario: The manifest checks/,/^#### /p' openspec/specs/roadmap-service-deployment/spec.md` and `! git grep -n 'devops ci' -- openspec/specs/roadmap-service-deployment/spec.md`, and post in one comment on the item that the printed WHEN line names `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` and that the second command exits 0, or the output that each command printed instead.
