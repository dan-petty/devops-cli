# Design

## Decisions

### The version is a number on the chunker, and each point holds it

A pod has no cache file, so the version must be in the payload of the points, where `_read_stored_files` reads the hash. The payload keeps `file_hash` as the plain content hash and gets one more key. The cache file holds `<hash>:<version>` for each file. `is_current_state` reads both, and a value with no version counts as version 0.

### A later version is current for an earlier release

A workstation and a pod can write to one collection with different releases. The version is a number that only goes up, and a file is current when its stored version is equal or later. So an earlier release skips the files of a later one. A release from before the version compares `file_hash`, which did not change, and skips them too. Only the release with the newest chunker embeds an unchanged file again, and only once.

### Store first, then delete by exclusion

`_delete_replaced_points` runs after the upsert that completes a file. It deletes the points of the file whose id is not in the new set. The id of a chunk comes from its project, path and lines, so an old and a new chunk of the same lines have one id, and the upsert replaced the old one. A run that stops between the two writes leaves points of two versions. `_read_stored_files` reads such a file as incomplete, and the next run embeds it again.

### The fixed sample is a test with a literal digest for each file

`tests/ai/rag/test_chunker_version.py` holds one text for each path of the chunker and compares the digest of its chunks. One digest for each text names the path that changed. The test reads the MIME table of the standard library, so the files of a host do not change the result.

## Rejected alternatives

- **Put the version into `file_hash`.** An earlier release compares `file_hash` with the plain content hash, so it would embed each file of a newer release again, and the newer one would embed it back at its next run.
- **Use the digest of the sample as the version.** Two digests have no order, so a release cannot see which chunks are newer, and two releases would index the same collection back and forth.
- **Run once with `force`.** `_prepare_force_projects` deletes the points of the project first, and a stopped run starts again from the first file.
- **Embed only the chunks whose text changed.** The chunks of `dan-petty/devops-cli` at 437861433 differ from the stored ones in fewer than 200 of 178,991 points, so most of the first pass embeds the same text again. A skip for them needs a read of each stored chunk and a payload write for each point. It is a separate optimization (#11693), and this change stays correct without it.
