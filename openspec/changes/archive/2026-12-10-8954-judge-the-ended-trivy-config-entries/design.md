# Design

## Decisions
- Use 10001, as #8861 did for the research sweep. Each image file of `/app` belongs to root and any user reads it, and each writable path is an `emptyDir`, so `fsGroup` 10001 gives the write access.
- Keep 1000 for the planner run Job and the Service Deployment. The admission policy requires 1000 for the Job (ADR 0018). The Service volume `roadmap-service-home` uses `local-path`, which ignores `fsGroup`, and its files belong to 1000.
- Keep ADR 0061 as accepted: its text names UID 1000, and the body of an accepted ADR does not change. The sentences of `SECURITY.md` and `docs/CLUSTER.md` name the UID of each pod.
- Leave the ended entries of KSV-0020, KSV-0021, KSV-0125 and KSV-0048 in the file. The owner decides on them (#8954 step 4), and the agent limit ends on 2026-12-13.

## Rejected alternatives
- Renew all entries in 3-day steps: this only moves the date to the agent limit.
- Run the Service pod as 10001 with an init container that changes the owner of the volume: this adds a root container to a pod that has none.
