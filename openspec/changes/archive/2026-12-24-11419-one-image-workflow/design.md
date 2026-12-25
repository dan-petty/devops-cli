# Design: #11419

## Decisions

### 1. The job moves as it is

The job keeps its name, its condition, its permissions, its time limits and its pins. GitHub takes the name of a check run from the `name` of the job, so the check run stays `DevContainer Image Scan`. The job has no `needs`. It starts together with the image jobs, and a failed job stops no other job.

One run of `Image` now uploads four SARIF categories. `image-rescan.yml` also uploads four categories in one run (`image-rescan.yml:34` and `:54`), and its newest four runs passed.

### 2. `DO_NOT_TRACK` stays at the top of the file

Each workflow of this repository that sets `DO_NOT_TRACK` sets it there. The two image jobs do not read it, because GitHub passes the `env` of a workflow to no reusable workflow. The reusable image workflow sets its own.

### 3. The job stays in this repository

The design of #7330 rejected "Local jobs in `image.yml`", because the pins of `docker/bake-action`, Trivy and `upload-sarif` stay in this repository. That breaks the owner decision of 2026-12-01. The sentence was about the jobs that build the images. #7330 left the scan job local in `image-scan-pr.yml`, as #7654 made it. The scan job builds no image, and it runs Trivy and `upload-sarif` through `.github/actions/image-scan`. The move adds no action pin: the workflows and actions hold 127 `uses:` lines before and after it.

## Rejected alternatives

- **Keep two workflows and the hook.** Two workflow files cannot share one list of paths, so the hook has to compare them. The gain of the second file was the filter, and `image.yml:12` has that filter now.
- **Move the job to a reusable workflow first.** None of the 21 workflows of `dan-petty/github-workflows` scans a published image. Its `image.yml` scans only the targets that it builds. Four other files here use `.github/actions/image-scan`: `devcontainer-image.yml`, `image-rescan.yml`, `publish.yml` and `release-image.yml`. A shared scan has to serve them too, so it is a change of its own.
- **Add a pull request trigger to `image-rescan.yml`.** Its matrix scans four published images (`image-rescan.yml:34`). It would need a second list of the 19 paths again.
