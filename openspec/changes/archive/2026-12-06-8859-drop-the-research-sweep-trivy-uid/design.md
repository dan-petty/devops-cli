# Design

## Decisions
- **Fix the cause for KSV-0020 and KSV-0021.** The check asks for an ID above 10000. The image needs no user 1000 at run time: `/app/.venv` and `/app/.cache/tiktoken` belong to root and any user reads them, and the pod writes only to `/tmp`, `/home/devops` and `/work`. Each of the three is an `emptyDir` volume, and `fsGroup: 10001` makes it writable for group 10001. `HOME` is `/home/devops` by `ENV`, so the missing passwd entry of user 10001 matters to no path: `devops repos clone` (git) and `devops research sweep` ran as user 10001 in the test below.
- **Keep the init container and the container on one user.** `/work/repos` that the init container writes is read by the container, so both use the one pod `securityContext`.
- **Renew KSV-0125 and do not fix it here.** The check trusts only cloud registries by default, and the image is `ghcr.io/dan-petty/devops-cli/service`. No change of this manifest moves the registry. A list of trusted registries in the Trivy config data would change the scan of every manifest, and it loosens a check, which needs the decision of the owner. The 3-day entry stays in the policy of `SECURITY.md` (A Finding with No Fix): 2026-12-10 plus 3 days, 9 days after the first date of 2026-12-04.

## Rejected alternatives
- **Change the image user to 10001 for every workload.** It would remove the entries of the 16 other manifests too, but it changes the owner of each file of the image and the admission policy `roadmap-service-jobs`, which requires user 1000 for the Jobs of the Service. It is a change of its own with its own risk, and the item says not to edit the other manifests.
- **Keep all 3 entries and renew them.** It fixes nothing, and it repeats the failure of the Static Analysis job every 3 days.
- **A test that reads the manifest.** `docs/TESTING.md` says a manifest change has a command as its proof, and no test of manifest values.
