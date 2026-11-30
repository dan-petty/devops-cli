# Tasks

## 1. The pure check

Kind: behavior. Reads: `src/devops_cli/k8s/api.py`, `src/devops_cli/k8s/volume.py`. Changes: `tests/k8s/test_k8s_volume_check.py`, `src/devops_cli/k8s/volume_check.py`, `src/devops_cli/k8s/api.py`.

- [ ] 1.1 Add `tests/k8s/test_k8s_volume_check.py` with captured Node and PersistentVolume objects for the cases of design.md (a control-plane volume under the k3s directory, a prefix-sharing path, a volume under `/mnt/nvme-storage`, a worker volume, a volume with no hostPath, a volume with no affinity, and two offending volumes)
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_volume_check.py` fails on the base
- [ ] 1.2 Add `src/devops_cli/k8s/volume_check.py` with the finding type, the control-plane node names, the control-plane volume findings and the LIST request plan, and add `list_persistent_volume` to the `CoreApi` protocol in `src/devops_cli/k8s/api.py`
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_volume_check.py` passes

## 2. The command

Kind: behavior. Reads: `src/devops_cli/commands/k8s/volume.py`, `tests/commands/k8s/test_k8s_volume_reclaim.py`, `tests/support/fakes/kubernetes.py`. Changes: `tests/commands/k8s/test_k8s_volume_check.py`, `tests/support/fakes/kubernetes.py`, `src/devops_cli/commands/k8s/volume.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`.

- [ ] 2.1 Add `tests/commands/k8s/test_k8s_volume_check.py` for the dry run (no call), a pass (exit 0), and a finding (exit 2 with the name, the node and the path), and add `list_persistent_volume` to `FakeCoreV1` in `tests/support/fakes/kubernetes.py`
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s_volume_check.py` fails on the base
- [ ] 2.2 Add the `check` command to `src/devops_cli/commands/k8s/volume.py` with its heading constant, its help and message strings, as design.md gives it
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s_volume_check.py tests/k8s/test_k8s_volume_check.py` passes

## 3. The documents

Kind: documents. Changes: `k8s/README.md`.

- [ ] 3.1 Name `devops k8s volume check`, its exit code 2 and the base directory `/mnt/nvme-storage` in the section Local-Path Volume Placement of `k8s/README.md`
  - Verification: `$ uv run devops ci docs`
- [ ] 3.2 Regenerate the command reference with `devops docs generate`
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- None.
