# Design

## Decisions

- **Ask kubectl for the owners.** `--show-managed-fields` is the documented kubectl flag for this data. The push keeps its one read of each Secret.
- **Make the fake behave as kubectl.** `FakeCluster` returns `managedFields` only for an argv with the flag. A test of the restart after a removal then fails when the flag is missing.

## Rejected alternatives

- **Read the Secret through the Kubernetes Python client.** The push runs kubectl for each other step, with the context of the command. A second client would be a second way to read the same object.
