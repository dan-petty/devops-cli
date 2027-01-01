# Postmortem: a Service outage that opened no incident on 2026-12-11

## Summary

On 11 December 2026, the roadmap Service of devops-cli ran no job for just over 18 hours. A critical alert fired after two minutes and reached the chat channel, but no incident issue opened. The step that opens incident issues ran inside the Service that had stopped. Since 12 December, that step runs on its own.

## Impact

The roadmap Service runs the agent jobs of the project: it plans issues, starts the jobs that write code and watches the checks. It runs in a homelab cluster and works on the repositories of the project.

- **Jobs**: no job ran from 04:30 to 22:47 UTC. In the ten hours before, the Service logged 231 job results.
- **Data**: no data was lost. The store behind the Service stayed healthy.
- **Response**: a critical alert opens an incident issue after 30 minutes. This one opened none.
- **Error budget**: the issues hold no measure of the budget that the outage used, so this page gives none.

## Timeline

**Table 1.** The outage and its two corrections, from the linked issues and pull requests.

| Time (UTC) | Event |
| :--- | :--- |
| Dec 11, 02:51 | [#9397](https://github.com/dan-petty/devops-cli/pull/9397) merges. The Service now stops its work when a marker is missing from its store. Only the commit message tells to write that marker first. |
| 04:25 | An automated update brings the new version to the cluster. No check looks for the marker. |
| 04:30 | The new version takes over, finds no marker and stops each round of jobs. |
| 04:32 | The critical alert fires and reaches the chat channel. |
| 05:02 | An incident issue is due. The step that opens it does not run. |
| 22:28 | [#9468](https://github.com/dan-petty/devops-cli/issues/9468) records the cause. One minute later, [#9469](https://github.com/dan-petty/devops-cli/issues/9469) records that no incident opened. |
| 22:47 | After a second check of the cause, the marker is written one time. Jobs run again, and the alert ends one minute later. |
| Dec 12, 04:29 | The [first correction](https://github.com/dan-petty/devops-cli/pull/9495) is live: a new version does not replace a working one until it can read the marker. |
| 05:12 | The owner approves the design that moves the incident step out of the Service. |
| 14:40 | The [second correction](https://github.com/dan-petty/devops-cli/pull/9553) is live, and the incident step makes its first good run on its own. |
| Dec 13, 14:20 | In a [drill](https://github.com/dan-petty/devops-cli/issues/9725), a test alert opens an incident issue after 35 minutes and assigns it to the owner. |
| 19:20 | The [first real critical alert](https://github.com/dan-petty/devops-cli/issues/9772) after the correction opens its issue after 32 minutes. |

## Root cause

The Service stopped because a necessary setup step was only in a commit message, and the release did not enforce it. To stop was correct. A missing marker can mean that the store lost its data, and then the Service cannot trust the limits that its jobs share.

No incident opened because the step that opens incident issues was one of the jobs of the Service. It stopped with the others.

## Trigger

The update was automatic, so the new version arrived before the marker did. The command in the runbook could not write the marker, because its account was not permitted to complete the check.

## Detection

The alert did its work, and each post reached the chat channel. But the posts mentioned no person, and push and mail were off. An incident issue alone was not sufficient, because those issues had no assignee.

The alert for failed jobs stayed quiet. It counts the jobs that end with an error, and no job ran.

```mermaid
flowchart TB
    subgraph before["December 11"]
        alert1["Critical alert"] --> chat1["Chat channel"]
        alert1 -.->|not read by| step1["Incident step (stopped)"]
        service["Service (stopped)"] -->|runs| step1
    end
    subgraph after["Since December 12"]
        alert2["Critical alert"] --> chat2["Chat channel"]
        alert2 -->|read by| step2["Incident step"]
        cronjob["CronJob, each 10 minutes"] -->|runs| step2
        step2 -->|opens| issue["Incident issue"]
        issue -->|notifies| owner["Owner"]
    end
    style service stroke-dasharray: 4 4
    style step1 stroke-dasharray: 4 4
```

The drawing shows the path of a critical alert before and after the correction. A dashed outline marks a part that had stopped.

## Resolution

The marker was written one time, and the jobs ran again. Two corrections followed in the next 16 hours. [ADR 0069](../adr/0069-the-incident-step-runs-outside-the-service-rounds.md) records why a separate job was better than a mention in the chat, a fallback inside the Service or a new alert tool.

In late December, the jobs moved out of the Service to a schedule of their own. The alert of this outage [went away](https://github.com/dan-petty/devops-cli/issues/11126) with the old design. On 1 January 2027, an offline test made the outage again with the new design. An issue opened, but it had no assignee, because only a warning told of the stopped jobs. That alert is now critical, from release 0.461.25.

## Action Items

**Table 2.** What changed, and the proof of each change.

| Item | Type | Owner role | Issue | State |
| :--- | :--- | :--- | :--- | :--- |
| Run the incident step each 10 minutes as a separate job that needs no Service and no store of the Service. A [test](../../tests/commands/test_roadmap_step_incident.py) makes this outage again and expects the issue. | Detect | Service operator | [#9469](https://github.com/dan-petty/devops-cli/issues/9469) | Closed |
| Assign the issue of a critical alert to the owner, so that GitHub notifies them. The drill of 13 December showed it. | Detect | Service operator | [#9469](https://github.com/dan-petty/devops-cli/issues/9469) | Closed |
| Let the runbook command write the marker with its own account. A [test](../../tests/valkey/test_roadmap_state_acl_contract.py) uses the real access rules. | Mitigate | Service operator | [#9468](https://github.com/dan-petty/devops-cli/issues/9468) | Closed |
| Hold a new version until it can read the marker. This check was in use until 26 December, when the jobs had their own schedule. | Prevent | Service operator | [#9468](https://github.com/dan-petty/devops-cli/issues/9468) | Closed |
| Make the alert for stopped jobs critical. A [rule test](../../tests/fixtures/prometheus_rules/roadmap_sweep_stalled_tests.yaml) holds an outage of 18 hours. | Detect | Service operator | [#12429](https://github.com/dan-petty/devops-cli/issues/12429) | Closed |

## What this does not cover

The incident step needs the cluster, Alertmanager and GitHub. If the cluster stops, no issue opens. A heartbeat to a service outside the cluster covers that case.

## Lesson

The part that reports a failure must not depend on the part that fails. Test that again after each redesign.
