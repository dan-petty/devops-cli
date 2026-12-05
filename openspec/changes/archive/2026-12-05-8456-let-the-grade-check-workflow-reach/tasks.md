## 1. The Loki address in the devops ConfigMaps

Kind: manifests.

- [x] 1.1 In `k8s/devops/configmap.yaml`, add a comment that names Service `loki` in namespace `logging` on TCP 3100, and under it the key `loki.url: http://loki.logging.svc.cluster.local:3100` after `grafana.url` (`k8s/devops/configmap.yaml:156-161`). Add the same comment and the same key to `k8s/devops/configmap-sandbox.yaml`, which is the credential-free copy of the same configuration.
  - Verification: `$ test "$(kubectl kustomize k8s/devops | grep -c 'url: http://loki.logging.svc.cluster.local:3100')" = 2`
- [x] 1.2 Run the ConfigMap cases that load the two committed files and compare the sandbox copy with the base.
  - Verification: `$ uv run pytest tests/k8s/test_k8s_configmap.py`
- [x] 1.3 Run the manifest check row over the changed base.
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 2. The label rule refuses grade-check

Kind: manifests.

- [x] 2.1 In `k8s/devops/roadmap-service/admissionpolicy.yaml:272-286`, replace the last three lines of the pod label expression with the four lines that the design gives, so a non-stage Service Job that sets `app.kubernetes.io/component: grade-check` is refused. Name `grade-check`, the CronWorkflow and `grade-check-loki-egress` in the comment above the rule (`:267-271`), and end the message of the rule (`:285`) with `is never project-review or grade-check.`.
  - Verification: `$ test "$(grep -c 'grade-check' k8s/devops/roadmap-service/admissionpolicy.yaml)" -ge 3`
  - Verification: `$ uv run python -c 'import yaml; from cel_expr_python import cel; docs=[d for d in yaml.safe_load_all(open("k8s/devops/roadmap-service/admissionpolicy.yaml")) if d]; env=cel.NewEnv(variables={k: cel.Type.DYN for k in ("object","oldObject","request","variables")}); [env.compile(v["expression"]) for d in docs for v in d.get("spec",{}).get("validations",[])]'` (it compiles each rule of the policy, and it fails on an unbalanced parenthesis)
- [x] 2.2 Run the manifest check row over the changed policy.
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 3. The cluster document names what a cluster Job reaches

Kind: documents.

- [x] 3.1 Replace the last sentence of the paragraph of `docs/CLUSTER.md:9` (`Commands that need Qdrant, Prometheus, Grafana, Argo CD or a repository checkout do not run there yet.`) with the one line that the design gives, which names Qdrant on TCP 6333 for each Job but the planner run Job, Prometheus on TCP 9090 for the pod of CronJob `openrouter-reconcile`, Loki only through an egress rule, today the grade-check pods, Grafana and Argo CD for no Job, and a repository checkout in the planner run Job alone. Keep the paragraph on its one line.
  - Verification: `$ ! git grep -n "Commands that need Qdrant" docs/CLUSTER.md`
- [x] 3.2 Run the docs check row over the changed document.
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --all-files`

## Workflow follow-up

- Acceptance criterion 4 of #8456: after the merge of this pull request, the release and the Argo CD sync of Application `devops`, an agent runs `kubectl create --dry-run=server --as=system:serviceaccount:devops:roadmap-service -n devops -f <job>` for a Job whose pod template sets `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: grade-check`. The API server must refuse the Job with the message of the pod label rule, and a second agent posts the result on #8456 (`SECURITY.md:72`). This check needs the release, so it does not hold Ready.
- Acceptance criterion 5 of #8456: after the merge, the release, the Renovate update and the merge of `dan-petty/homelab#276` with the grade-check peer, an agent runs `argo submit -n devops --from workflowtemplate/grade-check --wait`. The Workflow must end `Succeeded`, and its log must hold no `Loki URL is not configured`. A second agent posts the result on #8456 (`SECURITY.md:72`). This check needs a change outside this repository, so it does not hold Ready.
