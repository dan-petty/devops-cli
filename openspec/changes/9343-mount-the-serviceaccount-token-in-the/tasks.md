# Tasks

## 1. The WorkflowTemplate mounts the token in container main

Kind: other. Reads: `k8s/devops/workflowtemplate-github-settings-drift.yaml`, `k8s/devops/roadmap-service/deployment.yaml`, `docs/SERVICE_PATTERNS.md`. Changes: `k8s/devops/workflowtemplate-github-settings-drift.yaml`.

- [ ] 1.1 Set `spec.automountServiceAccountToken` at `k8s/devops/workflowtemplate-github-settings-drift.yaml:19` to `false` in place of `true` (decision 2 of `design.md`), and change no other key of `spec`.
  - Verification: `$ uv run python -c "import yaml, sys; s = yaml.safe_load(open('k8s/devops/workflowtemplate-github-settings-drift.yaml'))['spec']; print(s.get('automountServiceAccountToken')); sys.exit(0 if s.get('automountServiceAccountToken') is False else 1)"`
  - The command prints `False` and exits 0.
- [ ] 1.2 Add the projected volume `kube-api-access` to the `volumes` of template `plan-stack` (`:187-198`), with `defaultMode: 0444` and the three sources `serviceAccountToken` (`path: token`, `expirationSeconds: 3600`), ConfigMap `kube-root-ca.crt` (item `ca.crt` at `ca.crt`) and the downward API item `metadata.namespace` at `namespace`, in the order and the form of `k8s/devops/roadmap-service/deployment.yaml:247-260`. Add the two comment lines of that file above the volume, which name the kubelet renewal and the client that reads the token file again.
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

## 4. The documents name the manual mount

Kind: other. Reads: `openspec/changes/archive/2026-12-08-5328-github-settings-drift/design.md`, `openspec/specs/github-settings-drift/spec.md`, `openspec/changes/9343-mount-the-serviceaccount-token-in-the/specs/github-settings-drift/spec.md`. Changes: `openspec/changes/archive/2026-12-08-5328-github-settings-drift/design.md`.

- [ ] 4.1 Replace the sentence of decision 4 in `openspec/changes/archive/2026-12-08-5328-github-settings-drift/design.md:8` that says `plan-stack` "sets `automountServiceAccountToken: true` for ServiceAccount `github-settings-drift`" with the final state: `plan-stack` sets `automountServiceAccountToken: false` and mounts the projected volume `kube-api-access` read-only at `/var/run/secrets/kubernetes.io/serviceaccount` in container `main`, so `tofu` holds the token of ServiceAccount `github-settings-drift` for the state Secret of namespace `tofu-state`. Keep the rest of the decision: the timeout nesting, the `secretKeyRef` of the App key, `KUBE_IN_CLUSTER_CONFIG=true` and the omission of the other keys of Secret `devops-cli`.
  - Verification: `$ ! git grep -n -F 'automountServiceAccountToken: true' -- openspec/changes/archive/2026-12-08-5328-github-settings-drift/design.md`
  - The command exits 0 and prints nothing.
- [ ] 4.2 Archive the change as the last commit of the pull request with `uv run devops openspec archive 9343-mount-the-serviceaccount-token-in-the`, which writes the MODIFIED and ADDED requirements of `specs/github-settings-drift/spec.md` into `openspec/specs/github-settings-drift/spec.md`, and then run the gate of the tree.
  - Verification: `$ make lint`
  - The command exits 0, the hook `openspec-validate` reports each change and each spec valid, and the hook `openspec-archived` reports the archived change with every task ticked.
  - Verification: `$ ! git grep -n -F 'automountServiceAccountToken: true' -- openspec/specs/github-settings-drift/spec.md`
  - The command exits 0 and prints nothing, so the living requirement names `automountServiceAccountToken: false` and the projected volume.

## Workflow follow-up

- Pending a person: merge the pull request, so that Argo CD syncs the release tag that holds the new WorkflowTemplate into the cluster.
- Pending an agent: after that sync, run `argo -n devops submit --from cronwf/github-settings-drift` (or read the next scheduled run), then run `kubectl -n devops get pod <pod> -o json | jq -c '[.spec.containers[], .spec.initContainers[] | {name, mounts: [.volumeMounts[].mountPath]}]'` on the pod of `plan-stack` and `kubectl -n devops logs <pod> -c main`, and post in one comment on #9343 that the mounts of `main` hold `/var/run/secrets/kubernetes.io/serviceaccount`, that the log of `main` names no missing token file, and the phase of node `plan-stack(...)` with its plan diff. A node that ends `Succeeded`, or `Failed` with a real plan diff, closes the fault of #9343.
