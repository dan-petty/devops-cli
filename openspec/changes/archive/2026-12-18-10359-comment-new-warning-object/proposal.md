# Proposal: #10359

## Why
The incident job keeps one open ticket for each warning alert class key and writes no comment while the ticket is open. A new object under the same key, such as a second failed Job, gives no signal at all. On 2026-12-16 ticket #10252 named one Job while Alertmanager held more `KubeJobFailed` alerts in the same namespace.

## What Changes
Add `job_name` to the allowlisted alert labels. For an open warning ticket, write one event comment for each object of the class that the ticket body does not name. The facts of the comment are the class key and the object, so the shared writer drops a repeat, also in a new episode.

## Capabilities
New capability: `incident-warning-objects`.

## Impact
An open warning ticket gets one comment for each new object. A burst of N new objects writes N comments once.

## Feasibility
`allowlisted_alert_labels` drops `job_name` today. `_newest_signal_of_each_class` keeps one signal for each class key, so the other objects are lost.

## Existing Tool Considered
None. The change extends the incident job and the comment writer that the project already has.
