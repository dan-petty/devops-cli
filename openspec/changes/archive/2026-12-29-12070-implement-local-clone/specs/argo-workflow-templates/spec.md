## ADDED Requirements

### Requirement: The implement agent works in a clone that the sandbox holds
The agent phase of a runner SHALL copy the clone of `prepare` to the data folder and SHALL run the agent in that copy. At each end of the run, it SHALL put the issue branch of the copy in the clone of `prepare` before it writes the outcome.

#### Scenario: A run that ends well
- **WHEN** the agent commits in the copy and the phase ends
- **THEN** the issue branch of the clone of `prepare` is the last commit of the copy, and `publish` opens the draft from it

#### Scenario: A stop signal ends the run
- **WHEN** a stop signal ends the run after a commit, and the step starts again
- **THEN** the new run starts from that commit

#### Scenario: Pending an agent after the release
- **WHEN** an agent reads the `agent` time of 5 devops-cli implement units after the release
- **THEN** the median is at most 589 s, or the owner decides about the RuntimeClass of the job
