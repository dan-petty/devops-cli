# Change: Call `python-dist.yml` for release assets in `publish.yml`

## Why
The `assets` job of `.github/workflows/publish.yml` ran `astral-sh/setup-uv` and built/uploaded release packages without SLSA build provenance attestations. `dan-petty/github-workflows` `v0.20.2` now ships reusable workflow `.github/workflows/python-dist.yml`, which builds in the devtools image, attests the wheel and sdist, uploads `SHA256SUMS.txt`, and publishes the release.

## What Changes
- Replace the `assets` job body in `.github/workflows/publish.yml` with a commit-pinned call to `dan-petty/github-workflows/.github/workflows/python-dist.yml@193f3911e06de1f29be1c9846895123689cedbef # v0.20.2`, granting `contents: write`, `id-token: write`, and `attestations: write`, and passing `ref`, `tag`, `publish: true`, and `python-version: "3.15"`.
- Update the `Publish / Upload Release Assets` row in `RELEASE_CYCLE.md` to document `python-dist.yml`, attestation, and `gh attestation verify`.

## Impact
- Affected specs: `release-publication`
- Affected files: `.github/workflows/publish.yml`, `RELEASE_CYCLE.md`
