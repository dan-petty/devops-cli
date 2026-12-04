## ADDED Requirements

### Requirement: The process alert warns before the pod limit
The rule group `roadmap-service` SHALL hold the warning alert `DevopsPodProcessesNearLimit`. It SHALL fire when the tasks of a pod in namespace `devops` stay above 50% of the process limit of that pod for 15 minutes. It SHALL read the pod cgroup series of `container_threads` and `container_threads_max`, and SHALL not count a pod whose limit is 0.

#### Scenario: The tasks stay above half of the limit
- **WHEN** `promtool test rules` evaluates a pod that holds 3072 of its 4096 tasks from the 6th minute
- **THEN** `DevopsPodProcessesNearLimit` fires with the namespace and the pod at the 25th minute, and it does not fire at the 12th minute

#### Scenario: A container series, a pod with no limit, or another namespace
- **WHEN** `promtool test rules` evaluates a container series near the limit, a pod cgroup with a limit of 0, or a pod of another namespace
- **THEN** no alert fires for it
