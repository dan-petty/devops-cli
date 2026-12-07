# Proposal: #8950

## Why
`k8s/README.md` (NetworkPolicy section) currently says that no check refuses a dual-type NetworkPolicy since #8041, which omits the live cluster admission control and fails to explain why Argo CD sync fails on `k8s/devops` policies that carry an egress rule with type `Ingress`.

## What Changes
- Update the NetworkPolicy section of `k8s/README.md` to name ValidatingAdmissionPolicy `networkpolicy-egress-alone` (`dan-petty/homelab#801`), note that Argo CD cannot sync a policy refused at admission (`Forbidden`), note that no repository check refuses dual-type policies pre-merge, and state that a reviewer still enforces the one-type rule (including policies with both types and no egress rule).

## Capabilities
- No behavioral or spec requirement change; documentation alignment only.

## Impact
- `k8s/README.md`

## Feasibility
Confirmed line 75 in `k8s/README.md` contains the stale sentence `No check refuses a policy whose types hold \`Ingress\` and \`Egress\` since #8041, so a reviewer holds the rule.`.

## Existing Tool Considered
Kubernetes ValidatingAdmissionPolicy (`networkpolicy-egress-alone`, GA since Kubernetes 1.30) already enforces the cluster check at admission; this change only updates documentation and adds no pre-merge check (`dan-petty/github-workflows#121`).
