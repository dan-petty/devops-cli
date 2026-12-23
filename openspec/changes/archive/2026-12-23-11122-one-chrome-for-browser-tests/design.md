# Design: #11122

The browser lives as long as the test process, and the context lives as long as the test. The limit of the job and the limit of each test stay.

## Rejected alternatives

- **Increase the limit of the job.** Rejected: the job stays slow and grows to the new limit.
- **Split the job into shards.** Rejected: each shard repeats the checkout and the setup.
- **Run the tests in xdist workers.** Rejected: each worker loads the test modules again, and that takes most of the time that it saves. Chrome also does not start there, because its socket path below the `tmp_path` of a worker is too long.
