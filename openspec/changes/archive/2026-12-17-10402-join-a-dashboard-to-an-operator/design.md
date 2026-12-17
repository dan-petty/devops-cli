# Design

## Decisions

- The table names the catalog service. This holds for each operator, and the catalog needs no knowledge of the objects that an operator makes.
- The field is allowed only when no render holds the workload, so the render stays the one source for each other workload.
- The service must hold a workload in the namespace of the table.

## Rejected alternatives

- Read the `Seaweed` object and derive the names of its workloads: the catalog would copy the naming rules of each operator.
- Accept each unknown workload of a namespace with one service: a wrong workload name would pass without a word.
