# Proposal: deploy-cloud sees the state of another worktree

## Why

Issue #11489. A person deploys an infra example from a topic worktree, and later from the main checkout of the same clone. The second `devops tf deploy-cloud --auto-approve` gives no warning, starts from an empty state and creates each resource again. Two linked worktrees have the same problem with each other.

## What Changes

- `src/devops_cli/core/repo.py`: `related_checkouts` also gives the other linked worktrees of the repository of the nearest checkout.
- `src/devops_cli/commands/tf.py`: the guard reads the state of the deploying checkout first, so a deploy with a state of its own reads no other checkout.
- The change is in one pull request with #11487, because both extend the same function.

## Capabilities

### Modified Capabilities

- `tf-deploy-cloud`: one ADDED requirement for the other linked worktrees.

## Impact

- A deploy from the main checkout or a worktree stops, or asks, while another worktree of the repository holds a state file for the provider. This is also true for a state with no resources, which `tofu destroy` leaves, until a person removes the worktree or the file is moved.
- A deploy from the checkout that holds the state runs as before.

## Feasibility

The premise was confirmed on 2026-12-25 with a fake `tofu` and synthetic states: with the state in a linked worktree, `--auto-approve` in the main checkout and in a second worktree starts `tofu init` and `tofu apply`. No real plan or apply ran.

## Existing Tool Considered

`git worktree list --porcelain` gives the same paths, but it starts a process, and the dry run of this command starts none. It also fails in a worktree whose git directory is gone.
