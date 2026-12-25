# Design: #11572

## Decisions

### The scan asks each in-service host, and only a host of the run must answer

A task can run on another host with `delegate_to`, such as the drain of a node on the first k3s server. In a runner pod, `known_hosts` starts empty, so the scan must still try that host.

## Rejected alternatives

- **Scan only the hosts of the limit.** A delegated task then fails in each runner pod, because its host has no key.
- **Read the targets of `delegate_to` from the roles and scan them too.** The value is often a template, such as `{{ groups['k3s_server'][0] }}`, which only a run of Ansible can resolve.
- **An option that names the hosts to leave out.** Each caller must then know which node its workstation is.
