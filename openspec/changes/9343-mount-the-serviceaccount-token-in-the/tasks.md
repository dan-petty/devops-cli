# Tasks

## 1. The WorkflowTemplate mounts the token in container main

Kind: other. Reads: `k8s/devops/workflowtemplate-github-settings-drift.yaml`, `k8s/devops/roadmap-service/deployment.yaml`, `docs/SERVICE_PATTERNS.md`. Changes: `k8s/devops/workflowtemplate-github-settings-drift.yaml`.

- [ ] 1.1 Set `spec.automountServiceAccountToken` at `k8s/devops/workflowtemplate-github-settings-drift.yaml:19` to `false` in place of `true` (decision 2 of `design.md`), and change no other key of `spec`.
  - Verification: `$ uv run python -c "import yaml, sys; s = yaml.safe_load(open('k8s/devops/workflowtemplate-github-settings-drift.yaml'))['spec']; print(s.get('automountServiceAccountToken')); sys.exit(0 if s.get('automountServiceAccountToken') is False else 1)"`
  - The command prints `False` and exits 0.
- [ ] 1.2 Add the projected volume `kube-api-access` to the `volumes` of template `plan-stack` (`:187-198`), with `defaultMode: 0444` and the three sources `serviceAccountToken` (`path: token`, `expirationSeconds: 3600`), ConfigMap `kube-root-ca.crt` (item `ca.crt` at `ca.crt`) and the downward API item `metadata.namespace` at `namespace`, in this order. Copy the name, `defaultMode` and the first two sources from `k8s/devops/roadmap-service/deployment.yaml:249-260`. That volume has no `downwardAPI` source, so write the third source as an addition after them (decision 3 of `design.md`). Above the volume, add a comment in the form of the two comment lines of that file (`:247-248`) that names the token that the kubelet renews, the cluster CA, the namespace and the client that reads the token file again.
  - Verification: `$ uv run python -c "import yaml, sys; p = {t['name']: t for t in yaml.safe_load(open('k8s/devops/workflowtemplate-github-settings-drift.yaml'))['spec']['templates']}['plan-stack']; s = [x for x in p['volumes'] if x['name'] == 'kube-api-access'][0]['projected']['sources']; print([list(x) for x in s]); sys.exit(0 if [list(x) for x in s] == [['serviceAccountToken'], ['configMap'], ['downwardAPI']] and s[0]['serviceAccountToken']['path'] == 'token' and s[0]['serviceAccountToken']['expirationSeconds'] == 3600 and s[1]['configMap']['name'] == 'kube-root-ca.crt' and s[1]['configMap']['items'][0]['key'] == 'ca.crt' and s[1]['configMap']['items'][0]['path'] == 'ca.crt' and s[2]['downwardAPI']['items'][0]['fieldRef']['fieldPath'] == 'metadata.namespace' else 1)"`
  - The command prints `[['serviceAccountToken'], ['configMap'], ['downwardAPI']]` and exits 0.
- [ ] 1.3 Mount `kube-api-access` read-only at `/var/run/secrets/kubernetes.io/serviceaccount` in the `volumeMounts` of the `plan-stack` container (`:172-179`), and add no volume and no mount to the templates `resolve-stacks` and `drift-all`.
  - Verification: `$ uv run python -c "import yaml, sys; t = {x['name']: x for x in yaml.safe_load(open('k8s/devops/workflowtemplate-github-settings-drift.yaml'))['spec']['templates']}; m = {x['name']: x for x in t['plan-stack']['container']['volumeMounts']}; print(m.get('kube-api-access'), [n for n in t if any(v['name'] == 'kube-api-access' for v in t[n].get('volumes', []))]); sys.exit(0 if m.get('kube-api-access') == {'name': 'kube-api-access', 'mountPath': '/var/run/secrets/kubernetes.io/serviceaccount', 'readOnly': True} and [n for n in t if any(v['name'] == 'kube-api-access' for v in t[n].get('volumes', []))] == ['plan-stack'] else 1)"`
  - The command prints the mount with `readOnly: True` and the list `['plan-stack']`, and exits 0.
- [ ] 1.4 Run the validators that the hooks of the repository run on `k8s/devops`.
  - Verification: `$ uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Each command exits 0, kube-linter reports no finding on the render of `k8s/devops`, the render is valid against the schema of the CRD catalog, and the hook `argo-lint` reports `Passed`.

## 2. The drift test holds no value of the manifest

Kind: other. Reads: `tests/k8s/test_github_settings_drift.py`, `docs/TESTING.md`. Changes: `tests/k8s/test_github_settings_drift.py`.

- [ ] 2.1 Delete the assertion `assert spec["automountServiceAccountToken"] is True` at `tests/k8s/test_github_settings_drift.py:171`, and add no assertion of the manifest in its place, because `docs/TESTING.md:61-62` gives the form of a manifest to the hooks `kube-linter` and `kubeconform` and to review (decision 4 of `design.md`). Change no other test of the file.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_github_settings_drift.py`
  - The command exits 0 and reports `5 passed`.
  - Verification: `$ ! git grep -n -F 'automountServiceAccountToken' -- tests/k8s/test_github_settings_drift.py`
  - The command exits 0 and prints nothing.

## 3. The Trivy ignore entry goes with the finding

Kind: other. Reads: `.trivyignore.yaml`, `SECURITY.md`. Changes: `.trivyignore.yaml`.

- [ ] 3.1 Delete the `KSV-0036` entry of `.trivyignore.yaml:63-67`, whose path is `k8s/devops/workflowtemplate-github-settings-drift.yaml` and whose `expired_at` is `2026-12-22`, and keep the header, the `vulnerabilities:` list and the other `misconfigurations` entries, the `KSV-0036` entry of `k8s/devops/roadmap-service/deployment.yaml` included (decision 5 of `design.md`).
  - Verification: `$ ! git grep -n -F 'workflowtemplate-github-settings-drift.yaml' -- .trivyignore.yaml`
  - The command exits 0 and prints nothing.
- [ ] 3.2 Prove that the file reports no finding at MEDIUM or above without the entry.
  - Verification: `$ trivy config --skip-check-update --severity MEDIUM,HIGH,CRITICAL --exit-code 1 k8s/devops/workflowtemplate-github-settings-drift.yaml`
  - The command exits 0 and reports `Clean (no security findings detected)`. On the base it exits 1 with `KSV-0036 Protecting Pod service account tokens`.

## 4. The living spec names the manual mount

Kind: other. Reads: `openspec/specs/github-settings-drift/spec.md`, `openspec/changes/9343-mount-the-serviceaccount-token-in-the/specs/github-settings-drift/spec.md`. Changes: `openspec/specs/github-settings-drift/spec.md`.

- [ ] 4.1 Archive the change as the last commit of the pull request with `uv run devops openspec archive 9343-mount-the-serviceaccount-token-in-the`, which writes the MODIFIED and ADDED requirements of `specs/github-settings-drift/spec.md` into `openspec/specs/github-settings-drift/spec.md`, and then run the gate of the tree.
  - Verification: `$ make lint`
  - The command exits 0, the hook `openspec-validate` reports each change and each spec valid, and the hook `openspec-archived` reports the archived change with every task ticked.
  - Verification: `$ ! git grep -n -F 'automountServiceAccountToken: true' -- openspec/specs/github-settings-drift/spec.md`
  - The command exits 0 and prints nothing, so the living requirement names `automountServiceAccountToken: false` and the projected volume.

## Workflow follow-up

- Pending a person: merge the pull request. A merge to `main` changes nothing in the cluster: Application `argocd/devops` reads `k8s/devops` at a release tag (`targetRevision: v0.326.0` on 2026-12-10, from `k8s/argocd/apps/devops.yaml:26` of dan-petty/homelab). release-please then makes the release that holds the merge, and its tag; agents stay out of the release (AGENTS.md).
- Pending an agent: the tag move. A Renovate pull request of dan-petty/homelab moves `targetRevision` of `k8s/argocd/apps/devops.yaml` to that tag or a later one. An agent merges it after its checks pass, and Argo CD syncs Application `devops`.
- Pending an agent: the live check. (0) Gate: run `kubectl -n devops get workflowtemplate github-settings-drift -o json | jq -e '.spec.automountServiceAccountToken == false and ([.spec.templates[] | select(.name == "plan-stack") | .volumes[]?.name] | index("kube-api-access") != null)'` and `kubectl -n argocd get application devops -o jsonpath='{.spec.source.targetRevision} {.status.sync.status}{"\n"}'`. Continue only when the first prints `true` and exits 0, and the second prints a tag at or past the release of the merge and `Synced`. On 2026-12-10 the first prints `false` and exits 1, and the second prints `v0.326.0 Synced`. If the gate fails, run it again later; the gate is a read and is no try of the step. After the gate passes, one agent runs the step once, and tries again at most 1 time (SECURITY.md, Agent Steps; decision 8 of `design.md`). The pods of a run that succeeds go away 5 s after its end (`podGC.strategy: OnWorkflowSuccess`), so the agent reads the pods and the log while the run continues, and it saves each output. (1) `NAME=$(argo -n devops submit --from cronwf/github-settings-drift -o name)`. (2) Every 5 s, for at most 15 min, run `kubectl -n devops get pods -l workflows.argoproj.io/workflow="$NAME" -o json | jq -c '.items[] | select(.metadata.annotations["workflows.argoproj.io/node-name"] | contains(".plan-stack(")) | {pod: .metadata.name, automount: .spec.automountServiceAccountToken, sources: [.spec.volumes[] | select(.name == "kube-api-access") | .projected.sources[] | keys[0]], mounts: [.spec.initContainers[], .spec.containers[] | {name, mounts: [.volumeMounts[] | "\(.name)=\(.mountPath)"]}]}'` until it prints at least one line. On run `github-settings-drift-x8ns9` the same command prints `"automount":null`, `"sources":[]` and no `kube-api-access` mount in `main`. (3) `argo -n devops logs "$NAME" --follow`, which ends with the run. (4) `argo -n devops get "$NAME" -o json | jq -c '{phase: .status.phase, nodes: [.status.nodes[] | select(.templateName == "plan-stack") | {name: .displayName, phase, message}]}'`. The agent then gives `$NAME` and the saved outputs to a second agent, which did not run the submit. The second agent runs command (4) again (the Workflow object stays 86400 s), checks the outputs against the THEN of the scenario `The live plan-stack pod holds the token of the ServiceAccount`, and posts one comment on #9343. The comment holds the pod field `automountServiceAccountToken`, the sources of volume `kube-api-access`, the mounts (volume name and path) of `main`, `wait` and `init`, the count of `serviceaccount/token: no such file` lines in the log of `main`, and the phase of each node `plan-stack(...)` with its plan diff. If the check fails, the second agent puts the evidence in that comment and stops. Each node that ends `Succeeded`, or `Failed` with a real plan diff, closes the fault of #9343.
