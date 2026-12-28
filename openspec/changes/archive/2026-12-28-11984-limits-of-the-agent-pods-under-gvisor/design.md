# Design

## Decisions

### 1. The limits of `supervisor` are in the `podSpecPatch` of the template
Argo adds its containers first and then applies the patch as a strategic merge, which finds a container by its name. In a server dry run with the recorded pods of a stage unit and an implement unit, the patch added only the four values to `supervisor`. When a pod has no container `supervisor`, the API refuses it (`spec.containers[0].image: Required value`). Argo does not repeat a pod that the API calls invalid, so the Workflow ends with an error. So a change of the pod layout of Argo is visible and does not remove the limit in silence.

### 2. The values come from the measured use
The highest memory use of `supervisor` in 7 days was 135.5 MiB over 2,941 pods. The request is 192Mi, and the limit is 256Mi, so the peak is 53 % of the limit (T1 of the Kubernetes guideline). The requests are explicit, because Kubernetes copies a limit into a request that is not set.

### 3. `prepare` requests the whole pod of `agent`
The claim `run` ties `agent` to the node of `prepare` (#11509). So the request of `prepare` grows by the request of `supervisor`. The test that compares the two pods now counts the containers of the `podSpecPatch`.

### 4. A linter rule on the render keeps the limits
The check reads each container, init container and sidecar of the template, and each limit must be above 0. `supervisor` is in no field of the template, and CEL reads no YAML in a text.

A search for the line `limits:` in the `podSpecPatch` is not enough. On a wrong level, that line gives `supervisor` no limit. A patch can also add a container without limits, or take the limits of another container away.

So the whole `podSpecPatch` has one fixed form: the class, then only the container `supervisor` with its `resources`. The check admits no other patch that sets the class or names containers, in the template or in the spec of the WorkflowTemplate. A correct patch in another form is a finding too, and the text of the check names the form.

## Rejected alternatives

- **`executor.resources` in the configuration of the Argo controller.** It changes the pod of each Workflow of the cluster, and it is in another repository. A later template under the class would have no check for it here.
- **`podResources` of the Argo template.** It gives the pod a fixed number, which does not follow the size of `agent`.

## Risks

- **An agent that needs more memory than the limit of the pod now ends.** The first 3 units under the class used at most 3.8 GiB. `agent` has 12 GiB for stage and 9 GiB for implement.
- **The time of a unit.** In a test with the volumes of #11973, the hooks, `devops docs check` and the pytest collection took the same time with and without the limits, within 3 %.
