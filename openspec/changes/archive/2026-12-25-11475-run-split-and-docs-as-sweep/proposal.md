# Send the user sweep from the split and docs templates

## Why

WorkflowTemplates `roadmap-split` and `roadmap-docs` send the ACL user `agent` of `valkey-roadmap`. That user holds only read selectors. The jobs of the two templates write two kinds of keys (#11475):

- Each listing of the issues of a repository writes the item read model (`write_listing_read_model`, `src/devops_cli/roadmap/stores/item_read_model.py`).
- Each write of a field or a mark of an issue takes the record lock first (`_record_write_lock`, `src/devops_cli/roadmap/stores/github_store.py`).

The store refuses each of these writes with `NOPERM`. A refused read model gives one warning. A refused record lock stops the run. On 2026-12-20, two pods of the weekly docs audit stopped for this reason, at least one of them at the priority of the issue that it had just filed.

## What Changes

- WorkflowTemplates `roadmap-split` and `roadmap-docs` send the user `sweep` and read key `sweep` of Secret `devops/valkey-roadmap-auth`, as `roadmap-resolve` does. `roadmap-docs` runs `docs-audit` and `pages-health`.
- WorkflowTemplates `outcome-fit`, `project-review`, `grade-check` and `roadmap-usage-errors` keep the user `agent`. Their jobs write no key of the store in the committed configuration (`design.md`).
- The kube-linter check `roadmap-state-user` of `.kube-linter.yaml` fails for a WorkflowTemplate whose job writes an item as a user that may not write it, and for a user with the password of another user.
- `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` does not change, so no Secret push is necessary.

The change alters manifests, so it has a spec delta. It fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-split-schedule`: the state user of `roadmap-split` is `sweep`.
- `roadmap-maintenance-pause`: each scheduled template names its user by what its job writes.

## Impact

- The pods of the two templates may write the keys of `sweep`. They hold the App key and the `sweep` password of the cache Valkey already.
- #9700 narrows the users `agent`, `router` and `sweep`. It keeps the coordination keys of `sweep`, and it can take `roadmap-split`, `roadmap-docs` and `roadmap-resolve` from its list of the templates of `agent`.

## Feasibility

- **The rights:** in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` (`src/devops_cli/k8s/cluster_secrets.py`), each key pattern of `agent` starts with `%R~`. `sweep` holds `~roadmap:v1:lock:record:*`, `~roadmap:v1:item:*`, `~roadmap:v1:items:*` and `%R~roadmap:pause`. The recorded replies of a real server show the lock, the read model and the pause read (`tests/valkey/test_roadmap_state_acl_contract.py`).
- **The refusals:** on 2026-12-25, `devops prometheus query 'sum by (cmd) (increase(redis_commands_rejected_calls_total[24h])) > 0'` gave 766 `hset`, 766 `expire`, 36 `sadd` and 36 `rename`. In Loki, `roadmap-split` was the only client with refusals in these 24 hours.
- **The lost lock:** `devops k8s logs --query '{namespace="devops"} |= "Could not audit docs"' --since 168h` gives two lines with `User agent has no permissions to run the 'set' command`.

## Existing Tool Considered

The change builds no tool. The ACL of Valkey gives the rights, and kube-linter runs the check in the hook that already lints `k8s/devops`.
