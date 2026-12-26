# Proposal: #11637

## Why

A test of `tests/core/test_process.py` failed in CI for a pull request that changes documents only. A second thread sends one signal to the main thread, which waits for a child in `poll`. CPython runs the handler between two bytecodes or when a system call ends early. A signal that comes after the last check of the interpreter and before the start of `poll` does neither, so its handler waited for the whole limit of 60 seconds.

## What Changes

- `signals_to_main_thread` in `tests/support` sends the signals of a test, each one time and after its condition. Up to the end of the block, it also sends `SIGURG` to the main thread at each poll interval. That signal has an empty handler and only ends a system call early.
- The five places of `tests/core/test_process.py` that sent a signal with `signal.pthread_kill` use it.

Only tests change, so no spec changes.

## Impact

- `tests/support/main_thread_signals.py`, `tests/core/test_main_thread_signals.py`, `tests/core/test_process.py`.
- The same gap is in each Python process that gets one signal, also in a pod that gets SIGTERM. It is some microseconds long for each signal, and the product code does not change.

## Feasibility

**Premise verdict:** holds

- On Python 3.15, a thread sent `SIGUSR1` at the moment when the main thread called `poll(100)`. For 14 of 900 signals, the handler ran only at the end of `poll`.
- The failed test took 60.58 seconds: the limit of 60 seconds and the 0.5 seconds that its child works after an interrupt.

## Existing Tool Considered

`signal.set_wakeup_fd` of the standard library writes a byte for each signal, and `tests/telemetry/test_sigterm_export.py` reads that byte in its own child. `subprocess` waits on no such descriptor, so it does not help here. pytest and pytest-timeout send no second signal. The helper has 20 lines and needs no dependency.
