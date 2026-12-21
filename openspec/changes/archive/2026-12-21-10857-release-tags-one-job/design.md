# Design

## Decisions
One job moves every image tag and then publishes the release, after the image jobs end. A failed image job uploads no artifact, so its image gets no tag, and the release is still published. The digests go from the matrix calls to the job as artifacts, because the outputs of a matrix job keep only the value of one leg.

## Rejected alternatives
- `minimumReleaseAge` on the homelab group: GHCR gives Renovate no release timestamp, so the image pins cannot wait.
- Publish the release after the `Attest & Tag` jobs: the image tags still move some minutes apart from each other.
- Make `make k8s-parity` accept a split: the pins must name one release, and the split is the fault.
