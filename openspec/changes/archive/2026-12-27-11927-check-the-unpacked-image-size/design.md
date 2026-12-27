# Design

## Decisions
- **Add the sizes of `docker history`.** It gives the unpacked size of each layer in both image stores. Its source in moby is the same in 29.4.2, 29.7.0, 29.8.0 and 29.10.2. `python:3.15-slim-trixie`, pulled by digest, shows the difference:

  | Docker | Image store | `docker image inspect` | Sum of `docker history` |
  | :--- | :--- | ---: | ---: |
  | 29.4.3 | classic | 123,380,334 | 123,380,334 |
  | 29.4.3 | containerd | 44,561,508 | 138,649,600 |
  | 29.10.2 | containerd | 183,200,743 | 138,649,600 |

  The containerd store counts disk blocks, and the classic store counts the bytes of the files.
- **Read the size after the first container.** `docker history` gives 0 for a layer that is not unpacked. A container of the image unpacks each layer.
- **Fail when Docker gives no size.** `pipefail` is on, so a `docker history` that fails ends the script. A sum of 0 fails too.
- **9400000000 bytes for the runner image.** Its unpacked layers have 8,555,888,640 bytes, about 7.2 GB of them in devtools 1.19.5. The owner approved the first limit about 10 percent over the measured size, 7.0 GB for 6.38 GB (#4361). The new limit keeps that margin. The owner can take another number. It is in `image-smoke.sh`, in `docs/CLUSTER.md` and in the spec `roadmap-implement-runner`.
- **3000000000 bytes stay for the MCP server image.** Its unpacked layers have 2,034,683,904 bytes.

## Rejected alternatives
- **Keep 7000000000 bytes.** The devtools image alone has 7.2 GB, so the check would fail in each run.
- **A limit for the packed size.** The unpacked layers fill the disk of a node. `docker image inspect` gives the packed size only with the containerd store and before Docker 29.8.0. GitHub updates the Docker of its runner with no change in this repository.
- **The size of `docker image ls`.** With the containerd store it counts the packed and the unpacked layers (`daemon/containerd/image_list.go` of moby 29.4.2, lines 275 and 338).
- **No limit.** The devtools image grew from 6.8 GB in 1.16.20 to 7.2 GB in 1.19.0, in 5 days. The limit makes such a growth visible.

## Risks
- **The devtools image can reach the new limit soon.** Its builds printed 4.7 GB on 22 November, 6.8 GB on 13 December and 7.2 GB on 27 December. These are the runs 45035249117, 49046787061 and 52082889214 of dan-petty/devtools. The limit leaves about 0.8 GB. That is about 11 days at the pace since 22 November, and about 28 days at the pace since 13 December.
- **An update over the limit still merges.** `Runner Image / Image` is no required check of `main`, and GitHub auto-merge waits only for the required checks (`docs/SDLC.md`). The next release then tags no runner image until a person raises the limit or the image gets smaller. The job of the update shows the size before that.
