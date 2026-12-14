# V0.2.2 FrameOps — validation addendum

Date: 2026-12-15

## Isolated patch tests

- Command: `python -m pytest -q tests`
- Result: **25 passed**.
- Command: `python -m compileall -q studio tests`
- Result: passed.

The test run used temporary compatibility shims for the upstream `studio.frames.image_dimensions` and `studio.util` helpers because the delivered ZIP is an overlay patch, not a complete repository. Those shims were not included in the patch payload.

## Integration status

The complete upstream repository test suite has **not** been run. Running pytest directly against the overlay ZIP without the upstream repository correctly fails collection because modules such as `studio.frames` are absent from the overlay.

Therefore, 25 passed is a patch-level isolated result, not an integrated repository acceptance result.

## Remaining release gates

- Apply the overlay to the matching V0.2.0 repository baseline.
- Review all source changes and run the complete upstream test suite.
- Run `git diff --check` and CLI smoke tests.
- Test interruption/restart, SQLite lock contention, low disk space, pause/cancel/user-override races, and large batches.
- Validate Windows, macOS, and Linux.
- Validate real OpenToonz import/save/reopen/playback separately; this patch does not write OpenToonz scenes or execute FPS conversion.
