## RENAMED Requirements

- FROM: `### Requirement: Informer streams typed pod models directly`
- TO: `### Requirement: The pod watch streams typed pod events`

## MODIFIED Requirements

### Requirement: The pod watch streams typed pod events
`KubernetesService.watch_pods` SHALL invoke the Kubernetes Watch stream with direct function references to `list_namespaced_pod` or `list_pod_for_all_namespaces`, without lambda wrappers. It SHALL yield one `K8sEvent` for each ADDED, MODIFIED or DELETED event, with the status that `PodInfo.from_pod` gives, and it SHALL NOT yield a BOOKMARK event. It SHALL send `allow_watch_bookmarks=True`, and it SHALL send `timeout_seconds` only when the caller gives a value.

#### Scenario: Namespaced pod watch yields typed V1Pod
- **WHEN** the watch reads a namespace in which a pod is added, modified and deleted
- **THEN** the watch yields three events with the pod name, the namespace and the status that `PodInfo.from_pod` gives

#### Scenario: All-namespace pod watch yields typed V1Pod
- **WHEN** `devops k8s pods --watch -A` opens the watch
- **THEN** the call of `list_pod_for_all_namespaces` has `allow_watch_bookmarks=True` and no `timeout_seconds` key

## ADDED Requirements

### Requirement: The pod watch resumes through the client's Watch loop
The pod watch SHALL continue from the last resourceVersion when the server ends a stream, through the `Watch` loop of the Kubernetes client, until the caller closes it. A second 410 Gone in a row SHALL end the watch with a `KubernetesContextError`.

#### Scenario: Reconnection passes last seen resource version
- **WHEN** a stream gives an ADDED event with resourceVersion `7` and the server ends the stream
- **THEN** the next request sends `resource_version="7"`

#### Scenario: A bookmark gives the version of the next request
- **WHEN** a stream gives an ADDED event with resourceVersion `7` and then a BOOKMARK event with resourceVersion `9`, and the server ends the stream
- **THEN** the watch yields no BOOKMARK event, and the next request sends `resource_version="9"`

#### Scenario: A second 410 in a row
- **WHEN** a watch that has read resourceVersion `7` gets a 410 Gone, retries with `resource_version="7"` and gets a second 410 Gone
- **THEN** the watch raises a `KubernetesContextError` after one retry with the same resourceVersion

## REMOVED Requirements

### Requirement: Informer relists on expired watch bookmarks
**Reason**: No command started the relist thread of the informer. `Watch` retries one time after a 410 Gone, and a second 410 ends the watch.
**Migration**: None. The pod watch has the requirement "The pod watch resumes through the client's Watch loop".

### Requirement: Informer reconnect loop applies exponential backoff
**Reason**: No command started the reconnect thread of the informer. `Watch` resumes from the last resourceVersion and does not wait between requests.
**Migration**: None. The pod watch has the requirement "The pod watch resumes through the client's Watch loop".
