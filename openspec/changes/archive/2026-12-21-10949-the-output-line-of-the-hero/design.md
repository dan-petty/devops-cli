# Design: #10949

`step-start` puts the jump at the start of the animation. Each progress above 0 then gives the last frame, so a progress that ends a fraction before 1 has no effect. The delay grows by one step (10 to 11) to keep the time at which the line shows: 11 × 120 ms = 1.32 s. The animation keeps `both`, so the line is hidden during the delay and visible after the end.

The typed command (`steps(6)`) and the two cursors (`steps(1)` with a keyframe at 50% and no fill) end at the correct value in the same measurement. The new test reads the typed command and the cursor of the hero also.

## Rejected alternatives

- **A fade with no step function and a short time (the form of the concept: `fade 0.01s 1.3s both`).** Rejected: `0.01s` is not a multiple of `motion.duration.fast`, and the test of the stylesheet permits no literal time.
- **A rule in each site that sets `opacity: 1` on the line.** Rejected: the fault is in the layer, and each site would hold the same correction.
- **A keyframe at 99% in `phosphor-fade`.** Rejected: it changes a keyframe block for one user of it and hides the cause.
