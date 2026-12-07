# Design

## Decisions
- Replace the stale sentence in `k8s/README.md` (NetworkPolicy section) with concise ASD-STE100 statements covering the cluster ValidatingAdmissionPolicy `networkpolicy-egress-alone` (`dan-petty/homelab#801`), pre-merge check absence, reviewer enforcement of the one-type rule (including dual-type policies without egress rules), and how the API server computes `policyTypes`.

## Rejected alternatives
- Adding a repository pre-merge kube-linter CEL check or pre-commit hook: previously rejected and removed (`dan-petty/github-workflows#121`, `dan-petty/github-workflows#69`) because the admission policy already guards the runtime controller issue in the cluster.
