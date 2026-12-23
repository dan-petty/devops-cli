# Design

## Decisions
- Name each CronJob in `resourceNames`. The Service reads only the templates that it uses.
- Name `prepare` first in each strategic merge patch. A merge puts the containers of the patch list first, so the list sets the order.

## Rejected alternatives
- **Permit `get` on all CronJobs of the namespace.** Rejected: the Service needs five of them.
- **Accept any order of the phases in the code and in the admission policy.** Rejected: Kubernetes runs init containers in the list order, so `agent` would run before `prepare`.
- **Use JSON 6902 patches by index.** Rejected: an index changes its meaning when the base list changes, and a name does not.
