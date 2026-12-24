# Name the full request window

## Why

A sweep waited in silence for a full shared GitHub request window until its deadline of 600 seconds (#11266). The log held only the start line and the stop signal, so nobody could see which window was full. The near-cap skip of the sweep read only the window of all requests, so a low-priority row such as `redeliver` ran while the window of the content requests was full.

## What Changes

- A GitHub request that waited 10 seconds for a shared window writes one warning line. It names the full window, the installation, the row, the time that it waited and the time until the window has room.
- `RequestWindows.remaining_ratio` gives the free part of the fuller one of the two hourly windows, and the sweep reads it for its near-cap skip.

## Capabilities

### Modified Capabilities

- `roadmap-state/coordination`: a long wait names the full window.
- `roadmap-sweep`: the near-cap skip reads both hourly windows.

## Impact

Near a full window most requests wait for 1 or 2 seconds. A line for each of them would be thousands of lines in an hour, so the line comes after 10 seconds. The pauses that stopped the sweeps were 80 to 157 seconds long.

The issue also asked for a limit of 60 seconds for the waits of one row. This change does not add it. Three reviews of its plan (#11272) found defects in it. The last one showed that the limit can stop `_report` of the row `implement` between two writes. The stop of the ended Job is then lost, and the next sweep creates a second Job for the item. The number of requests filled the windows. Two other changes correct that at the source: #11242 the redeliveries, and #11348 the full listing of each intake pod.

## Existing Tool Considered

`limits` (MIT) already gives the statistics of each window, and the change reads them. No open tool names the full window in the log of the caller.
