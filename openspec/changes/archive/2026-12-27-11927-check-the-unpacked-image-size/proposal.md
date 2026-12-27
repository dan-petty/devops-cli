# Proposal: #11927

## Why
The smoke test of the runner image and of the MCP server image compares the size of `docker image inspect` with a limit (#11927). The limits count unpacked bytes (#4361). What `docker image inspect` counts depends on the image store and on the version of Docker:

| Image store | Docker | Size of `docker image inspect` |
| :--- | :--- | :--- |
| classic | each version | the unpacked layers |
| containerd | 29.4.2 to 29.7.0 | the packed layers |
| containerd | 29.8.0 and later | the packed and the unpacked layers |

The hosted runner has Docker 29.4.2 with the containerd store. There the check reads 2.84 GB for a runner image that has 8.56 GB unpacked. The image can grow to more than twice its size and still pass the limit of 7 GB. When GitHub moves its runner to Docker 29.8.0 or later, the check reads about 11.4 GB. The `Verify` job of the runner image then fails in each release, and the release tags no runner image.

## What Changes
- `.github/scripts/image-smoke.sh` adds the sizes that `docker history` gives for the layers, with one function for both images. It prints the size and the limit. It also fails when Docker gives no size.
- The limit of the runner image goes from 7000000000 to 9400000000 bytes, because the devtools image under it already has 7.2 GB. The limit of the MCP server image stays at 3000000000 bytes.
- `docs/CLUSTER.md` names the unpacked layers, the new limit and the sizes with devtools 1.19.5.
- A test runs the script with a program in place of `docker`.

## Capabilities
- `ci-image-smoke`: one ADDED requirement, "The size check adds the unpacked layers".
- `roadmap-implement-runner`: one MODIFIED requirement, with the new limit.
- `mcp-server-image`: one MODIFIED requirement, with the same limit for the unpacked layers.

## Impact
The images do not change. The check runs in the job `Runner Image` of `image.yml` and in the `Verify` jobs of the release, as before. It fails when the runner image grows by about 10 percent. The change deletes the two checks that read the size of `docker image inspect`. It fits one pull request.

## Feasibility

**Premise verdict:** holds

- `daemon/containerd/image_inspect.go` of moby is the same in 29.4.2 and 29.7.0, and gives the size of the packed content. In 29.8.0 it gives the packed and the unpacked size, and the release notes of 29.8.0 name this change.
- The log of the job `Runner Image / Image` in run 52116679441 shows Docker 29.4.2 with the driver `io.containerd.snapshotter.v1`.
- The manifests in the registry give the packed sizes of release 0.443.0. The runner image has 2,838,295,373 bytes, and the MCP server image has 577,739,323 bytes.
- `docker history` gave the unpacked size with Docker 29.4.3 and 29.10.2 in both image stores. Docker pulled two of the images by digest, and built and loaded the third. `design.md` has numbers.
- The whole script ran with Docker 29.4.3 in both stores, and with 29.10.2 in the containerd store. A small image stood in for the MCP server image.
- The new check ran on both real images in the job `Runner Image / Image` of run 52127434516, with Docker 29.4.2 and the containerd store. It printed 8,555,888,640 bytes for the runner image and 2,034,683,904 bytes for the MCP server image.
- Not run: the check in the `Verify` jobs of a release, which pull each image by digest. The first release after the merge runs it (`tasks.md`).

## Existing Tool Considered
`docker history` of the Docker CLI gives the size of each unpacked layer. The build of dan-petty/devtools measures its image with the same command. The change adds no tool.
