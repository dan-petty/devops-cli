# Design

## Decisions

- **Set `MALLOC_ARENA_MAX=2` in the `env` of container `service`.** One value, no code. The cause is 128 arenas that each keep free chunks of their own peak. With 2 arenas, the lanes share the free chunks, and a new peak of one lane uses the free memory of the others.
- **Keep the measurements in the comment above the value.** The comment names the arena count (128), the growth of the free memory (623 MiB in 3 hours) and of the bytes in use (45 MiB), and links #8579 and #8211.
- **Keep the memory limit and request.** An OOM kill is no reason to tune the limit down in the same change. The comment above `resources` keeps the rule: tune down only after a quiet period with no OOM kill.
- **Update the flat-check reference once.** The comment above `resources`, `docs/CLUSTER.md` and the spec name #8579 in place of #4125. #8480 is the parent of this reference update, and no other change touches the same comment.
- **No test of the value.** `docs/TESTING.md` forbids a test that asserts a manifest value. The proof is `uv run devops k8s validate` for the form, and a live read after the rollout (task 2.1 and the pending steps of the tasks).

## Why earlier changes rejected this value

#4116 measured a scratch run of 21 threads and kept the resident set flat with no setting. #8211 measured an offline run of 17 lanes that still kept 1,800 MiB with `MALLOC_ARENA_MAX=2`. In that run, each lane parsed the whole listing, so the bytes in use were high (26 MiB in use of 1,955 MiB kept, and large buffers). #8211 then removed that allocation: the lanes of a repository share one parsed snapshot. In the live pod of v0.285.5 after #8211, the bytes in use stay near 330 MiB and the free memory of the arenas grows. So the reason of the old rejection no longer holds, and the setting now targets the remaining cause.

## Rejected alternatives

- **jemalloc through `LD_PRELOAD`.** It adds a package and an image change, and the admission policy of the Service guards `LD_PRELOAD` for the runner Jobs. It is the next step if the working set still grows.
- **A fixed `MALLOC_MMAP_THRESHOLD_`.** It returns large buffers to the kernel when freed, but the free memory here sits between live small chunks. It is the second step if the cap fails.
- **Fewer lane threads.** It changes the lane design of the Service. It is a larger change and no part of this item.
- **A restart timer or a lower limit.** They hide the growth and add loss of runs.
