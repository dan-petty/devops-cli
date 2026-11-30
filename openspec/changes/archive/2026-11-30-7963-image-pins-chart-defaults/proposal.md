# Proposal: #7963

## Why

`devops k8s image-pins` requires a digest on each image of each chart render (#6067), also on the images that a chart chooses itself. To pass, an environment must set each chart default in its values, and a chart upgrade then keeps the old image until a second change moves it.

## What Changes

- A chart image whose tag no value file of its source names passes with no digest, and the command names it.
- A path source, and a chart source whose value file names the tag, still need a digest.

## Capabilities

- `k8s-image-pins`: the digest requirement has the chart-default exception.

## Impact

The chart version, not a digest, fixes a chart default image: a registry that moves its tag changes the image. Owner decision (2026-11-30): pin only the images that the environment names itself.

## Feasibility

On dan-petty/homelab at 91afbd0 or later, the check of this change refuses 13 images in place of 51. Each of the 13 is in a manifest or in a value that names its tag.

## Existing Tool Considered

`helm template` and the existing check. Renovate pins the digests that values name. No new dependency.
