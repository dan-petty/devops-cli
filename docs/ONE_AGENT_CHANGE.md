# One agent-built change, from issue to release

On December 28 and 29, 2026, a change that an AI agent planned and wrote went from an issue to a live release. That took less than six hours. The reviews of the project stopped it two times. The second time, they found that the agent could stop the monitoring server.

This page follows that change. Each step is public: [issue #12054](https://github.com/dan-petty/devops-cli/issues/12054) holds the request and the corrections, and [pull request #12061](https://github.com/dan-petty/devops-cli/pull/12061) holds the plan, the code and the reviews.

## The problem

When an alert fires, devops-cli files an issue and an AI agent plans the repair. The agent saw that the alert fired, but it did not see the numbers behind it. So it returned some issues because one reading was missing.

From December 18 to 28, 127 warning alerts became issues. By then, merged changes of the agent had closed 6 of them. The agent service, people and their agents closed nearly all the others in other ways. [Issue #12054](https://github.com/dan-petty/devops-cli/issues/12054) gives this count and asks for the live numbers in the plan.

## What happened

```mermaid
flowchart TB
    issue["Issue"] --> plan["Agent writes the plan"]
    plan --> code["Agent writes the code"]
    corrections["Corrections"] -.-> code
    code --> checks["Automated checks"]
    checks --> review["Two AI reviews"]
    review -->|needs a fix, 2 times| code
    review -->|no defect, third time| merge["Merge"]
    merge --> live["Live release"]
```

The dashed arrow shows the corrections on the issue. They came before the first version and after each stop.

**Table 1.** The steps of the change, from the issue and the pull request.

| Time (UTC) | Event |
| :--- | :--- |
| Dec 28, 22:44 | The issue asks for the live numbers in the plan of an alert. |
| Dec 29, 00:11 | The agent opens a draft pull request that holds only its plan. |
| 00:22 | [Five corrections](https://github.com/dan-petty/devops-cli/issues/12054#issuecomment-8169022346) to the plan go on the issue. A [sixth](https://github.com/dan-petty/devops-cli/issues/12054#issuecomment-8169735668) comes at 00:54. |
| 01:30 | Version 1: the agent writes the code and its tests. |
| 01:48 | [Stopped](https://github.com/dan-petty/devops-cli/pull/12061#pullrequestreview-6538883242): the plan could say that an alert had no data when it had data. |
| 02:47 | Version 2: the agent corrects the message and a time limit. |
| 03:06 | [Stopped](https://github.com/dan-petty/devops-cli/pull/12061#pullrequestreview-6539468285): the agent could stop the monitoring server. |
| 03:21 | Version 3: a proxy stands between the agent and the server. |
| 03:41 | [The reviews](https://github.com/dan-petty/devops-cli/pull/12061#pullrequestreview-6539698555) find no defect. |
| 03:44 | The pull request merges. |
| 04:01 | [Release v0.450.30](https://github.com/dan-petty/devops-cli/releases/tag/v0.450.30) holds the change. |
| 04:40 | The change is live in the cluster. |

## The catch that mattered

To read the numbers, the change opened a network path from the workspace of the agent to the monitoring server. That server also accepts requests that write data, reload the configuration and stop the server. It asks for no password.

A [correction to the plan](https://github.com/dan-petty/devops-cli/issues/12054#issuecomment-8169735668) told this before the agent wrote the code, but it asked only for a note about the risk. The [second review](https://github.com/dan-petty/devops-cli/pull/12061#pullrequestreview-6539468285) refused that. Its reason starts with "Do not merge", because a command of the agent could stop the server.

The [answer](https://github.com/dan-petty/devops-cli/issues/12054#issuecomment-8172637997) was to remove the path. The workspace of the agent now reaches the server only through a proxy, and the proxy permits three read-only requests.

After the release, a [live check](https://github.com/dan-petty/devops-cli/issues/12054#issuecomment-8174387612) sent four requests in the running cluster.

**Table 2.** The requests with the network access of the agent.

| Request | Result |
| :--- | :--- |
| Read the alert rules, through the proxy | Allowed |
| Stop the server, through the proxy | Refused |
| Read the metrics of the server itself, through the proxy | Refused |
| Read the alert rules from the server directly | No connection |

About an hour after the release, the agent [planned a new alert](https://github.com/dan-petty/devops-cli/issues/12054#issuecomment-8174753099). The plan holds the live value and its range of seven days.

## Who decides what

- **The agent** writes the plan, the code and the tests, and it repairs what the reviews find. It works in a sandbox [with no GitHub credential](adr/0061-agent-containers-hold-no-github-credential.md).
- **Automated checks** run on each version: strict type checks, security scans and tests with a [coverage floor](../CONTRIBUTING.md#quality-limits). For a fix, [one more check](../CONTRIBUTING.md#pull-request-life-cycle) proves that a new test fails without the change.
- **Two AI reviews** read each version that passes the checks. One compares it with the issue and the plan. The other looks only for defects.
- **The maintainer** sets these limits. An agent that the maintainer directed wrote the corrections to this change and the design of the proxy. It posted them from the account of the maintainer.
- **A person** merges each code change. This is [a rule of the project](SDLC.md#machine-merges).

## What this does not show

- **It is one change.** From October 29 to December 30, 2026, the project merged [815 pull requests of the agent service](https://github.com/dan-petty/devops-cli/pulls?q=is%3Apr+is%3Amerged+author%3Aapp%2Fdevops-cli-service+merged%3A2026-10-29..2026-12-30). Of these, 449 have the type `docs`, which includes the plans. It closed [68 more](https://github.com/dan-petty/devops-cli/pulls?q=is%3Apr+is%3Aunmerged+is%3Aclosed+author%3Aapp%2Fdevops-cli-service+closed%3A2026-10-29..2026-12-30) with no merge, and [one of them](https://github.com/dan-petty/devops-cli/pull/11864) started from a wrong premise.
- **The reviews miss defects.** In [a trial on 23 versions](roadmap/jobs.md#the-runs-of-a-review-that-read-the-clone) with 16 known blocking defects, the review for defects found about 5. A clean review is not a proof, so the other checks and the person stay.
- **It is not free.** Version 1 took [162 model requests and 17.9 million input tokens](https://github.com/dan-petty/devops-cli/issues/12054#issuecomment-8170636749), and the model read 98% of these tokens from a cache.
- **The result is early.** One good plan after the release is not a trend. The number to watch is how many alerts end in a merged change.
