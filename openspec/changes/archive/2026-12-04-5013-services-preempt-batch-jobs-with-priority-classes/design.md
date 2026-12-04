# Design

## Decisions

- Define `platform` (`1000000`), `service` (`100000`), and `batch` (`-10`, `preemptionPolicy: Never`) in `k8s/devops/priorityclasses.yaml` with `argocd.argoproj.io/sync-wave: "-1"` so Argo CD applies the cluster-scoped classes before wave `0` workloads start pods.
- Update `roadmap-service-jobs` in `k8s/devops/roadmap-service/admissionpolicy.yaml` to require `has(object.spec.template.spec.priorityClassName) && object.spec.template.spec.priorityClassName == "batch"` alongside `!has(object.spec.template.spec.nodeName)`.
- Assign `priorityClassName: batch` to CronJobs `devops-cli-runner`, `roadmap-stage`, and `devops-cli-planner-run`; assign `podPriorityClassName: batch` on Argo `WorkflowTemplate` `rag-ingest`; assign `priorityClassName: service` on Deployment `roadmap-service`.
- Leave platform and stack workload assignments in `dan-petty/homelab#291` because those manifests live in the homelab repository.
- Verify manifests with `kube-linter`, `kubeconform`, and plain pytest checks in `tests/k8s/test_k8s_priority_classes.py` (since `#8041` removed `tests/gate/k8s_checks/`).

## Rejected alternatives

- Setting `batch` to `0` or positive values: rejected because `0` equals unclassed pods rather than ordering batch workloads below default priority.
- Reusing `system-cluster-critical` or `system-node-critical`: rejected because those values are reserved for Kubernetes system components and can preempt critical cluster pods.
- Making `priorityClassName` optional in `roadmap-service-jobs`: rejected because an unclassed Job keeps priority `0` above `batch`.
