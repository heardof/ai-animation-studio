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
- Validate Windows and Linux (macOS is out of scope per user direction).
- Validate real OpenToonz import/save/reopen/playback separately; V0.2.2 itself did not write OpenToonz scenes or execute FPS conversion. The latter is now implemented in the V0.2.3 section below; OpenToonz scene writing remains open.


## Repository integration update — 2026-12-15

The branch now contains a first-party FrameOps implementation:

- `studio/frameops.py`: persistent job/checkpoint schema, SHA-256 and image-dimension verification, bounded batch execution, pause/user-override guard, cancel request, failed-checkpoint retry, FPS plan/approval records, and batch diff.
- `studio/cli.py`: exposes `frame-ops-create-verify`, `frame-ops-run`, `frame-ops-resume`, `frame-ops-retry`, `frame-ops-cancel`, `frame-fps-plan`, `frame-fps-approve`, and `frame-batch-diff`.
- `tests/test_frameops.py`: adds focused tests for persistence, batch checkpoints, resume, retry, pause/cancel, FPS approval, diff, path traversal protection, and terminal-state idempotency.

Important: the original local overlay ZIP was not available in this execution workspace, so this is a repository-native reimplementation from the handover acceptance requirements, not a byte-for-byte application of that ZIP. The previous isolated 25-pass result remains a historical patch-only result. The newly added repository tests and the full upstream suite have not yet been executed in a clean checkout. Do not treat this commit as full integration acceptance.

Known scope limits:
- In the initial V0.2.2 baseline, FPS approval persisted consent only. V0.2.3 adds explicit execution and rollback; see the implementation section below.
- FrameOps verifies imported frame files; it does not modify image content or write OpenToonz scenes.
- The CLI processes at most one configured batch per invocation; call resume/run again to process later chunks.


## GitHub Actions matrix run #9

Workflow run: `49414169499` (commit `04b5e502a550b7f6c9c1d6c2ca4a88abebe3e7e8`).

- Ubuntu / Python 3.12: **success** — package installation, compileall, and full `python -m pytest -q` completed successfully.
- Ubuntu / Python 3.10: **success** — compileall and full test suite completed successfully.
- Windows / Python 3.10: **success** — full test suite completed successfully.
- Windows / Python 3.12: **success** — full test suite completed successfully.

All four Ubuntu/Windows matrix cells passed; each reported **43 passed**. macOS is excluded from the supported CI matrix by user direction.


Runtime version reporting and CLI help text were subsequently updated to 0.2.2 in follow-up commits. Those later commits did not yet have a separate Actions run visible when this report was revised.

### Matrix refresh

- Ubuntu / Python 3.10: **43 passed**.
- Ubuntu / Python 3.12: **43 passed**.
- Windows / Python 3.10: **43 passed**.
- Windows / Python 3.12: **43 passed**.
- macOS: intentionally excluded from CI by user direction.


## CI scope change — 2026-12-15

The GitHub Actions matrix is now limited to Ubuntu and Windows on Python 3.10 and 3.12 (four jobs total). macOS jobs are intentionally not part of this project's requested validation scope. The prior run #9 already passed all four Ubuntu/Windows cells (43 passed each); a fresh run using the updated workflow configuration is required to confirm the new workflow commit.


## 2026-12-15 — Atomic runner claim regression

- `studio/frameops.py`: `run_job` now claims a job using a conditional SQLite update requiring `status='READY'` and `cancel_requested=0`. A second/re-entrant runner is rejected rather than processing the same pending checkpoint.
- `tests/test_frameops.py`: added a re-entrant runner regression test that attempts a nested claim while the first runner is processing a frame.
- Status: code and test committed; CI result pending at the time of this report update. This is not yet evidence of cross-process race safety or crash recovery.


## CI regression and correction — 2026-12-15

The first run after adding the atomic claim (`49415629792`) exposed two failures on Ubuntu/Python 3.10: pre-start cancellation was rejected instead of finalized, and the new test unpacked the four-value fixture incorrectly. Both were corrected in subsequent commits: pending cancellation is now finalized to CANCELLED before claim, and the fixture unpacking is corrected. A new CI run is required; no pass is claimed yet.

Corrected commits triggered fresh GitHub Actions run `49415743723` with four Ubuntu/Windows × Python 3.10/3.12 jobs. At report update time the run was queued; results are pending.


## FrameOps process crash recovery and SQLite contention — 2026-12-15

- Added per-job OS advisory lock files. POSIX uses `flock`; Windows uses `msvcrt.locking`. The lock is held for the full bounded run and is released by the operating system when the process exits.
- `resume_job` now acquires the same lock before recovering a persisted `RUNNING` state. A live runner holding the lock cannot be taken over; after a crashed process releases the lock, pending checkpoints can be resumed.
- User cancellation intent is preserved during recovery. A pending cancellation is finalized as `CANCELLED` rather than cleared.
- SQLite connections now set a 10-second busy timeout explicitly.
- Added subprocess-termination recovery and short writer-lock waiting tests. These commits are awaiting the updated CI matrix; this report does not yet claim they pass.
- The lock strategy is intended for a local workspace/database. Network filesystems and shared-folder lock semantics remain unverified.


### Cancellation finalization race — 2026-12-15

Batch finalization now makes a single conditional SQLite update that chooses `CANCELLED` whenever `cancel_requested=1`, preventing a late cancellation request from being overwritten by `COMPLETED`. Added regression coverage for cancellation during the last frame and for preserving a pending cancellation request while recovering a stale `RUNNING` job. The tests are committed; CI is pending.


### Atomic runner claim regression — CI result

GitHub Actions run `49415743723` completed successfully on all four requested matrix cells: Ubuntu/Python 3.10, Ubuntu/Python 3.12, Windows/Python 3.10 and Windows/Python 3.12. The Ubuntu/Python 3.10 log reports **44 passed**. This validates the atomic claim and initial cancellation/test-fixture corrections only. It does not validate the later OS-level process lock, crash recovery, or SQLite busy-timeout changes, which are in a subsequent run.


### Cancellation versus resume transition

The resume transition now includes `cancel_requested=0` in its conditional update and never clears the cancellation bit. If cancellation races with resume, the job is finalized as `CANCELLED`. The runner also processes an existing cancellation request before requiring READY state; cancellation can therefore complete while the project is paused. Regression tests cover the race and paused-project cancellation. CI validation is pending.


### Disk-full fault injection and synthetic scale baseline — CI pending

- Added a SQLite fault-injection test that raises `OperationalError: database or disk is full` during a frame-checkpoint commit. It asserts transaction rollback leaves the frame `PENDING`, the runner lock is released, and `resume_job` can retry after writes are restored.
- Added a 500-frame synthetic batch test using batches of 50, with a 128 MiB peak-memory ceiling and 30-second CI regression ceiling.
- These are deterministic fault injection and synthetic 1×1 PNG baselines, not a physical full-disk test or a representative production-resolution performance benchmark. CI evidence is pending.


### Latest integrated validation run

The earlier atomic-claim baseline runs `49415743723` and `49415840242` both completed all four Ubuntu/Windows × Python 3.10/3.12 jobs successfully; the checked Ubuntu job logs report 44 passed. The expanded implementation (OS-level process locks, crash recovery, cancellation races, SQLite busy timeout, injected disk-full recovery and 500-frame memory/time baseline) is under run `49416927547`. Its four jobs were queued at the time of this report update; no pass is claimed for the expanded tests.


### Failed-frame retry concurrency

`retry_failed` now acquires the same per-job OS lock before mutating checkpoints. It refuses to retry a `CANCELLED` or `COMPLETED` job. Added cross-process coverage verifying active-runner exclusion, preservation of FAILED checkpoints while the lock is held, successful retry after process termination, and rejection of cancelled-job revival. CI validation pending.


### Retry/cancellation precedence

`retry_failed` now finalizes an already-persisted cancellation request before changing FAILED checkpoints. The FAILED evidence remains intact and the job becomes `CANCELLED`. Added a regression test for this path. CI validation pending.


### Process lock / crash recovery CI result

Run `49416448066` completed all four Ubuntu/Windows × Python 3.10/3.12 jobs successfully. The Ubuntu/Python 3.10 log reports **48 passed**. This validates the OS-level per-job lock, active-runner exclusion, terminated-process recovery, explicit SQLite busy timeout/short lock waiting, and cancellation cases included at that commit. Later resume/cancel race fixes, disk-full injection, 500-frame baseline and retry-lock changes are newer and are not covered by this run.


### Latest retry-safety validation

Commit `51ebf4ddf79a8f9632e17ac7522d680bb341e348` triggered run `49417335714` for Ubuntu/Windows × Python 3.10/3.12. All four jobs were queued at the time of this update. This run is intended to validate serialized retries, cancelled-job immutability, and cancellation precedence alongside the disk-full and 500-frame tests. No result is claimed yet.


### Idle cancellation and runner-claim race

Cancellation of an idle READY/PAUSED/FAILED job now immediately transitions it to `CANCELLED`; a RUNNING job retains its state with `cancel_requested=1` so the runner can stop at a safe checkpoint boundary. The atomic claim failure path finalizes cancellation on the existing SQLite connection instead of opening a nested writer connection. Regression tests cover cancellation immediately before claim, idle FAILED cancellation, and cancellation while the project is paused. CI pending.


### Atomic frame-batch registration

Frame import previously committed `frames` rows and Shot FPS/range before writing the manifest and `frame_batches` record. A later filesystem or database error could leave orphaned rows and mutated Shot metadata. Import now prepares copied files, manifest and previews first, then inserts all frame rows, updates Shot metadata and inserts the batch record in one SQLite transaction. A fault-injection test verifies complete rollback and preservation of source files. CI pending.


### Windows lock-file initialization

Corrected the Windows lock-file bootstrap to write a single NUL byte before locking byte zero with `msvcrt.locking`. The latest full matrix run `49418640773` was queued at the time of this note; Windows 3.10/3.12 execution remains pending.


### Windows lock-byte regression

Added a Windows-only test that acquires/releases a real per-job lock and asserts the lock file contains exactly one NUL byte. The test is skipped on non-Windows hosts and runs in both Windows Python matrix cells. Latest commit `9fe7b5c29d01f19243c5892b1ff0c643a16b6ef9`; CI result pending.


## Frame asset lifecycle integration — pending CI
- Frame-batch import now creates one versioned FRAME asset per imported image and writes frames.asset_id, assets, and asset_versions in the same database transaction.
- Batch rollback preserves the asset/version history as ARCHIVED, updates asset/version paths to the archived file location, and deletes only the exact frame row owned by that batch.
- Regression tests cover asset linkage, SHA-256/version records, archive-path preservation after rollback, and atomic cleanup of assets/version rows when batch registration fails.
- **Status:** code and tests committed; latest Ubuntu/Windows × Python 3.10/3.12 CI result is pending. No pass is claimed yet.


## Reversible batch metadata and asset restore — CI pending
- Added additive SQLite migration columns: previous_fps, previous_frame_start, previous_frame_end.
- New frame-batch imports persist the Shot metadata that existed before the import. Rollback is LIFO and refuses to rollback an older imported batch while a newer imported batch remains active.
- Rollback rechecks batch order and Shot metadata under BEGIN IMMEDIATE, refuses to overwrite manually changed Shot metadata, and restores the pre-import FPS/frame range on valid rollback.
- Revised frame assets keep their current version/path when the original imported batch is archived; only the batch-owned historical version path is moved into the archive.
- Added Studio.restore_asset_version and CLI asset-restore. Historical files must exist and match their recorded SHA-256; restoration appends a new version rather than rewinding version numbering.
- Added tests for LIFO rollback, metadata restoration/protection, revised-asset path preservation, historical hash/lock/missing-version guards, legacy database migration, and CLI parsing.
- **Status:** source and tests committed; current-head CI is required before acceptance. No pass is claimed yet.
- **Legacy limitation:** existing batch rows migrated from older schemas have no previous Shot metadata snapshot; rollback preserves their current Shot metadata instead of guessing an earlier value.


## Concurrent state rechecks — CI pending
- Batch registration now acquires a SQLite write reservation and rechecks the Shot snapshot, project control state, duplicate fingerprint, and frame-number collisions immediately before inserting related records.
- Rollback repeats project status, batch status/order, and Shot metadata checks under a write transaction after the archive move; failures restore the batch directory to its original location.
- Historical version restore rechecks lock state, current asset version, and the historical version record inside a write transaction to avoid overwriting concurrent revisions.
- Added a regression test for Shot metadata changing during file preparation; import must reject and clean its temporary batch directory.
- **Status:** code committed; new current-head CI remains the acceptance gate.


## CI queue management
- Workflow now enables concurrency cancellation for stale runs sharing the same workflow, event and ref, so the most recent branch revision supersedes obsolete queued/running matrix attempts.
- The validation matrix is unchanged: Ubuntu and Windows with Python 3.10 and 3.12; macOS remains excluded.
- The workflow change itself requires a new current-head Actions run; stale-run cancellation is not a test pass.


## CI trigger deduplication
- Feature branches are now validated by the pull_request workflow only; push validation is retained for main after merge, avoiding duplicate identical matrices for every feature-branch commit.
- Ubuntu/Windows × Python 3.10/3.12 remains the complete matrix; macOS is excluded.
- Current PR run 49422033363 (head 35eba526cabc858a1b57c726d0b19a054afe12da) is queued; no test pass is claimed.


## Merge record — 2026-12-15
- PR #2 was squash-merged into main: f9356ad2727865863a1a52becbe3d1075707e2a5.
- The main branch was verified to point to the merge commit and PR state is MERGED.
- Latest PR-head run 49422130436 was queued at merge time; it is not recorded as a pass.
- Post-merge main CI must complete the Ubuntu/Windows × Python 3.10/3.12 matrix and the full pytest suite before release acceptance.
- Remaining acceptance items are physical disk exhaustion, production-scale image performance, network filesystem locking, manual Windows/Linux validation and real OpenToonz scene read/write. The FPS conversion executor is implemented in V0.2.3, with current PR CI pending.


## V0.2.3 FPS conversion executor — pending CI
- FPS plans are now executable after explicit approval via `frame-fps-execute`; `frame-fps-rollback` restores the previous source batch.
- Strategies: keep-frame-numbers (change rate only), resample (nearest source frame at destination temporal midpoints, approximate duration preservation), drop-frames (lower FPS only), duplicate-frames (higher FPS only). No pixel interpolation or AI in-between generation is claimed.
- Source batch files remain untouched. A derived output batch and FRAME assets are created; source batch/asset state and Shot metadata are stored in a SHA-256-protected rollback backup.
- Execution checks project/Shot state, unfinished FrameOps jobs, frame/asset references, source hashes, locks and output frame-number conflicts before atomically replacing active frames under SQLite `BEGIN IMMEDIATE`.
- Rollback verifies backup/source/output hashes and asset/frame state, archives the generated output, restores the original frame rows/assets and Shot FPS/range, and marks the plan rolled back.
- Generic `frame-batch-rollback` is blocked for converted output batches; use the FPS plan rollback command.
- Added tests for strategy constraints/sampling, execution, rollback, DB registration fault injection, active-job blocking, file tamper detection and keep-frame-numbers behavior.
- **Status:** PR #3 merged after current-head CI passed on all four Ubuntu/Windows × Python 3.10/3.12 jobs; see final CI record below.
- **Limit:** FPS resampling retimes existing drawings only. AI in-between generation is not implemented.


## CI failure correction — archive path assertion
- PR run 49424646643 failed in Ubuntu/Python 3.10 and Ubuntu/Python 3.12 at the existing revised-asset rollback test. The implementation stores archived batch files at frame_batches/archive/<batch_id>/<file>; the test incorrectly expected the immediate parent folder itself to be named archive.
- Corrected the test to assert the archive directory two path levels above the file. No production path behavior was changed.
- The corrected current-head four-cell matrix passed in run 49425536946; the prior failures remain recorded as history.


## Windows synthetic performance threshold calibration
- PR run 49424936129 passed Ubuntu/Python 3.10, Ubuntu/Python 3.12 and Windows/Python 3.12.
- Windows/Python 3.10 completed the full test suite with one failure only: the synthetic 500-frame baseline elapsed 36.4 seconds against a shared 30-second limit; all 500 frames were verified, memory ceiling passed, and the job completed correctly.
- The test now uses CI-only regression ceilings of 30 seconds on Ubuntu and 60 seconds on Windows, retaining the 128 MiB memory ceiling and exact 500-frame completion assertions.
- These numbers are not production throughput benchmarks. Production-resolution and real disk performance measurements remain open.
- **Status:** after the platform-aware timing threshold update, all four current-head CI jobs passed in run 49425536946.


## Final PR #3 merge and CI evidence — 2026-12-15
- PR #3 squash-merged into main at `91641cf186213ea1852849423574f1c4a0bc22bb`.
- Latest tested PR head: `dd97ec6119f5ec97b9b433dc9286320b81316e08`.
- GitHub Actions run: `49425536946`; all four Ubuntu/Windows × Python 3.10/3.12 jobs concluded success.
- Ubuntu/Python 3.10: 72 passed, 1 skipped.
- Ubuntu/Python 3.12: 72 passed, 1 skipped.
- Windows/Python 3.10: 73 passed.
- Windows/Python 3.12: 73 passed.
- Synthetic 500-frame CI ceiling is 30 seconds on Ubuntu / 60 seconds on Windows, memory below 128 MiB. These are regression ceilings under tracemalloc and hosted runners, not production throughput guarantees.
- Production-resolution/long-sequence FPS performance, real disk exhaustion, network filesystem locking and manual OpenToonz/Windows/Linux acceptance remain open.


## Final PR #3 merge and CI evidence — 2026-12-15
- PR #3 squash-merged into main at `91641cf186213ea1852849423574f1c4a0bc22bb`.
- Latest tested PR head: `dd97ec6119f5ec97b9b433dc9286320b81316e08`.
- GitHub Actions run: `49425536946`; all four Ubuntu/Windows × Python 3.10/3.12 jobs concluded success.
- Ubuntu/Python 3.10: 72 passed, 1 skipped.
- Ubuntu/Python 3.12: 72 passed, 1 skipped.
- Windows/Python 3.10: 73 passed.
- Windows/Python 3.12: 73 passed.
- Synthetic 500-frame CI ceiling is 30 seconds on Ubuntu / 60 seconds on Windows, memory below 128 MiB. These are regression ceilings under tracemalloc and hosted runners, not production throughput guarantees.
- Production-resolution/long-sequence FPS performance, real disk exhaustion, network filesystem locking and manual OpenToonz/Windows/Linux acceptance remain open.


## V0.2.4 OpenToonz raster import package — pending CI
- Added an additive SQLite registry for packages and their lifecycle.
- Added safe +extras staging of numbered raster images from an imported Studio frame batch.
- Validates scene location under selected project root, Studio source path containment, contiguous frame numbers, same extension/dimensions, source frame SHA-256, frame DB rows and linked asset states.
- Generates package manifest, user instructions and an Xsheet mapping plan. The mapping plan is hash-protected and each exposure path/row/column/level/frame identity is checked.
- .tnz remains read-only. The user loads the level with OpenToonz GUI, places it in the Xsheet and saves the scene; CLI only records the user's explicit confirmation.
- Package lifecycle: READY → IMPORTED → DETACHED → ARCHIVED. Package archival requires explicit confirmation that it is unused/detached. Files are archived, never deleted.
- Generic frame batch rollback is blocked while a READY or IMPORTED OpenToonz package references that batch.
- Automated tests cover staging, verification, lifecycle gates, path/hash tampering, DB fault cleanup, source batch rollback guard, pause state and CLI parsing.
- **Status:** implementation and tests committed to feature branch; latest four-cell CI pending. No test pass is claimed yet.
- **Manual acceptance boundary:** no automated .tnz file writing or OpenToonz GUI automation is claimed; real GUI import/save/reopen/playback remains user-machine acceptance.

## V0.2.4 additional hardening — pending CI
- Added additive migration for the mapping_plan_sha256 field when an existing OpenToonz package table predates this integrity field.
- Added transaction-time comparison of complete linked frame asset snapshots, including version and lock state, after package files are prepared.
- Mapping plan verify now checks the exact target FPS/level/column and every exposure's frame number, absolute package path, Xsheet column and starting-row offset.
- Package scene path must be contained in the selected OpenToonz project root; level names reject traversal, reserved names and Windows device filename stems.
- Source frame-batch rollback is prevented while READY or IMPORTED OpenToonz packages reference it; after explicit detach and safe archive, source rollback can continue.
- Added regression coverage for database migration, concurrency asset-version changes during staging, paused-project archive refusal, source batch rollback protection, CLI lifecycle command parsing and reserved filename validation.
- **Status:** latest package code/test commits are pending the current PR matrix; no pass is claimed.

## V0.2.4 first CI failure correction
- Run 49428972425: Ubuntu/Python 3.10 and Ubuntu/Python 3.12 failed in package staging; Windows jobs were cancelled as the feature-branch concurrency group superseded the run.
- Root cause: package_manifest_path retained the old .staging directory path after os.replace. The package file had been moved to the final package directory, so later hashing raised FileNotFoundError.
- Corrected by rebinding the manifest path to the final package directory immediately after rename.
- Corrected the missing +extras test fixture so its scene is inside the selected project; the earlier failure was the intended scene-containment guard, not a production defect.
- The latest four-cell matrix must be rerun on the corrected PR head; no pass is claimed.


## V0.2.4 PR #4 merged — CI results
- PR #4 squash-merged into main at cab2f783b7115965f9f8769535c3e65bd1b5752c.
- Latest tested PR head 18b1129aa7a35e9b0a36332b9b22cb1b605efd39; workflow run 49429463825 passed all four jobs.
- Ubuntu/Python 3.10: 87 passed, 1 skipped.
- Ubuntu/Python 3.12: 87 passed, 1 skipped.
- Windows/Python 3.10: 88 passed.
- Windows/Python 3.12: 88 passed.
- Post-merge main run 49430022643 was still running at the time this record was written; it must complete to provide main-push verification.
- Real OpenToonz GUI load/exposure/save/reopen/playback acceptance remains manual; no .tnz file writes are made by this bridge.

## V0.2.4 post-merge main CI
- Main HEAD `2d2376f127ac197aae1204fd58064186849fdc2b`, run `49430154846`: all four Ubuntu/Windows × Python 3.10/3.12 jobs succeeded after PR #4 merge.
- Real OpenToonz GUI acceptance is still separate and not represented by these automated tests.
