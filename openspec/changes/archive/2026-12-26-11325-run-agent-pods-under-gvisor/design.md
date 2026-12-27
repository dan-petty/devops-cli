# Design

## Decisions

### D1: The `podSpecPatch` of the template sets the class

An Argo template has no field for a RuntimeClass. The patch of the template covers the pod of that template only, so `prepare` and `publish` of `roadmap-implement` stay under runc. `roadmap-stage` runs all its containers in one pod, so the class covers all of them. Argo joins the patch with that of the spec, which keeps `terminationGracePeriodSeconds: 120`.

### D2: `prepare` selects the nodes of the class and reserves its overhead

The claim `run` binds to the node of the first pod. So `prepare` must run on a node that can run the pod of `agent`. A node selector gives this with no change of its runtime. The pod of `agent` requests 16Mi more with the class, so the request of `prepare`, which holds the place for it (#11509), grows from 9280Mi to 9296Mi. The fit check of the Service reads the largest request of the template (`memory_fit.py`), so it counts the overhead too.

### D3: Three annotations share `/var/run/argo`

The Argo executor waits for a file event in this volume. The annotations `dev.gvisor.spec.mount.var-run-argo.share: pod`, `.type: bind` and `.options: rw` make gVisor use one mount for all containers of the pod.

### D4: kube-linter holds the rules, and no pytest test reads the manifests

The issue asks for an invariant test and a manifest test. `docs/TESTING.md` says that a new test reads no committed manifest and that a validator command proves a criterion of a manifest. So the rules are CEL checks of `.kube-linter.yaml`. The hook runs them on the render of `k8s/devops`, also in CI. `agent-pod-sandbox` names the two templates, so it also fails when a template loses its container of the phase `agent`.

### D5: The trial decides after the release

The class goes live with the release. The trial compares 5 units of each job with the 10 units before it. The way back is in `tasks.md`.

## Rejected alternatives

- **The class on the whole WorkflowTemplate `roadmap-implement`.** It puts `prepare` and `publish` under gVisor, which run no command of a model.
- **`prepare` under the class instead of a node selector.** It slows the clone and gives no protection.
- **A trial with a scratch WorkflowTemplate before the merge.** The controller admits only a stored template, and a unit writes to GitHub. The trial needs real units.
