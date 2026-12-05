# Design

## Decisions

- **The Loki address goes in ConfigMap `devops-cli-config`, beside `grafana.url`, in the full cluster DNS form.** The key is `loki.url: http://loki.logging.svc.cluster.local:3100`. The setting exists and the reader already uses it: `src/devops_cli/config/settings.py:614-619` declares `LokiConfig.url`, and `src/devops_cli/k8s/logql.py:448-457` returns it or raises. The WorkflowTemplate mounts the ConfigMap at `/config` and sets `DEVOPS_CLI_CONFIG=/config/devops-cli.yaml` (`k8s/devops/workflowtemplate-grade-check.yaml:57-93`), so the key reaches the step with no manifest change of the Workflow. The form copies `grafana.url` and `argocd.url` of the same file (`k8s/devops/configmap.yaml:156-161`). The comment above the key names the Loki Service in namespace `logging` on TCP 3100, the port that `grade-check-loki-egress` admits (`k8s/devops/networkpolicy-grade-check.yaml:15-22`). A probe of the plan run adds the key to both ConfigMaps of a copy of the tree, and `kubectl kustomize k8s/devops` of that copy then prints the line `url: http://loki.logging.svc.cluster.local:3100` twice, once for each ConfigMap.
- **ConfigMap `devops-cli-config-sandbox` gets the same key.** The file is the credential-free copy of the same configuration, and `tests/k8s/test_k8s_configmap.py::test_the_sandbox_config_is_the_base_config_without_its_credentials` asserts that its `devops-cli.yaml` equals `drop_credential_keys` of the base. A probe of the plan run prints `equal now: True`, then `equal with loki in base only: False`, then `equal with loki in both: True`, so the key in the base alone fails that test. `loki.url` holds no credential, so `drop_credential_keys` keeps it.
- **The key survives `devops k8s deploy-stack --stack devops`.** That command renders the ConfigMap from the checked-in template and the active settings, and the render writes each key of the template again, validates the result with `Settings`, and refuses a key that no setting declares (`src/devops_cli/k8s/configmap.py:101-154`). `loki.url` is a declared setting, so the render keeps it.
- **The pod label rule of `roadmap-service-jobs` refuses `grade-check` with the conjunct that refuses `project-review`.** The rule is at `k8s/devops/roadmap-service/admissionpolicy.yaml:272-286`. Its non-planner branch ends with the three lines

  ```
          (variables.stage ||
          !("app.kubernetes.io/component" in object.spec.template.metadata.labels) ||
          object.spec.template.metadata.labels["app.kubernetes.io/component"] != "project-review")))
  ```

  and the plan replaces them with the four lines

  ```
          (variables.stage ||
          !("app.kubernetes.io/component" in object.spec.template.metadata.labels) ||
          (object.spec.template.metadata.labels["app.kubernetes.io/component"] != "project-review" &&
          object.spec.template.metadata.labels["app.kubernetes.io/component"] != "grade-check"))))
  ```

  so the new group of two comparisons adds one `(` and the last line closes with four `)`, one more than the old last line. A probe of the plan run takes the expression of the policy, applies that replacement, and evaluates it with `cel-expr-python` 0.1.4 against a Job object and the `variables` of the policy. The unpatched expression admits a non-stage Job with `app.kubernetes.io/component: grade-check` (`now=True`), and the patched expression refuses it (`patched=False`). The patched expression admits a stage Job with `roadmap-stage`, a non-stage Job with `roadmap-implement`, a non-stage Job with no component label, and a planner run Job, and it refuses a non-stage Job with `project-review`, as it does now.
- **The comment above the rule and the message of the rule name `grade-check`.** The comment at `k8s/devops/roadmap-service/admissionpolicy.yaml:267-271` gives the reason of each refused label, so it adds `grade-check` with CronWorkflow `grade-check` and `grade-check-loki-egress` as its evidence. The message at line 285 ends `is never project-review.` and becomes `is never project-review or grade-check.`, so a person who reads a refusal sees the label that the Job carried.
- **`docs/CLUSTER.md:9` states the perimeter of each Job, not the perimeter of the namespace.** The plan replaces the sentence `Commands that need Qdrant, Prometheus, Grafana, Argo CD or a repository checkout do not run there yet.` with:

  ```
  `devops-default-perimeter-egress` admits Qdrant on TCP 6333 to each cluster Job but the planner run Job, which reaches no network, and `openrouter-reconcile-egress` admits Prometheus on TCP 9090 to the pod of CronJob `openrouter-reconcile`. Only a pod with an egress rule reaches Loki, today the grade-check pods after the logging policy of `dan-petty/homelab` admits them. Grafana and Argo CD stay out of reach, and only the planner run Job mounts a repository checkout.
  ```

  The sentence stays on the one line of that paragraph, as the file holds each paragraph on one line (`docs/CLUSTER.md:9` is 1073 characters).

  The planner run Job reaches no network because `devops-cli-planner-run` alone selects its pod and that policy holds no rule (`k8s/devops/roadmap-service/networkpolicy-planner-run.yaml:1-19`). The census of the plan run decides each service that the issue names:

  - Qdrant: reachable, by rule 3 of `devops-default-perimeter-egress` (`k8s/devops/networkpolicy.yaml:77-86`) and by `networkpolicy-rag-ingest.yaml:27` for the ingest pods.
  - Prometheus: reachable from one pod, by `openrouter-reconcile-egress` (`k8s/devops/networkpolicy-openrouter-reconcile.yaml:16-23`, TCP 9090), whose selector is the label of CronJob `openrouter-reconcile`.
  - Loki: reachable only from a pod that a policy selects for it, today `grade-check-loki-egress` (`k8s/devops/networkpolicy-grade-check.yaml:15-22`).
  - Grafana and Argo CD: reachable from no Job pod. The rules to namespace `monitoring` on TCP 80 and 3000 and to namespace `argocd` on TCP 80 and 443 are the egress rules of `mcp-server-egress` (`k8s/devops/mcp-server/networkpolicy.yaml:56-73`), and `roadmap-service-ingress` admits namespace `monitoring` on TCP 8001 to the Service pod (`k8s/devops/roadmap-service/networkpolicy.yaml:26-33`).
  - A repository checkout: reachable from one Job pod. Only `k8s/devops/roadmap-service/cronjob-planner-run.yaml:118-121` and `k8s/devops/roadmap-service/deployment.yaml:226` mount a claim, and the planner run Job mounts `roadmap-service-home` at `/repo` read only.
- **The plan keeps each service that the issue names and drops two claims that the manifests contradict.** The issue recommends `Prometheus, Grafana, Argo CD and a repository checkout stay out of reach`. The manifests show that Prometheus reaches one Job pod and that the planner run Job mounts a claim, so the sentence says so. A sentence that keeps both in the out-of-reach list would put the same kind of error in the document as the Qdrant claim that this change removes.
- **The MODIFIED requirement rewrites the `project-review` scenario, which names a test that checks no such thing.** The scenario `A non-stage Job with component project-review` says that `tests/k8s/test_k8s_priority_classes.py` checks the label, and `grep -c "project-review" tests/k8s/test_k8s_priority_classes.py` prints 0. The MODIFIED block states the rule itself, and it adds one scenario for `grade-check` whose proof is the server dry run of the issue. The other four scenarios stay word for word.

## Rejected alternatives

- **Pass `--loki-url` in `k8s/devops/workflowtemplate-grade-check.yaml`.** Each Loki reader in the cluster would need its own copy of the address: `git grep -n "resolve_loki_url(" -- src/` gives 8 lines, the definition at `src/devops_cli/k8s/logql.py:448` and 7 calls. The ConfigMap holds one address for all of them.
- **Keep the label rule and trust the Service to set no `grade-check` label.** The Service sets the labels of each Job that it makes, so a label that the policy does not refuse is a label that the Service can set: the comment above the rule (`k8s/devops/roadmap-service/admissionpolicy.yaml:267-271`) refuses `project-review` for exactly this reason (#7402). Loki has no authentication (#7402), and `grade-check-loki-egress` admits the pod of that label to each log of the cluster.
- **Add a second `ValidatingAdmissionPolicy` for `grade-check`.** It would repeat `matchConstraints` and `matchConditions` of `roadmap-service-jobs` for the same `CREATE` of a Job by the same ServiceAccount, and two rules would then judge one label.
- **Change the ingress policy of namespace `logging` in this repository.** The policy is not a file of this repository: `git grep -n "metadata.name: logging" -- k8s/` gives one line, the egress rule of `grade-check-loki-egress`, and no path of `k8s/` holds an ingress rule of that namespace. `dan-petty/homelab#276` owns it.
- **Use the short Service name `http://loki:3100`.** A short name resolves in the namespace of the Service, `logging`, and the pod runs in `devops`.
- **Add a test of the manifest values.** The owner decision of 2026-11-16 refuses a test of a manifest value (acceptance criterion 1 of the issue), and `openspec/config.yaml` refuses a scenario that names a test which reads a manifest. The render `kubectl kustomize k8s/devops`, the rows `uv run devops ci --check --only kube-linter` and `uv run devops ci docs`, and the server dry run of the issue are the proofs instead.
