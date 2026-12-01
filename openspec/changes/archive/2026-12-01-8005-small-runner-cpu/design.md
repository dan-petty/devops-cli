# Design

## Decisions

- **The small row has 2 CPUs.** It is the smallest whole number above the value that fails. The worker count of `pytest-xdist` follows the CPU limit, as before.
- **The size rule of the policy admits an update that keeps the pod template.** The API server keeps the pod template of a Job, and the Service updates a running Job to move its deadline. Without this rule, each update of a running Job of an old row is refused until the Job ends. An update that changes the template still has to be a row of the table.

## Rejected alternatives

- **Raise the 40 s limit of the pre-push hook.** It loosens a check, and the same hook runs at the push of each person.
- **Give every Job the large row.** It requests 4 CPUs and 11Gi for each small item.
- **Let the policy admit 1 CPU and 2 CPUs for the small row.** The table and the policy then differ, and a gate check holds them equal.

## Limits

#8002 stays open: `devops k8s catalog` starts 8 renders in a container of any size.
