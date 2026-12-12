# Tasks

## 1. Check data

- [x] 1.1 Add the root file `trivy.yaml` with `rego.data` set to `.trivy/data`, and `.trivy/data/ksv0125.yaml` with `ksv0125.trusted_registries` set to `ghcr.io`
  - Verification: `$ uv run devops scan report -s trivy-config --format json`
- [x] 1.2 Delete the 3 KSV-0125 entries of `.trivyignore.yaml` for the `ghcr.io` images, and keep the entry of the `docker.io` image of nginx and the KSV-0048, KSV-0020 and KSV-0021 entries
  - Verification: `$ git grep -n -A4 'id: KSV-0125' -- .trivyignore.yaml`
- [x] 1.3 Check that an image from `docker.io` still gets KSV-0125: run `trivy config` from the root on a control pod with an image from `docker.io`, and on a control pod with an image from `ghcr.io`
  - Verification: the `docker.io` pod gets 1 KSV-0125 finding, and the `ghcr.io` pod gets 0

## 2. Documents

- [x] 2.1 Name the check data in `SECURITY.md`, say that the owner approves each new value, and give the limit of KSV-0125: it compares only the host by suffix, so an image of each owner on `ghcr.io` and a lookalike host such as `notghcr.io` pass
  - Verification: `$ uv run devops docs check`
