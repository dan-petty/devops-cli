## ADDED Requirements

### Requirement: A failed pv-migrate copy keeps the reason block

When the pv-migrate copy of a volume move fails, the `VolumeMoveError` message SHALL hold the reason block of the output, from the `Why the <strategy> strategy <status>:` header to the line before `What the cluster reported:`, and SHALL hold the last non-empty line of the output. The message SHALL hold the block when it starts more than `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters before the end of the output.

#### Scenario: The reason block starts before the 400-character tail

- **WHEN** a failed pv-migrate output holds `Why the clusterip strategy failed:`, its reason lines and `What the cluster reported:` more than 400 characters before its end
- **THEN** the `VolumeMoveError` message holds the header, each reason line and the last line of the output

### Requirement: A failed pv-migrate copy saves its full output

When the pv-migrate copy of a volume move exits with a non-zero code, the move SHALL write the full output to a file in the move save directory, and the `VolumeMoveError` message SHALL name that file.

#### Scenario: The error names the saved output

- **WHEN** the pv-migrate copy exits with a non-zero code
- **THEN** a file in the move save directory holds the full pv-migrate output, and the `VolumeMoveError` message names that file

### Requirement: A failed pv-migrate copy without a reason block keeps the output tail

When a failed pv-migrate output has no reason block, the `VolumeMoveError` message SHALL hold the last `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters of the output.

#### Scenario: No reason block

- **WHEN** a failed pv-migrate output has no `Why the ... strategy ...:` block
- **THEN** the `VolumeMoveError` message holds the last `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters of the output

### Requirement: A failed kubectl request keeps the start of its output

When a kubectl request fails with more than `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters, the `VolumeMoveError` message SHALL hold the first `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters of the output.

#### Scenario: A kubectl failure with a long output

- **WHEN** a kubectl request fails with more than `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters
- **THEN** the `VolumeMoveError` message holds the first `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters of the output

## MODIFIED Requirements

### Requirement: The undo of a stopped copy removes the objects of pv-migrate

When the run stops pv-migrate, by an interrupt or by the time bound, the undo SHALL run `pv-migrate cleanup <operation> --namespace <namespace> --force` before the other undo steps. When pv-migrate ends by itself, it removes its objects, and the undo SHALL not run `pv-migrate cleanup`.

#### Scenario: A stopped copy

- **WHEN** an interrupt or the time bound stops pv-migrate
- **THEN** the undo runs `pv-migrate cleanup` with the operation of the copy first, then the other undo steps

#### Scenario: A failed copy

- **WHEN** pv-migrate exits 23 after many lines of log and a `Why the clusterip strategy failed:` block
- **THEN** the undo runs no `pv-migrate cleanup`, and the error holds the reason block of the output, its last line, and the name of the file that holds the full output
