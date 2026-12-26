# Design

## Context

The digest rule was made for entries that a version before #4065 wrote to a file. The file is gone (#11758), and `valkey-roadmap` holds no such entry.

## Decisions

### The ledger lets the job run and writes nothing when it reads

The probe round reads the present state of the repository first, and `failed` already sets the retry time and the gauge past the limit. So the change needs no new field.

### The log line follows the first retry time

`_count_failure` logged only when the count was equal to the limit. A count past a lowered limit is never equal to it. The line now also comes when the entry had no retry time before the failure, so each suspension has one line.

## Rejected alternatives

- **Set the retry time when the ledger reads the entry.** The job would wait for its class with no new failure, and a read would write to the store.

## Risks / Trade-offs

- **A stop or a network failure ends the probe round.** Such a round counts no failure, so the job runs again in the next round. A job past its retry time does the same.
