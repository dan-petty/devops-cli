# Tasks

## 1. The WorkflowTemplate mounts the token in container main

Kind: other. Reads: `k8s/devops/workflowtemplate-github-settings-drift.yaml`, `k8s/devops/roadmap-service/deployment.yaml`, `docs/SERVICE_PATTERNS.md`, `tests/k8s/test_github_settings_drift.py`, `docs/TESTING.md`. Changes: `k8s/devops/workflowtemplate-github-settings-drift.yaml`, `tests/k8s/test_github_settings_drift.py`.

- [x] 1.1 Set `spec.automountServiceAccountToken` at `k8s/devops/workflowtemplate-github-settings-drift.yaml:19` to `false` in place of `true` (decision 2 of `design.md`). Change no other key of `spec`.
  - Verification: `$ uv run python -c "import yaml, sys; s = yaml.safe_load(open('k8s/devops/workflowtemplate-github-settings-drift.yaml'))['spec']; print(s.get('automountServiceAccountToken')); sys.exit(0 if s.get('automountServiceAccountToken') is False else 1)"`
  - The command prints `False` and exits 0.
- [x] 1.2 Delete the assertion `assert spec["automountServiceAccountToken"] is True` at `tests/k8s/test_github_settings_drift.py:171`, which task 1.1 makes fail. Add no assertion of the manifest in its place (decision 4 of `design.md`). Change no other test of the file.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_github_settings_drift.py`
  - The command exits 0 and reports `5 passed`.
  - Verification: `$ ! git grep -n -F 'automountServiceAccountToken' -- tests/k8s/test_github_settings_drift.py`
  - The command exits 0 and prints nothing.
- [x] 1.3 Add the projected volume `kube-api-access` with `defaultMode: 0444` to the `volumes` of template `plan-stack` (`:187-198`). Give it three sources in this order. They are `serviceAccountToken` (`path: token`, `expirationSeconds: 3600`), ConfigMap `kube-root-ca.crt` (item `ca.crt` at `ca.crt`) and the downward API item `metadata.namespace` at `namespace`. Copy the name, `defaultMode` and the first two sources from `k8s/devops/roadmap-service/deployment.yaml:249-260`. That volume has no `downwardAPI` source, so write the third source as an addition after them (decision 3 of `design.md`). Above the volume, add a comment in the form of the two comment lines of that file (`:247-248`). The comment names the token that the kubelet renews, the cluster CA, the namespace and the client that reads the token file again.
  - Verification: `$ uv run python -c "import yaml, sys; p = {t['name']: t for t in yaml.safe_load(open('k8s/devops/workflowtemplate-github-settings-drift.yaml'))['spec']['templates']}['plan-stack']; s = [x for x in p['volumes'] if x['name'] == 'kube-api-access'][0]['projected']['sources']; print([list(x) for x in s]); sys.exit(0 if [list(x) for x in s] == [['serviceAccountToken'], ['configMap'], ['downwardAPI']] and s[0]['serviceAccountToken']['path'] == 'token' and s[0]['serviceAccountToken']['expirationSeconds'] == 3600 and s[1]['configMap']['name'] == 'kube-root-ca.crt' and s[1]['configMap']['items'][0]['key'] == 'ca.crt' and s[1]['configMap']['items'][0]['path'] == 'ca.crt' and s[2]['downwardAPI']['items'][0]['fieldRef']['fieldPath'] == 'metadata.namespace' else 1)"`
  - The command prints `[['serviceAccountToken'], ['configMap'], ['downwardAPI']]` and exits 0.
- [x] 1.4 Mount `kube-api-access` read-only at `/var/run/secrets/kubernetes.io/serviceaccount` in the `volumeMounts` of the `plan-stack` container (`:172-179`). Add no volume and no mount to the templates `resolve-stacks` and `drift-all`.
  - Verification: `$ uv run python -c "import yaml, sys; t = {x['name']: x for x in yaml.safe_load(open('k8s/devops/workflowtemplate-github-settings-drift.yaml'))['spec']['templates']}; m = {x['name']: x for x in t['plan-stack']['container']['volumeMounts']}; print(m.get('kube-api-access'), [n for n in t if any(v['name'] == 'kube-api-access' for v in t[n].get('volumes', []))]); sys.exit(0 if m.get('kube-api-access') == {'name': 'kube-api-access', 'mountPath': '/var/run/secrets/kubernetes.io/serviceaccount', 'readOnly': True} and [n for n in t if any(v['name'] == 'kube-api-access' for v in t[n].get('volumes', []))] == ['plan-stack'] else 1)"`
  - The command prints the mount with `readOnly: True` and the list `['plan-stack']`, and exits 0.
- [x] 1.5 Run the validators that the hooks of the repository run on `k8s/devops`.
  - Verification: `$ uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Each command exits 0. kube-linter reports no finding on `k8s/devops`, and the render of `k8s/devops` is valid against the schema of the CRD catalog. The hook `argo-lint` reports `Passed`.

## 2. The Trivy ignore entry goes with the finding

Kind: other. Reads: `.trivyignore.yaml`, `SECURITY.md`. Changes: `.trivyignore.yaml`.

- [x] 2.1 Delete the `KSV-0036` entry of `.trivyignore.yaml:63-67`, whose path is `k8s/devops/workflowtemplate-github-settings-drift.yaml` and whose `expired_at` is `2026-12-22` (decision 5 of `design.md`). Keep the header, the `vulnerabilities:` list and the other `misconfigurations` entries. The `KSV-0036` entry of `k8s/devops/roadmap-service/deployment.yaml` also stays.
  - Verification: `$ ! git grep -n -F 'workflowtemplate-github-settings-drift.yaml' -- .trivyignore.yaml`
  - The command exits 0 and prints nothing.
- [x] 2.2 Prove that the file reports no finding at MEDIUM or above without the entry.
  - Verification: `$ trivy config --skip-check-update --severity MEDIUM,HIGH,CRITICAL --exit-code 1 k8s/devops/workflowtemplate-github-settings-drift.yaml`
  - The command exits 0 and reports `Clean (no security findings detected)`. On the base it exits 1 with `KSV-0036 Protecting Pod service account tokens`.

## 3. The living spec names the manual mount

Kind: other. Reads: `openspec/specs/github-settings-drift/spec.md`, `openspec/changes/9343-mount-the-serviceaccount-token-in-the/specs/github-settings-drift/spec.md`. Changes: `openspec/specs/github-settings-drift/spec.md`.

- [x] 3.1 Archive the change as the last commit of the pull request with `uv run devops openspec archive 9343-mount-the-serviceaccount-token-in-the`. The command writes the MODIFIED and ADDED requirements of `specs/github-settings-drift/spec.md` into `openspec/specs/github-settings-drift/spec.md`. Then run the gate of the tree.
  - Verification: `$ make lint`
  - The command exits 0. The hook `openspec-validate` reports each change and each spec valid. The hook `openspec-archived` reports the archived change with every task ticked.
  - Verification: `$ ! git grep -n -F 'automountServiceAccountToken: true' -- openspec/specs/github-settings-drift/spec.md`
  - The command exits 0 and prints nothing. So the living requirement names `automountServiceAccountToken: false` and the projected volume.

## Workflow follow-up

- Pending a person: merge the pull request that holds tasks 1 to 3. A merge to `main` changes nothing in the cluster. Application `argocd/devops` reads `k8s/devops` at a release tag (`targetRevision: v0.326.0` on 2026-12-10, from `k8s/argocd/apps/devops.yaml:26` of dan-petty/homelab). release-please then makes the release that holds the commit of tasks 1.1 to 1.4, and its tag. Agents stay out of the release (`AGENTS.md`).
- Pending an agent: run `git fetch --tags origin`, then the tag-move steps (1) to (6) below. Only the Renovate group `devops-cli` of dan-petty/homelab (branch `renovate/devops-cli`) moves `targetRevision` of `k8s/argocd/apps/devops.yaml`. It moves the pin only after devops-cli publishes the release.
  - (1) In a checkout of this repository, run `git fetch --tags origin`. Then run `FIX=$(git log -n 1 --format=%H origin/main -G kube-api-access -- k8s/devops/workflowtemplate-github-settings-drift.yaml)`. `$FIX` is the newest commit on `main` that adds or removes a line with `kube-api-access` in the WorkflowTemplate. So it is the commit that adds the volume of task 1.3. If `$FIX` is empty, that commit is not on `main` yet: run step (1) again later. Else run `REL=$(git tag --list 'v*' --contains "$FIX" --sort=v:refname | head -n 1)` and `CUR=$(kubectl -n argocd get application devops -o jsonpath='{.spec.source.targetRevision}')`.
  - (2) The tag move is complete when `[ -n "$REL" ] && [ "$(printf '%s\n' "$REL" "$CUR" | sort -V | head -n 1)" = "$REL" ]` exits 0. Then go to the live check. An empty `$REL` means that no release holds `$FIX` yet: run step (1) again later.
  - (3) If `$REL` is not empty and step (2) fails, run `uv run devops gh pr list -R dan-petty/homelab --search "devops-cli in:title" --json number,title,headRefName`. If it lists a pull request from `renovate/devops-cli`, wait for Renovate, which merges it after its checks pass. Then run step (2) again.
  - (4) If step (3) lists no such pull request, run `uv run devops gh issue view 102 -R dan-petty/homelab --json body --jq .body | grep -F -- '- [ ] <!-- unlimit-branch=renovate/devops-cli -->'`. If it prints no line, devops-cli has not published the release yet, or Renovate has not run since then. Run step (2) again later.
  - (5) If step (4) prints the line, the rate limit holds the update back. Only in this case, the agent ticks that one box on the dependency dashboard dan-petty/homelab#102 and starts one Renovate run. Limit: 1 edit of the dashboard and 1 Job. Run these commands in this order. If a command fails, run no command after it, and stop as step (6) says:
    - `uv run devops gh issue view 102 -R dan-petty/homelab --json body --jq .body > .data/agent/9343-dashboard-before.md`
    - `sed 's|- \[ \] <!-- unlimit-branch=renovate/devops-cli -->|- [x] <!-- unlimit-branch=renovate/devops-cli -->|' .data/agent/9343-dashboard-before.md > .data/agent/9343-dashboard.md`
    - `[ "$(diff .data/agent/9343-dashboard-before.md .data/agent/9343-dashboard.md | grep -c '^[<>]')" = 2 ]`, which exits 0 only when the edit changes the line of that box and no other line.
    - `uv run devops gh issue edit 102 -R dan-petty/homelab --body-file .data/agent/9343-dashboard.md`
    - `kubectl -n devops create job --from=cronjob/renovate renovate-9343`
    - `kubectl -n devops wait --for=condition=complete --timeout=20m job/renovate-9343`. A Renovate Job of 2026-12-10 ran 4 to 8 minutes.
  - (6) 30 minutes after the Job ends, run steps (1), (2) and (3) again. If step (2) passes, go to the live check. If step (3) lists a pull request from `renovate/devops-cli`, wait for Renovate as step (3) says. On 2026-12-10 such a pull request stayed open 4 minutes to 2 hours before Renovate merged it. Else stop: create no second Job, and do not edit the dashboard again. Write `$FIX`, `$REL`, `$CUR`, the output of `kubectl -n devops get job renovate-9343` and the output of step (4) to `.data/agent/9343-tag-move.md`. Then run `uv run devops gh issue comment 9343 -R dan-petty/devops-cli --body-file .data/agent/9343-tag-move.md`.
  - The agent merges no Renovate pull request. The comment of the live check on #9343 names `$REL` and `$CUR`.
- Pending an agent: run `kubectl -n devops get workflowtemplate github-settings-drift -o json | jq -e '.spec.automountServiceAccountToken == false and ([.spec.templates[] | select(.name == "plan-stack") | .volumes[]?.name] | index("kube-api-access") != null)'`, the first command of the gate (0) below. Then run steps (1) to (4) of the live check of the scenario `The live plan-stack pod holds the token of the ServiceAccount` (decision 8 of `design.md`).
  - (0) Gate: run the command of this bullet and `kubectl -n argocd get application devops -o jsonpath='{.spec.source.targetRevision} {.status.sync.status}{"\n"}'`. Go on only when the first prints `true` and exits 0, and the second prints `$REL` or a later tag and `Synced`. On 2026-12-10 the first prints `false` and exits 1, and the second prints `v0.326.0 Synced`. If the gate fails, run it again later. The gate is a read and is no try of the step.
  - Limit: after the gate passes, one agent runs the step once, and tries again at most 1 time (`SECURITY.md`, Agent Steps). The pods of a run that succeeds go away 5 s after its end (`podGC.strategy: OnWorkflowSuccess`). So the agent reads the pods and the log while the run continues, and it saves each output.
  - (1) `NAME=$(argo -n devops submit --from cronwf/github-settings-drift -o name)`.
  - (2) Every 5 s, for at most 15 min, run `kubectl -n devops get pods -l workflows.argoproj.io/workflow="$NAME" -o json | jq -c '.items[] | select(.metadata.annotations["workflows.argoproj.io/node-name"] | contains(".plan-stack(")) | {pod: .metadata.name, automount: .spec.automountServiceAccountToken, sources: [.spec.volumes[] | select(.name == "kube-api-access") | .projected.sources[] | keys[0]], mounts: [.spec.initContainers[], .spec.containers[] | {name, mounts: [.volumeMounts[] | "\(.name)=\(.mountPath)"]}]}'` until it prints at least one line. On run `github-settings-drift-x8ns9`, the same command prints `"automount":null`, `"sources":[]` and no `kube-api-access` mount in `main`.
  - (3) `argo -n devops logs "$NAME" --follow`, which ends with the run.
  - (4) `argo -n devops get "$NAME" -o json | jq -c '{phase: .status.phase, nodes: [.status.nodes[] | select(.templateName == "plan-stack") | {name: .displayName, phase, message}]}'`.
  - Review: the agent gives `$NAME` and the saved outputs to a second agent, which did not run the submit. The second agent runs command (4) again, because the Workflow object stays 86400 s. It checks the outputs against the THEN of the scenario and posts one comment on #9343.
  - The comment holds the pod field `automountServiceAccountToken`, the sources of volume `kube-api-access`, and the mounts (volume name and path) of `main`, `wait` and `init`. It also holds the count of `serviceaccount/token: no such file` lines in the log of `main`, and the phase and the message of each node `plan-stack(...)`.
  - For each node that ends `Failed`, the comment quotes the log lines of `main` that the THEN names. They are `tofu plan stopped with exit code 2`, the drift report of `devops tf drift` (`Configuration Drift:` or `OpenTofu refresh-only plan reported changes.`), and each line `stopped with exit code 1`.
  - If the check fails, the second agent puts the evidence in that comment and stops. Each node `plan-stack(...)` that ends `Succeeded`, or `Failed` with the values of a real plan diff, closes the fault of #9343.
- #9368 deletes the other manifest assertions of `test_github_settings_drift_manifests_kustomization_and_base_config` (`tests/k8s/test_github_settings_drift.py:144-196`), which `docs/TESTING.md:61-62` refuses. This item does not delete them (`design.md`, Non-Goals).
