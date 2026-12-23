# Design: #11122

The target drops the option that stopped the workers, and Chrome gets a short `TMPDIR`. The limit of the job and the limit of each test stay.

## Rejected alternatives

- **Increase the limit of the job.** Rejected: the job stays slow and grows to the new limit.
- **Split the job into shards.** Rejected: each shard repeats the checkout and the setup, and one runner has idle cores.
- **Give pytest a short `--basetemp`.** Rejected: pytest empties that folder at the start, so two runs on one computer would break each other.
- **Share one Chrome between the tests of a worker.** Rejected: a test could then see the state of a different test, and the workers give sufficient time.
