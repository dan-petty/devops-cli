# Tasks

## 1. The base ConfigMaps

- [x] 1.1 In `k8s/devops/configmap.yaml`, replace the two lines `      repos:` and `        - owner/repo` (`:171-172`) with `      repos: []`, delete the line `        app_id: 1` (`:176`), and replace the two lines `        repos:` and `          - owner/repo` (`:275-276`) with `        repos: []`. Change no other line: `        installation_ids: {}` (`:177`) and `        slug: devops-cli-service` (`:178`) stay.
  - Verification: `$ git grep -n -E 'owner/repo|app_id: 1$|installation_id: 1$' -- k8s/devops/configmap.yaml`
  - The command prints nothing and exits 1.
- [x] 1.2 The same 3 edits in `k8s/devops/configmap-sandbox.yaml`: the two lines `      repos:` and `        - owner/repo` (`:169-170`) become `      repos: []`, the line `        app_id: 1` (`:174`) leaves, and the two lines `        repos:` and `          - owner/repo` (`:273-274`) become `        repos: []`. `        installation_ids: {}` (`:175`) and `        slug: devops-cli-service` (`:176`) stay.
  - Verification: `$ git grep -n -E 'owner/repo|app_id: 1$|installation_id: 1$' -- k8s/devops/configmap-sandbox.yaml`
  - The command prints nothing and exits 1.
- [x] 1.3 Confirm the base holds both empty lists and keeps the slug and the empty owner map.
  - Verification: `$ git grep -n -F -e 'repos: []' -e 'installation_ids: {}' -e 'slug: devops-cli-service' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml`
  - The command prints 8 lines, 4 in each file: `repos: []` twice, `installation_ids: {}` once and `slug: devops-cli-service` once. It exits 0.
- [x] 1.4 Confirm the two files load into `Settings` and pass the kube lints.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_configmap.py && uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - The commands exit 0. The test prints `31 passed` at the plan run: it loads both files into `Settings` and checks that `configmap-sandbox.yaml` is `configmap.yaml` with its credential keys dropped. Kube-linter prints `✓ Kube-linter audit passed: no security warnings.`, and kubeconform validates the render of `k8s/devops`.
- [x] 1.5 Prove that a deploy of the base with no override stops at the Service start check and names the setting. Write the script of this task to `.data/agent/scratch/check-base-start.py`, run it, and remove it. It writes only under `.data/agent/scratch/`.
  - Verification: `$ uv run --no-sync python .data/agent/scratch/check-base-start.py`
  - The script prints `Configuration error: service.repos must configure at least one target repository.` and no traceback.

```python
import yaml
from pathlib import Path
from devops_cli.config.yaml_errors import parse_config_yaml
from devops_cli.config.settings import Settings
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.server.service import validate_service_mode

document = yaml.safe_load(Path("k8s/devops/configmap.yaml").read_text("utf-8"))
settings = Settings.model_validate(dict(parse_config_yaml(document["data"]["devops-cli.yaml"])))
try:
    validate_service_mode(settings, raw_webhook_secret="x", has_private_key=True)
except DevOpsCLIError as exc:
    print(exc.message)
```

## 2. The document

- [x] 2.1 In `k8s/README.md`, extend the row `Cluster overrides` of the section `Homelab Values at Deploy Time` (`:470`) with one sentence that says the base ConfigMaps hold no value for `service.repos`, `service.github_app.app_id` and `service.github_app.installation_ids`, and that a deploy with no override stops at the Service start check with an error that names the missing setting. Change no other row and no other sentence.
  - Verification: `$ git grep -n -A 4 -F 'Cluster overrides' -- k8s/README.md && uv run pre-commit run rumdl-check --files k8s/README.md && uv run devops docs check`
  - The first command prints the row with the 3 setting names and the start check, and the other two exit 0.

## 3. The gate

- [x] 3.1 Run the gate over the whole tree.
  - Verification: `$ make lint`
  - The command exits 0. It runs every hook of the stage `manual`, which includes `openspec-validate`, `docs-check`, `kube-linter`, `kubeconform`, `argo-lint`, `rumdl-check` and `mypy`.

## Workflow follow-up

- Pending an agent: post one comment on the pull request that says how the ConfigMaps change first (`docs/CLUSTER.md`, Go-live check): the base stops supplying `service.repos`, `service.github_app.app_id` and `service.github_app.installation_ids`, the `devops-cli-config-overrides` patch of dan-petty/homelab already sets them, so no override patch changes before this pull request, and a cluster whose override does not set them stops at the Service start check. Write no value of the override in the comment.
- Pending an agent: after the merge and before the release rolls `roadmap-service`, run `kubectl -n devops get configmap devops-cli-config-overrides -o jsonpath='{.data.overrides\.yaml}'` and post in one comment on the item the names of the settings that the override holds (`service.repos`, `service.github_app.app_id`, `service.github_app.installation_ids`, `service.github_app.slug`), or the names that it lacks, and no value of them.
- Pending a person: merge the release pull request of this change, because the release steps stay with a person (SECURITY.md, Agent Steps). The release rolls `roadmap-service` onto the image that reads the new base ConfigMap.
- Pending an agent: 30 minutes after the release rolls `roadmap-service`, run `kubectl -n devops get pods -l app.kubernetes.io/name=roadmap-service` and `kubectl -n devops get workflows | grep rag-ingest`, and post in one comment on the item that the Service pod is `1/1 Running` (Ready) and that no `rag-ingest` Workflow that started in the last 30 minutes holds the status `Failed`, or the output that the commands printed instead.
- The docstring of `render_active_devops_configmap` (`src/devops_cli/k8s/configmap.py:216-218`) still calls the cluster-specific fields of the base "safe placeholders". File the follow-up issue `docs(k8s): correct the render docstring of the base ConfigMaps` for a `docs(k8s)` pull request that corrects it: a change to a `.py` file under `src/` in a fix pull request makes `Fail-to-Pass Check` require a changed test that fails on base (`src/devops_cli/core/fail_to_pass.py:392-406`), and this change adds no test.
