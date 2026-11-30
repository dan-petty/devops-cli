# Design

## Decisions
- **One build gives the namespace to each render that Kustomize makes.** `_kustomize_stream` in `src/devops_cli/k8s/image_pins.py` builds each chart render, as before, and the output of each Kustomize build of a path source. kube-linter matches two objects only on an equal namespace, so the renders of one destination must agree.
- **Only the destination gives a namespace.** With a destination that names none, the build has no transformer, for a chart and for a path source. `helm template` still gets `--namespace default`, which a chart reads as `.Release.Namespace`.
- **The real `kubectl` proves the objects.** `tests/gate/k8s_checks/destination_namespace.py`, a check of the `k8s` row of `devops ci`, reads the objects of a path build. The test of the command proves, with a fake, which renders pass through the build, and with which namespace.
- **What Kustomize decides.** It gives no namespace to the cluster-scoped kinds that it knows. It gives one to a cluster-scoped object that it does not know: a probe showed it for ValidatingAdmissionPolicy, ValidatingAdmissionPolicyBinding, FlowSchema, DeviceClass, ClusterIssuer and a custom resource whose definition in the same build has the scope `Cluster`. It also gives a reference to a moved object, such as a ServiceAccount subject or a webhook Service, the namespace of that object, and it reads `default` in such a reference as no namespace.

## Rejected alternatives
- **Pass a path folder with no kustomization through the same build.** A folder that the lint passes today would fail it: `kubectl kustomize` answers "missing Resource metadata" for a YAML file that is no manifest, "may not add resource with an already registered id" for a duplicate object, and "missing metadata.name" for `generateName`. #7899 holds that folder.
- **Give the chart renders no namespace again.** It brings back the three false findings of #7889 on dan-petty/homelab: `non-existent-service-account` on `mattermost-operator` and on `qdrant`, and `non-isolated-pod` on `qdrant` (`openspec/changes/archive/2026-11-30-7889-k8s-lint-chart-namespace/proposal.md`).
- **A record of `kubectl` that the test of the command replays.** The tests have no recorder and no replay for `kubectl kustomize`: `tests/support/fakes/` holds a replay for git, not for it. A check of a `devops ci` row runs the real tool (docs/TESTING.md).
