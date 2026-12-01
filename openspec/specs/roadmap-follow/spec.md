# roadmap-follow Specification

## Purpose
How the follow command shows what a roadmap Job does: the recorded trace of the last run as the table of the pull request comment, the masked tail of a running Job's pod log, the one issue read it sends, and the secrets it masks.

## Requirements

### Requirement: The console prints the masked tail of a running Job
While the job record names a runner Job and holds no Job state, the command SHALL print the tail of the log of that Job's pod, masked, and MUST send no GitHub request for it.

#### Scenario: A running Job
- **WHEN** a test gives a job record whose runner Job has no recorded state and a fake cluster client that returns two log lines
- **THEN** the output holds both lines, and the fake store read the item once

#### Scenario: A finished Job reads no pod
- **WHEN** a test gives a job record whose runner Job state is recorded
- **THEN** the command makes no Kubernetes request and names the state of the Job

### Requirement: The command reference states the budget and the access
The command reference SHALL state that the follow command sends one GitHub request, which reads the issue, and reads the pod log with the kubeconfig of the caller, which needs get and list on pods and get on pods/log.

#### Scenario: The docs check
- **WHEN** A test runs the docs check on the generated command reference.
- **THEN** The check passes and the entry of the command states one GitHub request and the three permissions.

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
