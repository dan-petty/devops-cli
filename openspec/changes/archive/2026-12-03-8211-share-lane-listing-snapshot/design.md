# Design

## Decisions

- **One held snapshot for each repository in the process.** A module dict maps the casefolded repository name to a holder with a lock and the last snapshot. A guard lock protects the dict. The holder is made once for a name and is never removed, so the lock of a repository is stable.
- **`read` holds the repository lock from the load to the keep.** The held snapshot is the fit start of the next lane, so two lanes of one repository do not parse or write the same snapshot. Two repositories have two locks and do not wait for each other.
- **Held snapshot first, store second.** A held snapshot that is fit (schema key, age) is the start. When the process holds none, the read loads from its store, and holds the loaded snapshot when it is fit. A held snapshot that is not fit gives a full read, as a loaded one did.
- **`_keep` skips an equal snapshot.** The records of the held snapshot are the same objects as the records of the new one except for a changed record, so the comparison is fast. An equal snapshot is written to no file, and a lane file stays as it was; a store with a shared tier gets a `refresh` call, so the visibility check and the TTL renewal of each round stay (#6611). The first changed snapshot is held and saved through the store of the lane that read it.
- **`FileSnapshotStore.save` writes `TypeAdapter(ListingSnapshot).dump_json`.** The bytes are the same JSON as `model_dump_json`, and no `str` takes 4 bytes for each character.
- **`reset_held_listings()` drops the held snapshots.** A test that stands for a new process calls it. `tests/conftest.py` calls it around each test.

## Rejected alternatives

- **`MALLOC_ARENA_MAX=2`.** Rejected: the offline run still keeps 1,800 MiB.
- **`malloc_trim(0)` after each read.** Rejected: it hides the cause. Each lane still parses and writes the whole listing, and the poll takes 80 to 105 seconds.
- **A higher memory limit or a restart timer.** Rejected: a higher limit did not help (#4149), and a timer ends the rounds in flight as the kill does.
- **One shared store for all lanes.** Rejected: each lane file keeps its one writer (#4854), and a lane can be moved to its own Job with its own files.
