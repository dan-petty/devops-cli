---
status: accepted
date: 2026-12-04
decision-makers: [owner]
issue: 8537
tracker: 4893
supersedes: ["0027", "0040"]
amended-by: ["0063"]
kind: tool
body-hash: b070ac7589ac4e0825e8e136ffa47631ccba30eec68d0a40b925d03172b795b9
---

# Self-hosted Renovate updates each pin in its manifest

## Context and Problem Statement

Two records of the version updates no longer agree with the system or the owner. ADR 0027 runs Renovate as a plain CronJob of `k8s/devops` and rejects the Renovate Helm chart, but #6938 moved Renovate out of the product, and dan-petty/homelab runs it from the upstream chart (ADR 0032, section 8). ADR 0040 lets Argo CD Image Updater write the digest of each devops-cli image into Application `devops`, outside git, and says that only the owner can change that setting. On 2026-12-04 the owner changed it: Renovate pins the tag and the digest of each devops-cli image in git, and the write-back of Image Updater retires. This record writes again the rules of the two records that stay in force.

## Decision Drivers

- Git is the one source of truth of what the cluster runs (owner, 2026-12-04).
- A version or a digest lives only in the manifest of its package manager, and Renovate updates it (owner, 2026-11-19).
- The manifests and the images of one devops-cli release deploy together (#4036).
- Each pin gets its updates with no person step, and a security fix comes at once (owner, 2026-11-11).
- The updater holds no key of the Service and reaches no internal service.
- A license exception stays as narrow as the need.

## Considered Options

- **Self-hosted Renovate**: chosen.
- **Argo CD Image Updater for devops-cli**: rejected, because git holds each digest.
- **Mend Renovate**: rejected, because it is hosted or not OSI-licensed.
- **renovate-operator**: rejected, because it adds a controller.
- **Dependabot**: rejected, because it cannot read several pins.
- **A pull request for each pin**: rejected, because the pins skew (#4036).

## Decision Outcome

Chosen option: "Self-hosted Renovate", because it reads each pin class in git, and it runs from the unmodified upstream image and chart.

- Renovate is the only updater of the dependency versions and digests in git. Each one lives in the manifest of its package manager. A built-in manager updates it, or a custom regex manager that reads a value of a manifest, never of code.
- Renovate pins the tag and the digest of each devops-cli image (`pinDigests`) in the manifest that deploys it, such as the `kustomize.images` of the Application that deploys the product base. The product base names these images with the placeholder tag `set-by-environment` and no digest (#7893). No controller writes the reference of a devops-cli image outside git. The images of other Service repositories are outside this record.
- One Renovate group of the environment repository moves all pins of one devops-cli release in one pull request: the source of Application `devops`, the product ref of Application `prometheus`, the dashboards ref and the image pins.
- Each repository extends the shared preset of dan-petty/infra (`github>dan-petty/infra//renovate/base`). An update merges itself after its checks pass, unless a rule holds it for an approval in the Dependency Dashboard. A security fix, a major one too, merges after the required checks of ruleset `main` pass. No minimum release age applies.
- Renovate is AGPL-3.0-only. The project runs the unmodified upstream image and chart as an accepted exception to the open-tools rule of `CONTRIBUTING.md`. Nobody receives a copy, and no outside user reaches it over a network. A fork, a patch or a derived image needs a new decision.
- The App `dan-petty-renovate` has its own request budget. Only the token init container reads its private key. Renovate reads a one-hour installation token from a memory volume, and deletes the file before it processes a repository (#6020).
- The pod runs under Pod Security `restricted` with a read-only root. Its NetworkPolicy allows DNS, the OTel collector and public TCP 443 only.
- Renovate runs a repository command only when an anchored regex of `allowedCommands` allows it, and never in a shell.
- The environment repository holds the instance: the chart version, the values, the image digests and the schedule.

### Consequences

- Good, because git shows the digest of each devops-cli image that the cluster runs, and a revert rolls an image back.
- Good, because Renovate reads each pin class, and the updates merge with no person step.
- Bad, because a new digest of a release tag deploys only after a Renovate run and its pull request, later than the two-minute poll of Image Updater.
- Bad, because the project runs an AGPL-3.0-only image and chart, and each patch idea needs an owner decision.
- Bad, because the installation token stays in the memory of the Renovate process for its one hour of life (#6020).

### Confirmation

- The shared lint of the workflow library validates `.github/renovate.json` with `renovate-config-validator` in strict mode (`.github/workflows/ci.yml`, #6090).
- The conftest policy `policy/pins.rego` of dan-petty/homelab (`make k8s-parity`) fails when the pins of devops-cli name different releases.
- `devops argo cd applications get devops` exits 1 when a digest of Application `devops` is not the digest that its tag names.
- The Dependency Dashboard (#6030) shows the updates that wait.

## Leaving the Tool

Interface: `.github/renovate.json` and the shared preset. Each pin is a field of a standard manifest, such as a Dockerfile, an Argo CD Application or Helm values.

Revisit when: Renovate cannot read a pin class of a manifest, the license exception must grow, or the updates of a week need a person step.

Exit cost: the Renovate config of each repository and the instance. The pins stay in their manifests, so another updater reads the same files.

## More Information

- `docs/CLUSTER.md`, section "Renovate". [ADR 0032](0032-infrastructure-templates-live-in-four-homes.md), section 8: the chart exception.
- [ADR 0027](0027-dependency-updates-come-from-self-hosted-renovate.md) and [ADR 0040](0040-renovate-pins-product-refs-to-release-tags.md): the first decisions.
- #4893 (tracker), #6938 (the move), #6031 and #6547 (the merge rules), #6020 (the token file), dan-petty/homelab#371 (the release group).

## Status History

- 2026-12-07: Supersedes ADR 0027 (#8537).
- 2026-12-07: Supersedes ADR 0040 (#8537).
- 2026-12-08: Amended by ADR 0063, section 1.
