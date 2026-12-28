# Design

## Decisions

### 1. The annotations share each large `emptyDir` of the agent
With `share: pod` and `type: bind`, gVisor holds an `emptyDir` as a file system in the sandbox, with one file on the node behind it. The size limit of the volume still counts that file. All containers of the pod are in one sandbox, so each one sees the changes of the others.

### 2. The volumes of the state stay as they are
`state` and `agent-state` are small and separate the phases. They get no annotations. In a test pod with the containers and the nested volumes of `roadmap-stage`, `agent` saw no file of `state`, and read-only mounts stayed read-only.

## Rejected alternatives

- **Annotations for the volume `run` of `roadmap-implement`.** It is a claim. From the source of gVisor, the shim finds no volume folder with that name, and the pod does not start.
- **`type: tmpfs`.** The times are almost the same (`devops docs check` 46.4 s, `pre-commit install-hooks` 66.0 s), and the files use the memory of the pod.
- **The platform `kvm`.** It needs a change of each node. Measure the trial of #11325 with this change first.
- **The class `runc`.** It removes the sandbox. The trial of #11325 decides on it.
