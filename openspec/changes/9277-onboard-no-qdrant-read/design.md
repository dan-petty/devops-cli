# Design

## Decisions

- Remove row 15 from `ONBOARD_CHECK_ROWS` (option A of the issue). Row 15 cannot pass without the Qdrant key, and the key stays out of the Service by design (#6518). The alert `RagIngestBehind` already reports, by `repo`, a repository whose last successful ingest is late.
- Keep `rag_row` in `src/devops_cli/github/onboard/run.py`. `devops repos onboard` runs with the credentials of the person, so a person who holds the key still gets row 15. The nightly CronJob `repos-drift` already leaves row 15 out with `--only`.
- The test proves the absence of Qdrant calls with the Qdrant seam. The fixture `onboard_github` holds `FakeQdrantClient`, which the `qdrant` fixture installs with `install_qdrant_client`, and `resolve_qdrant_client` returns it. The fake records each call in `calls`. The acceptance criterion of the issue asks for a stub that patches `devops_cli.github.onboard.service_rows.resolve_qdrant_client`. `docs/TESTING.md` (Seams) says that a test patches the seam and never a string name of a `devops_cli` module, so the test reads the record of the fake of the seam instead. The proof is the same: a row that resolves the client and reads Qdrant leaves a call in the record. The test clears the record first, because the harness seeds the index with `seed_chunk`, which also records calls.
- The doc and the comment name the same rows as the constant. A grep proves it (AGENTS.md rule 4). A test that reads the text of a document would be a test of prose.

## Rejected alternatives

- Option B, read `devops_cli_rag_ingest_last_success_timestamp_seconds{repo="<repo>"}` from Prometheus in row 15 of the Service: rejected. It adds a Prometheus read path to an onboard row, and it does the work of the alert `RagIngestBehind` (`k8s/devops/monitoring/prometheus-rules-values.yaml`) a second time.
- Option C, give the Service the read-only Qdrant key: rejected. It reverses the decision of #6518, recorded at `src/devops_cli/k8s/cluster_secrets.py:775-777` ("The runner pod and the roadmap Service do not hold the key"). Open #4015 plans a key for collection `devops_research` only, which Qdrant still refuses on `devops_rag`, so it does not fix this defect either.
- Keep row 15 and log the `NOT_READABLE` result: rejected. The row still sends the refused requests, about 60 each day, so the access log stays noisy and can hide a 401 of another cause.
