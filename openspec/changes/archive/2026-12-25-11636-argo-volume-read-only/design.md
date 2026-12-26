# Design: #11636

## Decisions
1. **A patch in each template.** The strategic merge of `podSpecPatch` finds the container by `name` and the mount by `mountPath`, so the patch changes one field of the mount that Argo added.
2. **Each init container of the unit, `prepare` too.** `prepare` writes nothing to the volume, and one rule for all init containers is a simple test.
3. **The test finds the templates by the model key.** A template counts when an init container that is no native sidecar reads `DEVOPS_CLI_AI_API_KEY`. So a new template with this shape fails the test until it has the patch, and no list of names needs an edit.
4. **`supervisor` beside `init` and `wait`.** Pods of both layouts can exist at the same time after a change of the controller, so the code knows the three names and reads no version.

## Rejected alternatives
- **A MutatingAdmissionPolicy that sets the mount for all pods.** Rejected: it adds a cluster object for a field that the template can set, and the manifest no longer shows the pod that runs.
- **The init-less layout alone.** Rejected: it moves the executor binary to a read-only image volume, and the mount `/var/run/argo` of an init container keeps write access.
- **The same patch for `roadmap-stage`.** Rejected: `agent` is a container of a `containerSet`. Argo adds its mounts after the patch, and the executor in that container writes to the volume.
