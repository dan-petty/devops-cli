# Tasks

## 1. Manifests

Kind: manifest. No test: the validators below prove it.

- [x] 1.1 Remove the legacy stage keys from `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_configmap.py tests/k8s/test_k8s_configmap_keys.py tests/config`
- [x] 1.2 Check that no removed key stays in either file
  - Verification: `$ ! git grep -n -E "stage_review|fix_plan|stage[.]verify_screen|gate_returns|gate_return_extensions|verify_repair_rounds" k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml`

## 2. Documents

- [x] 2.1 Say in `docs/CLUSTER.md` which tasks the template lists
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- `dan-petty/vibes` in `service.repos`: the list sits in `dan-petty/homelab`, not in this repository. The follow-up is dan-petty/homelab#865.
- Pending a person: run the proof after the release rolls: the command of the proposal prints 0, and the Argo CD Application `targetRevision` equals the release tag.
