## ADDED Requirements

### Requirement: One read of the item gives the runner Job
The command SHALL read the issue of the item once, and SHALL take the runner Job name and the runner Job state from the job record of that read. It MUST send no other GitHub request.

#### Scenario: A counting store reads the item once
- **WHEN** a test runs the command for an item whose job record holds a runner Job name, with a fake store that counts its reads
- **THEN** the store read the item once

### Requirement: The console masks the pod log
The command MUST pass each line of the pod log through the masking function of the runner log before it prints it.

#### Scenario: A secret in the pod log
- **WHEN** a test feeds a pod log line that holds a token of the masking rules
- **THEN** the output holds the masked value and not the token

### Requirement: An item with no runner Job is named as never run
For an item whose job record holds no runner Job name, the command SHALL print one line that names the item as never run and MUST send no Kubernetes request.

#### Scenario: A record with no run fact
- **WHEN** a test runs the command for an item whose job record holds no runner Job name
- **THEN** the output is one line that names the item as never run, and the fake cluster client counts no request

## MODIFIED Requirements

### Requirement: The console prints the masked tail of a running Job
While the job record names a runner Job and holds no Job state, the command SHALL print the tail of the log of that Job's pod, masked, and MUST send no GitHub request for it.

#### Scenario: A running Job
- **WHEN** a test gives a job record whose runner Job has no recorded state and a fake cluster client that returns two log lines
- **THEN** the output holds both lines, and the fake store read the item once

#### Scenario: A finished Job reads no pod
- **WHEN** a test gives a job record whose runner Job state is recorded
- **THEN** the command makes no Kubernetes request and names the state of the Job

## REMOVED Requirements

### Requirement: The console prints the recorded trace as the comment table
**Reason**: The job record holds no trace (#8040).
**Migration**: None.

### Requirement: One read of the item gives the trace and the runner Job
**Reason**: The job record holds no trace (#8040).
**Migration**: None.

### Requirement: Every text of the console is masked
**Reason**: The job record holds no trace (#8040).
**Migration**: None.

### Requirement: An item with no recorded run is named as never run
**Reason**: The job record holds no trace (#8040).
**Migration**: None.
