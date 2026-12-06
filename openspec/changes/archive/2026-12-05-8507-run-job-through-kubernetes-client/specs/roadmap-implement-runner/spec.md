## ADDED Requirements

### Requirement: run-job calls the Kubernetes API through the client
`devops k8s run-job` and `devops roadmap implement --item` outside a runner SHALL read the CronJob, list the running Jobs and create the Job through `ClusterJobs` of the Kubernetes client. They SHALL read the pods and follow the log through it too. They SHALL start no kubectl process. Each `ClusterJobs` call SHALL have the connect bound of 5 seconds and the read bound of 10 seconds. The shared client configuration SHALL not change.

#### Scenario: A run starts no kubectl
- **WHEN** `run-job` runs with the Kubernetes API faked and the process edge faked
- **THEN** the Job is created and followed, and the process edge records no call

#### Scenario: The call bound
- **WHEN** `ClusterJobs` makes any call
- **THEN** the call passes `_request_timeout=(5.0, 10.0)`

### Requirement: run-job follows the newest pod until the deadline of the CronJob
The follow SHALL read the whole log of the newest pod of the Job by creation time, with no tail limit. Its read bound SHALL be the `activeDeadlineSeconds` of the CronJob plus 300 seconds. The start wait SHALL poll every 2 seconds for `--start-timeout` seconds until the container runs or ended. It SHALL not wait for the phase of the pod.

#### Scenario: A stage Job
- **WHEN** `run-job --template stage` follows a Job
- **THEN** the read bound of each log read is 11,100 seconds

#### Scenario: A pod that runs again
- **WHEN** the Job has an old pod that ended with 75 and a newer pod that ended with 0
- **THEN** run-job reads the log of the newer pod and exits with 0

#### Scenario: A container that does not start
- **WHEN** no pod runs the container within `--start-timeout`
- **THEN** run-job exits 1, names the container and the Job, and reads no log

#### Scenario: Secrets in the log
- **WHEN** a log line holds a secret
- **THEN** run-job writes the line with the secret masked

### Requirement: run-job reads the exit code of the pod that it streamed
The exit code SHALL come from the status of the container in the pod that run-job streamed. A newer pod that the Job made after the stream ended SHALL not change it. run-job SHALL read the status up to 10 times.

#### Scenario: A pod that replaces the streamed pod
- **WHEN** the streamed pod ended with 75 and the Job made a newer pod with no exit code after the stream ended
- **THEN** run-job exits with 75

### Requirement: run-job ends with exit 1 on a call error
A call of run-job can fail with a reply of the API server, a configuration error, a connection error or an `OSError`. Every `ClusterJobs` call SHALL raise `ClusterJobError` for each of these errors, with the error as the cause. Run-job SHALL print a message and exit 1 for each of them. A failure after the create SHALL name the Job, say that it can still run, and show the kubectl command that describes it.

#### Scenario: A stream that breaks
- **WHEN** the log stream raises a connection error after one line
- **THEN** run-job prints the line, prints a message that names the Job, and exits 1

#### Scenario: A silent API server
- **WHEN** a `ClusterJobs` call gets a read timeout of the client
- **THEN** it raises `ClusterJobError` with the timeout as its cause

#### Scenario: A refusal after the create
- **WHEN** the API server refuses the read of the pods after the create
- **THEN** run-job exits 1 and the message names the Job

#### Scenario: An API server that does not answer
- **WHEN** the read of the CronJob fails with a connection error
- **THEN** run-job exits 1 with a message and creates no Job

### Requirement: A refused call shows the Status message of the API server
When the API server refuses a `ClusterJobs` call with a `Status` body, the error SHALL hold the status, the reason and the body `message`. An admission denial or a quota refusal then shows its cause.

#### Scenario: An admission denial
- **WHEN** the create of the Job gets HTTP 403 with a `Status` message
- **THEN** the error and the output of run-job hold `HTTP 403 Forbidden` and that message

### Requirement: The dry run lists the Kubernetes API calls
`devops k8s run-job --dry-run` SHALL list the Kubernetes API calls of a run in order, each with its context, and the Job body under the create. It SHALL make no request.

#### Scenario: The plan matches the run
- **WHEN** a run whose pod ends at once is compared with its dry run
- **THEN** the calls of the run equal the listed calls, in order
