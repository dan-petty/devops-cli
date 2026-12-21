# Proposal: #10949

## Why
The output line of the hero prompt (`.phosphor-hero__output`) stays hidden in Chromium for a reader who allows motion (#10949). The rule of `phosphor.css` shows the line with `steps(1)`, whose jump is at the end of the animation. Chromium ends the animation at progress 0.9999999999999991, so the jump does not occur and the line keeps `opacity: 0`. A reader who asks for reduced motion sees the line.

## What Changes
- `src/devops_cli/design/css/phosphor.css`: the animation of `.phosphor-hero__output` uses `step-start`, and its delay is 11 steps of `motion.duration.fast`. The line shows 1.32 s after the page loads, the same time as before.
- `tests/design/test_phosphor.py`: one new browser test of the hero prompt after the intro.

## Capabilities
- Modified: `design-tokens`.

## Impact
Each page that holds the hero prompt of the phosphor layer shows the output line in Chromium. A site that holds a copy of the layer gets the correction when it runs `devops design export` again. The change fits one pull request.

## Feasibility
- A page with the text of `devops design export` and the markup of the hero prompt, in Chromium 159 through the DevTools protocol, 5 s after the load in real time, 3 runs: `{"opacity":"0","progress":0.9999999999999991,"state":"finished"}` before the change and `{"opacity":"1","progress":1,"state":"finished"}` after it.
- The new browser test, with the fixture `chrome_page` connected to that Chromium: `1 failed` on `output: '0'` before the change, `2 passed` after it.
- A read with `--virtual-time-budget` is not reliable: for the page before the change, one method gave the computed opacity `1` and another gave `0`, and the screenshot does not paint the line. A check must thus wait in real time.

## Existing Tool Considered
No tool is necessary: the change is one CSS declaration. Playwright, which the browser tests use, reads the computed style after `Animation.finished`.
