# Design

## Which pods the second part reads

The alert `CPUThrottlingHigh` of the cluster reads the pod when no container has an increase of its periods in 5 minutes, and it must hold for 15 minutes. The fact reads the whole window at one time, so it also sees pods that live less than two scrapes. A container of such a pod has one sample and no increase, although it counts periods. The rule of the alert would read 4 pods that do not run under gVisor, and count the same work for the container and for the pod.

So the fact compares the pod with the value of the counters and not with their increase: the pod has more than 10 times the periods of all its containers. Under gVisor the counters stay at 1 to 4. Without gVisor the periods of the pod are about the sum of its containers. The pod must also have more than 100 periods, which is 10 seconds of CPU activity: a pod that ends before the first sample of its container has only a few.

## One row for each component

An agent pod is one run of one item, and its name holds the item. In 7 days the namespace `devops` had 1,108 pods with a container `agent`, and the median stage pod is throttled in 46 % of its periods. One row for each pod would fill the 15 bars and the 25 table rows of the page, and hide the containers. The first part has one row for each container name over all pods, so the second part does the same with the component label.

## Rejected alternatives

- **The name of each pod.** See above. It stays for a pod with no component label or with no series of its labels.
- **The label `container` with the name of the pod.** `or` drops a row of the second part whose labels are equal to a row of the first part, for example a component `api` beside a container `api`.
- **`group_left` on `kube_pod_labels` with no `topk`.** A pod whose labels change has two series, and the join then fails.
