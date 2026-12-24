# Spec Delta

## REMOVED Requirements

### Requirement: HTTPRoute hostnames are patched host fields
**Reason**: The requirement described `check_argocd_gate`, which had no caller outside its own test (#11313), and this change deletes it.
**Migration**: None.
