## ADDED Requirements

### Requirement: A refused alternatives result with no infrastructure cut exits zero
`devops roadmap alternatives` SHALL exit 0 when it tried items, wrote no check, and each failure it recorded is a refused result with no infrastructure cut: the result line of the failure holds `result=refused` and `infra=false`. The command SHALL keep the reason code on the result line and the failure in the job record of the item, and SHALL write no check for that item.

#### Scenario: A refused reply with no infrastructure cut
- **WHEN** a round of one item refuses the reply of that item because a source cites a URL that no tool returned
- **THEN** the result line holds `result=refused`, `infra=false` and `reason=url`, the job record of the item holds the error class `RefusedReply` and the reason code `url`, and the command exits 0

#### Scenario: A run that stopped with no infrastructure cut
- **WHEN** the run of the model of the only item stops at its usage limit and the job records one failure with the reason code `timeout`
- **THEN** the result line holds `result=refused`, `infra=false` and `reason=timeout`, and the command exits 0

#### Scenario: The publish phase of the one-item pod
- **WHEN** `devops roadmap alternatives --confirm --phase publish --work <dir>` reads an `out/result.json` of status `stopped` with the reason code `output_limit` for the only item of the round
- **THEN** the phase writes the failure in the job record of the item, logs a result line with `result=refused` and `infra=false`, and the command exits 0, so the pod of the Workflow ends `Succeeded`

### Requirement: An infrastructure cut fails the alternatives job
`devops roadmap alternatives` SHALL exit 1 with the error `ROADMAP_ALTERNATIVES_FAILED` when it tried items, wrote no check, and at least one failure it recorded is an infrastructure cut: the result line of that failure holds `infra=true`, because its class is one of the classes of a cut of the infrastructure, such as `provider` for a failed model call or `oom` for a pod over its memory limit.

#### Scenario: A model call that failed
- **WHEN** the model call of the only item of the round fails with an HTTP error of the class `provider`
- **THEN** the result line holds `result=failed`, `class=provider` and `infra=true`, and the command exits 1 with the error `ROADMAP_ALTERNATIVES_FAILED`, which names the item and its reason

#### Scenario: An infrastructure cut in the publish phase of the pod
- **WHEN** `devops roadmap alternatives --confirm --phase publish --work <dir>` reads an `out/result.json` of status `failed` with the class `provider`
- **THEN** the phase writes the failure in the job record of the item, logs a result line with `infra=true`, and the command exits 1 with the error `ROADMAP_ALTERNATIVES_FAILED`, so the pod of the Workflow ends `Failed`

### Requirement: A failure that is not a refused result fails the alternatives job
`devops roadmap alternatives` SHALL exit 1 with the error `ROADMAP_ALTERNATIVES_FAILED` when it tried items, wrote no check, and at least one failure it recorded is not a refused result, also when its `infra` is `false`: the result line of that failure holds `result=failed`.

#### Scenario: A failed read of the tools in use
- **WHEN** the read of deps.dev for the tool of the only reply of the round answers HTTP 502, and the job skips the item
- **THEN** the result line holds `result=failed`, `infra=false` and `reason=HTTPStatusError`, and the command exits 1 with the error `ROADMAP_ALTERNATIVES_FAILED`
