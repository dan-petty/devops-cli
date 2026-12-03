# Proposal: #8211

## Why

The kernel kills the container `service` of the roadmap Service at its 3Gi limit each 1.5 to 3.5 hours (7 kills in the 24 hours to 2026-12-03 12:40Z). Each kill ends the rounds in flight with no result line, so the job grades hide the loss.

Each of the 17 lanes of a repository has its own `IncrementalListing`. In each round that reads every issue, a lane loads the whole snapshot (`ListingSnapshot.model_validate_json`) and writes the whole snapshot again (`model_dump_json().encode()`). A lane is a thread that lives as long as the process. glibc keeps the freed memory of each parse in the malloc arena of that thread, about 115 MiB for each lane. The memory is anonymous memory of the process, and it stays. The next poll then passes the limit. A higher limit did not help before (#4149).

Measured outside the cluster with a recorded snapshot of devops-cli (43,039,170 bytes, 8,147 records): 17 lanes at the same time peak at 2,847 MiB and keep 1,955 MiB with 26 MiB in use. `MALLOC_ARENA_MAX=2` alone keeps 1,800 MiB.

## What Changes

- `src/devops_cli/roadmap/stores/listing_snapshot.py` holds the last snapshot that a listing of the process loaded or kept, by the casefolded name of the repository (the `key` of `RepoRef`), with one lock for each repository. `IncrementalListing.read` holds that lock for the load, the merge and the keep. It starts from the held snapshot when it is fit, and it loads from its store only when the process holds none. A read with `full` reads the whole listing, as before.
- `_keep` writes nothing when the new snapshot equals the held one. Else it holds the new snapshot and saves it through the store of the lane, so each lane file keeps its one writer.
- `FileSnapshotStore.save` writes the bytes of the serializer (`TypeAdapter(ListingSnapshot).dump_json`) and makes no `str` of the JSON.
- The module text of `listing_snapshot.py`, the text of `service_jobs` and `service_job`, `docs/CLUSTER.md`, `docs/roadmap/intake.md` and the comment of `k8s/devops/roadmap-service/deployment.yaml` no longer say that each lane reads through a snapshot of its own.
- The change adds no restart timer, no cap and no malloc setting, and it keeps the memory limit.

The change alters how the Service reads the listing (the observable read and write of the snapshot files), so it has a spec delta.

## Capabilities

- `roadmap-intake-listing`: MODIFIED requirement "The Service reads through the snapshot"; ADDED requirement "The lanes of a process share one parsed snapshot".

## Impact

- The Service parses the snapshot of a repository once for the process, not once for each lane and round. A poll of 17 lanes takes about 1 second in place of 80 to 105 seconds in the offline run.
- An unchanged read writes no file. A lane file can be older than the snapshot that the process holds. A new process starts from the newest copy of the local file and the shared tier, as before.
- The lanes of one repository read one after the other while one of them reads the listing. Repositories do not wait for each other.
- The shared tier sees a save only for a changed listing. The check of the visibility of a repository at a save (`TieredSnapshotStore`) then runs at the load of the process and at each save, so a quiet repository gets it at its daily full read at the latest (the load of each round gave it before).

## Feasibility

The premise holds on `origin/main` at `bf4f26b5b` (the files are as in v0.272.0):

- `src/devops_cli/roadmap/run.py` `service_jobs` gives each lane `intake_listing` or `lane_listing`, and `service_job` makes a new store for each round.
- `IncrementalListing.read` loads the snapshot, reads the changes and keeps a new snapshot in each call; `_keep` always saves.
- `TieredSnapshotStore.load` loads the local file first, and `FileSnapshotStore.load` parses the whole file.
- `FileSnapshotStore.save` writes `snapshot.model_dump_json().encode()`.
- No open pull request and no other branch holds #8211.

## Existing Tool Considered

The serializer of pydantic (`TypeAdapter.dump_json`) writes the JSON bytes with no `str`. The shared copy is a dict and a lock of the standard library. `MALLOC_ARENA_MAX` and `malloc_trim` were measured and rejected (see the design). The records are frozen, and the lanes share record objects already through `ValkeySnapshotStore`, so no copy or new cache library is needed.
