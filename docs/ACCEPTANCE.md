# V0.2.0 验收清单

## 已完成（代码与自动化测试）
- [x] `.tnz` 文件只读 XML 解析，提取可识别的场景尺寸、帧率、level/column/exposure-like 节点。
- [x] 拒绝非 `.tnz` 文件、超大文件以及包含 DOCTYPE/ENTITY 声明的 XML。
- [x] 根据帧批次 manifest 生成 level / column / exposure 映射计划。
- [x] 检查 FPS 与画布尺寸差异，列出警告。
- [x] 映射计划明确标记为需用户批准，不修改源场景。
- [x] 30 项自动化测试通过，编译检查通过。

## 未完成 / 需真实环境验收
- [ ] 使用真实 OpenToonz 生成的 `.tnz` 场景验证字段语义与解析准确性。
- [ ] Windows / Linux 各版本兼容性验收；macOS 按用户要求明确排除。
- [ ] 创建 OpenToonz 原生 level 文件并导入曝光表。
- [ ] 在 OpenToonz 中打开、保存、关闭、重开并逐帧播放。
- [ ] 实现安全写入、自动备份、失败回滚及人工确认 UI。

## 验收结论
V0.2.0 的只读场景检查与映射计划代码达到本版本范围；OpenToonz 原生场景写入和实机集成尚未达到验收条件。


## V0.2.2 FrameOps — implementation status on feature/v0.2.2-frameops-code

### Implemented in repository source
- [x] Persistent FrameOps job and per-frame checkpoint tables (created additively at runtime).
- [x] SHA-256 and image-dimension verification against imported batch manifests.
- [x] Bounded batch processing with persisted VERIFIED / FAILED / PENDING states.
- [x] Resume pending checkpoints; retry failed frames after source repair.
- [x] Pause / user override / cancelled / blocked project guard.
- [x] Persistent cancellation request and audit events.
- [x] Initial V0.2.2 FPS plan and approval record (execution was added later in V0.2.3).
- [x] Batch comparison for added, removed, modified hash/dimensions and unchanged frames.
- [x] CLI entry points and focused automated tests added.

### Not yet accepted
- [x] Clean GitHub Actions checkout: full suite **43 passed** on Ubuntu/Python 3.10, Ubuntu/Python 3.12, Windows/Python 3.10 and Windows/Python 3.12.
- [x] macOS is excluded from the requested CI scope; no macOS jobs are required.
- [ ] Run interruption/restart, SQLite lock contention, disk-full and multi-process race tests.
- [ ] Large-batch performance and memory tests.
- [ ] Windows / Linux validation (macOS excluded by user direction).
- [x] Implement executable FPS conversion with SHA-256 backup and dedicated rollback (V0.2.3; current four-cell CI validation pending).
- [ ] Verify frame status/version changes are fully reconciled with the existing frame/asset lifecycle.

### Acceptance statement
The feature branch contains an initial repository-native implementation. It is not yet a release acceptance: test execution, clean-environment integration, stress/fault tests and cross-platform verification remain open.


## FrameOps concurrency guard — 2026-12-15 (verification pending)

- [x] Add conditional SQLite job claim: only a READY job with no cancellation request can transition to RUNNING.
- [x] Add regression test for a re-entrant second runner attempting to claim the same job.
- [ ] GitHub Actions validation of the new regression test is pending.
- [ ] Separate-process race tests, pause/cancel takeover races, crash recovery, lock contention and disk-full tests remain open.


### CI correction record — 2026-12-15
- [x] Corrected pre-start cancellation handling to finalize the job as CANCELLED before attempting an atomic claim.
- [x] Corrected the re-entrant runner test fixture unpacking.
- [ ] Re-run all Ubuntu/Windows × Python 3.10/3.12 CI jobs after these corrections; acceptance remains pending.

- [ ] Corrected code is being re-tested in GitHub Actions run `49415743723` (four Ubuntu/Windows × Python 3.10/3.12 jobs; queued at update time).


## FrameOps process recovery and SQLite contention — validation pending

- [x] Add OS-level per-job runner lock (POSIX `flock`, Windows `msvcrt.locking`).
- [x] Require lock acquisition before stale `RUNNING` recovery; live processes cannot be pre-empted by another resume command.
- [x] Preserve cancellation requests during recovery.
- [x] Set explicit SQLite busy timeout to 10 seconds.
- [x] Add subprocess termination/recovery and short SQLite writer-lock waiting regression tests.
- [ ] Pass updated Ubuntu/Windows × Python 3.10/3.12 CI before accepting the feature.
- [ ] Disk-full behavior, long-running frame edge cases, multi-process pause/cancel races, and large-batch performance/memory remain unaccepted.
- [ ] Network-mounted workspace locking has not been tested.


### Cancellation race gate — CI pending
- [x] Finalization uses an atomic conditional update so a late cancellation cannot be overwritten by `COMPLETED`.
- [x] Regression test: cancellation arrives while the final processed frame is being verified.
- [x] Regression test: stale `RUNNING` job with `cancel_requested=1` recovers to `CANCELLED` without clearing user intent.
- [ ] Re-run full Ubuntu/Windows × Python 3.10/3.12 matrix; acceptance remains pending until all four jobs pass.


### Atomic runner claim CI evidence
- [x] Run `49415743723`: all four Ubuntu/Windows × Python 3.10/3.12 jobs succeeded.
- [x] Ubuntu/Python 3.10 full suite: 44 passed.
- [ ] The later process-lock, crash-recovery and SQLite busy-timeout implementation remains pending CI validation in run `49416448066`.


### Cancellation/resume state race — CI pending
- [x] Resume state update is conditional on `cancel_requested=0`; it no longer clears cancellation intent.
- [x] Cancellation is finalized before runner READY-state checks and remains actionable when the project is paused.
- [x] Added tests for cancellation racing with resume and cancellation while project is paused.
- [ ] Full Ubuntu/Windows × Python 3.10/3.12 CI validation is pending.


### Disk-full recovery and synthetic scale — CI pending
- [x] Add SQLite `database or disk is full` fault injection during checkpoint commit; assert pending checkpoint survives rollback and job can resume.
- [x] Add synthetic 500-frame bounded-processing test with memory/time regression ceilings.
- [ ] Pass full Ubuntu/Windows × Python 3.10/3.12 CI.
- [ ] Physical disk exhaustion and production-resolution batch benchmarks remain open; synthetic tests do not replace them.


### Current CI gate
- [x] Earlier atomic-runner baseline runs `49415743723` and `49415840242`: all four requested matrix cells succeeded (44 passed in checked Ubuntu logs).
- [ ] Expanded process recovery / cancellation / SQLite / disk-fault / 500-frame tests: latest run `49416927547`, queued at last check. Do not accept until all four cells pass.


### Retry operation concurrency and terminal-state safety — CI pending
- [x] Failed-frame retry takes the per-job OS lock before changing checkpoint state.
- [x] CANCELLED and COMPLETED jobs cannot be revived through the retry API.
- [x] Added live-process lock exclusion, post-process-exit retry, and cancelled-job immutability tests.
- [ ] Full Ubuntu/Windows × Python 3.10/3.12 CI validation pending.


- [x] `retry_failed` gives a persisted cancellation request precedence over retry mutation and preserves FAILED checkpoints.
- [x] Regression test added; latest full CI validation is pending.


### Process lock / crash recovery evidence
- [x] Run `49416448066`: all four Ubuntu/Windows × Python 3.10/3.12 jobs succeeded; checked Ubuntu/Python 3.10 log reports 48 passed.
- [x] OS process lock, active-runner exclusion, process termination recovery and short SQLite writer-lock waiting passed in this run.
- [ ] Newer cancellation/resume race, disk-full fault injection, 500-frame baseline and retry-lock regressions remain pending newer CI.


- [ ] Latest retry-safety test run `49417335714` is queued on all four Ubuntu/Windows × Python 3.10/3.12 cells. Await all four results before acceptance.


### Idle cancellation / claim race — CI pending
- [x] Idle READY/PAUSED/FAILED jobs transition immediately to CANCELLED; RUNNING jobs retain a cancellation request for safe-boundary handling.
- [x] Runner claim cancellation is finalized using the existing SQLite transaction/connection.
- [x] Regression tests cover cancellation before claim and immediate idle cancellation.
- [ ] Latest Ubuntu/Windows × Python 3.10/3.12 CI validation pending.


### Frame-batch import atomicity — CI pending
- [x] Files, hash checks, manifest and previews are prepared before relational changes.
- [x] Frame rows, Shot FPS/range update and frame_batches record commit in one SQLite transaction.
- [x] Fault-injection regression verifies rollback leaves no frame/batch rows, does not change Shot metadata, and preserves source files.
- [ ] Validate on Ubuntu/Windows × Python 3.10/3.12 CI.


- [x] Windows lock-file initialization writes one NUL byte before acquiring the one-byte `msvcrt.locking` lock.
- [ ] Confirm both Windows Python matrix cells pass after this correction.


- [x] Windows-only CI regression asserts the per-job lock file contains exactly one NUL byte after lock acquisition/release.
- [ ] Validate the assertion in both Windows Python 3.10 and 3.12 jobs.


### Frame-to-asset version lifecycle — CI pending
- [x] Each imported frame has a linked FRAME asset with SHA-256 and version-1 history.
- [x] Asset, asset-version and frame rows are committed atomically with batch registration.
- [x] Batch rollback archives the frame asset and preserves its version record/path/hash while deleting only the exact batch-owned frame row.
- [x] Regression coverage added for import, rollback and transactional failure cleanup.
- [ ] Validate the new lifecycle behavior in all four Ubuntu/Windows × Python 3.10/3.12 CI cells.
- [x] Historical asset-version restore API and new-batch Shot FPS/range rollback semantics implemented; legacy batches without snapshots retain current metadata.


### Reversible batch metadata and asset version restore — CI pending
- [x] New imports persist pre-import Shot FPS/frame range and additive migrations upgrade old SQLite databases.
- [x] LIFO rollback ordering prevents older batches from overwriting newer batch state.
- [x] Rollback checks unchanged Shot metadata and restores the pre-import state for new batches.
- [x] Historical asset restore verifies SHA-256 and writes a new monotonically increasing version record.
- [x] CLI exposes asset-restore and regression tests cover migration, rollback order, metadata guards and asset version restoration.
- [ ] Pass all four current Ubuntu/Windows × Python 3.10/3.12 CI cells.
- [ ] Historical legacy batches lack previous metadata snapshots and cannot restore an unknowable pre-import Shot state; this limitation is documented.


### Concurrent state rechecks — CI pending
- [x] Batch import rechecks Shot snapshot, project state, active duplicate and frame collisions under a SQLite write transaction.
- [x] Rollback rechecks project control state, active batch order, and Shot metadata before DB commit.
- [x] Historical asset restore rejects stale asset/version snapshots under a write transaction.
- [x] Regression test added for stale Shot metadata during batch preparation.
- [ ] Validate all four Ubuntu/Windows × Python 3.10/3.12 CI cells.


### CI queue management
- [x] Added ref/event-scoped concurrency cancellation to supersede stale duplicate matrix runs.
- [x] Preserved Ubuntu/Windows × Python 3.10/3.12; no macOS jobs.
- [ ] Verify the newest HEAD workflow run completes all four jobs successfully.


### CI trigger deduplication
- [x] Feature-branch pushes no longer launch a duplicate push matrix; PR workflow validates feature changes and main push validates merged source.
- [x] Ubuntu/Windows × Python 3.10/3.12 retained.
- [ ] Current PR run 49422033363 must finish all four cells before the feature is accepted.


## Merge status — 2026-12-15
- [x] PR #2 squash-merged into main at f9356ad2727865863a1a52becbe3d1075707e2a5.
- [x] Main branch and closed/merged PR state independently verified.
- [ ] Post-merge main CI: all four Ubuntu/Windows × Python 3.10/3.12 cells must pass before release acceptance.
- [ ] Production acceptance items remain open in docs/HANDOVER.md; merge completion does not claim those real-environment gates passed.


## V0.2.3 FPS conversion executor — CI passed and merged
- [x] FPS plan requires explicit approval and explicit execution as separate commands.
- [x] keep-frame-numbers, nearest-frame resample, drop-frames and duplicate-frames strategies implemented with direction checks.
- [x] Source batch retained; new output batch/FRAME asset versions written; Shot frame rate/range updated transactionally.
- [x] SHA-256 protected backup includes original batch, Shot metadata, frame rows and asset states.
- [x] Dedicated rollback verifies backup/source/output integrity and restores prior active frames, assets and Shot metadata.
- [x] Generic frame-batch rollback blocked for active FPS-conversion output.
- [x] Regression coverage added for sampling, execution, rollback, stale state, tampering and transaction failure.
- [x] Run 49425536946: all Ubuntu/Windows × Python 3.10/3.12 CI cells passed (Ubuntu 72 passed + 1 skipped per version; Windows 73 passed per version).
- [ ] Production resolution/long sequence benchmark and manual Windows/Linux/OpenToonz playback validation.


### FPS PR first CI correction
- [x] Identified and corrected the pre-existing archive directory hierarchy assertion in the revised-frame-asset rollback test.
- [x] Latest four-cell CI run 49425536946 passed after the archive assertion correction.


### Synthetic 500-frame CI timing threshold
- [x] Windows/Python 3.10 first run exposed a timing-only threshold miss (36.4s vs 30s); functional assertions, 500 verified frames and peak memory limit passed.
- [x] CI regression ceiling is now platform-aware: Ubuntu 30s, Windows 60s; memory ceiling remains 128 MiB.
- [x] Latest four-cell CI run 49425536946 passed with the platform-aware timing threshold.
- [ ] Production-resolution/long-sequence performance benchmarks remain separate acceptance work.


### PR #3 merge record
- [x] PR #3 squash-merged into main: 91641cf186213ea1852849423574f1c4a0bc22bb.
- [x] CI run 49425536946 passed Ubuntu/Windows × Python 3.10/3.12.
- [ ] Production-scale FPS benchmarks, physical disk exhaustion, network filesystem locks, manual Windows/Linux CLI and real OpenToonz scene playback/write acceptance remain open.


### PR #3 merge record
- [x] PR #3 squash-merged into main: 91641cf186213ea1852849423574f1c4a0bc22bb.
- [x] CI run 49425536946 passed Ubuntu/Windows × Python 3.10/3.12.
- [ ] Production-scale FPS benchmarks, physical disk exhaustion, network filesystem locks, manual Windows/Linux CLI and real OpenToonz scene playback/write acceptance remain open.


## V0.2.4 OpenToonz raster import package — CI pending
- [x] Additive database package registry with lifecycle/audit metadata.
- [x] Safe +extras numbered image staging and SHA-256/dimension verification.
- [x] Project/scene boundary, batch/frame/asset identity, contiguous numbering and same-format/size validation.
- [x] Package manifest, Xsheet mapping plan and user import instructions generated.
- [x] Manifest/mapping/frame files integrity checks before verify/mark/rollback.
- [x] Explicit user confirmation required for imported/detached/unused archive states.
- [x] Package archive preserves files; generic frame batch rollback blocked while a READY or IMPORTED package references the source batch.
- [x] Failure cleanup / atomic DB registration and regression tests added.
- [ ] Latest Ubuntu/Windows × Python 3.10/3.12 CI must pass.
- [ ] Real OpenToonz GUI load, Xsheet exposure, save/reopen and playback acceptance remains open; this feature does not modify .tnz.

### V0.2.4 OpenToonz package hardening — CI pending
- [x] Additive schema migration protects databases created by earlier package prototypes.
- [x] Recheck full asset snapshots and mapping plan exposure identity at transaction/verification time.
- [x] Restrict scene/package paths to the selected project and +extras; reject Windows-reserved level filename stems.
- [x] Archive refuses protected project state; active package references block source frame-batch rollback.
- [x] Tests cover migration, concurrent asset change, archive guards, CLI commands and filename safety.
- [ ] Full Ubuntu/Windows × Python 3.10/3.12 CI is still required.

### V0.2.4 first CI failure correction
- [x] Fixed manifest path rebinding after staging directory rename to final package directory.
- [x] Corrected the missing +extras test fixture to exercise the target validation branch while keeping scene/project containment enforced.
- [ ] Latest corrected PR HEAD must pass all four Ubuntu/Windows × Python 3.10/3.12 jobs.


## V0.2.4 PR #4 merge and CI evidence
- [x] PR #4 merged into main at cab2f783b7115965f9f8769535c3e65bd1b5752c.
- [x] Latest PR-head run 49429463825 passed Ubuntu/Windows × Python 3.10/3.12.
- [x] Ubuntu 3.10: 87 passed, 1 skipped; Ubuntu 3.12: 87 passed, 1 skipped.
- [x] Windows 3.10: 88 passed; Windows 3.12: 88 passed.
- [ ] Post-merge main CI run 49430022643 still pending at document update time.
- [ ] Real OpenToonz Level Load, Xsheet exposure, save/reopen/playback and supported-version acceptance remains open.

### V0.2.4 post-merge CI
- [x] Main push run 49430154846 completed successfully on Ubuntu/Windows × Python 3.10/3.12.
- [ ] Real OpenToonz load, Xsheet, save/reopen and playback acceptance remains open.


## V0.2.5 OpenToonz scene parser safety — CI pending
- [x] Full-input DTD/entity detection within the 64 MiB scene bound.
- [x] Mapping-plan output collision protection for scene, manifest and source frame files.
- [x] Regression tests for DTD prefix bypass and protected input overwrite.
- [ ] Ubuntu/Windows × Python 3.10/3.12 CI must pass.
- [ ] Real OpenToonz GUI acceptance and .tnz write automation remain separate work.


## V0.2.5 PR #5 merge record — 2026-12-15
- [x] PR #5 merged into `main`: `7a897fcea511368cadd71cf1bd53e0996c99fa40`.
- [x] PR-head run `49436498094` passed Ubuntu/Windows × Python 3.10/3.12.
- [x] Regression coverage verifies full bounded-input DTD/entity scan and prevents mapping output from overwriting scene, manifest or source-frame inputs.
- [ ] Post-merge main run `49437003960` still requires Windows 3.10/3.12 completion; Ubuntu 3.10/3.12 have passed.
- [ ] Manual OpenToonz scene load, Level import, Xsheet exposure, save/reopen and playback remain unverified. `.tnz` write automation remains out of scope for this release.


## V0.2.6 AI in-between provider and review workflow — CI pending

### Automated implementation checks
- [x] Compatible image-edit Provider contract sends two registered endpoint keyframes as references and parses a base64 image response.
- [x] Image download URL response is rejected unless its host is the configured provider host or explicitly allow-listed.
- [x] Job creation requires two existing endpoint frames in the same Shot, increasing frame range, same canvas size and a non-empty prompt.
- [x] Each missing frame has an independent SQLite checkpoint and persists attempts, output hash, metadata path, provider/model and failure status.
- [x] OS-level job lock prevents two local runners from executing the same job concurrently; a newly acquired lock recovers stale RUNNING checkpoints.
- [x] Output image is atomically written, fully decoded through Pillow and checked against the endpoint canvas before checkpoint commit.
- [x] Source keyframe hash changes block the job; project pause/user override/cancel states are respected at safe frame boundaries.
- [x] Failed frame retry does not overwrite earlier attempt artifacts.
- [x] Per-frame approval rechecks output SHA-256 and inserts an AI_DRAFT FRAME asset, version record and Shot frame row in one SQLite transaction.
- [x] Rejection requires a reason and does not register the rejected image in the Shot frame table.
- [x] PR #6 CI run `49440656217` passed all four Ubuntu/Windows × Python 3.10/3.12 jobs (Ubuntu 105 passed/1 skipped each; Windows 106 passed each). PR #6 merged as `9b9c4db2b0474178cbfb7f8c6c5a6f3e0a5d0983`.

### External/manual acceptance still required
- [ ] Configure a real compatible image-edit endpoint and run a paid/authorized test with a protected API key in the environment.
- [ ] Confirm the service truly accepts two image references, model/size fields and returns a supported image payload; adapter protocol compatibility alone is not model compatibility.
- [ ] Visually inspect generated in-betweens for pose progression, anatomy, character identity, clothing, line style, background, camera and temporal continuity.
- [ ] Test local model service, network timeout, provider interruption, response URL host allow-list and large image payloads on real workstations.
- [ ] Validate Windows/Linux CLI and SQLite behavior, long-running process recovery and shared/network filesystem locking.
- [ ] Confirm approved AI_DRAFT frames can enter the existing FrameOps / OpenToonz import pipeline without losing audit links.
- [ ] GUI review, batch approval, rejected-frame regeneration, editable layers and native OpenToonz level creation remain unimplemented.


### PR #6 merge gate and remaining acceptance
- [x] PR-head four-platform/version CI passed and PR #6 was squash-merged to main on 2026-12-15.
- [ ] Post-merge main push CI must still be checked independently.
- [ ] Real compatible image-edit endpoint call and visual review of temporal continuity, anatomy, character identity, clothing, line style, background and camera.
- [ ] Validate production-size uploads, long-running recovery, Windows/Linux real workstations and shared filesystem lock semantics.
- [ ] Validate approved AI_DRAFT frames through FrameOps and the OpenToonz import package; native `.tnz` writing remains out of scope.

## Image Provider redirect security follow-up
- [x] Authenticated image-generation API requests reject redirects; users must configure the final Provider endpoint directly.
- [x] Regression test verifies the redirect handler fails closed.
- [x] Initial CI found validation-order mismatch for credential-bearing redirect URLs; structure validation now precedes allow-list matching. Re-run all four matrix cells before merge.


## V0.2.6 Provider redirect hardening — PR #7
- [x] PR #7 merged at `8904ea263ec1540ec73dcc21b898015936631bab`.
- [x] PR-head CI run `49441362909` passed Ubuntu/Windows × Python 3.10/3.12.
- [x] Regression test verifies authenticated Provider API redirects are rejected.
- [ ] Post-merge main CI confirmation remains required.
- [ ] Real endpoint, provider interoperability and model visual-quality acceptance remain open.


## V0.2.6 PR #7 Provider redirect hardening — merged
- [x] Authenticated Image Provider `/images/edits` requests use a redirect-rejecting handler; regression test confirms a redirect is rejected before a second request is issued.
- [x] CI run `49441362909` passed Ubuntu/Windows × Python 3.10/3.12: Ubuntu 3.10/3.12 each 106 passed, 1 skipped; Windows 3.10/3.12 each 107 passed.
- [x] PR #7 squash-merged on 2026-12-15 as `8904ea263ec1540ec73dcc21b898015936631bab`.
- [ ] Post-merge main push CI must pass independently.
- [ ] Real image Provider endpoint call, response behavior and visual quality/continuity remain external acceptance items.


## PR #8 image download redirect credential isolation — merged
- [x] Cross-origin redirects remove Authorization, Proxy-Authorization and Cookie headers; same-origin redirects preserve normal request behavior.
- [x] Redirect URLs containing embedded username/password credentials or invalid ports are rejected.
- [x] PR-head run `49442267944` passed: Ubuntu 3.10/3.12 each 108 passed, 1 skipped; Windows 3.10/3.12 each 109 passed.
- [x] PR #8 squash-merged as `55efc0f1e11f53fe8450014f7d99986cf65127ee`.
- [ ] Post-merge main push CI and real HTTP/CDN integration remain separate verification tasks.


## V0.2.7 LLM Provider redirect hardening — PR #11 merged
- [x] Text LLM authenticated `/chat/completions` requests use a redirect-rejecting transport helper.
- [x] Regression coverage checks the helper request contract and fail-closed redirect handler behavior.
- [x] PR #11 final head passed Ubuntu/Windows × Python 3.10/3.12 and was squash-merged.
- [ ] Controlled live HTTP redirect and authorized LLM endpoint acceptance remains unperformed.


## V0.2.7 approved in-between export bridge — CI pending

### Automated gates
- [x] Export requires the AI in-between job to cover the current complete Shot range.
- [x] Export is blocked until every intermediate frame is individually APPROVED and registered as an AI_DRAFT FRAME asset/version.
- [x] Both endpoint keyframes are hash-checked against the job's creation-time source snapshot.
- [x] Every approved AI frame path, asset, version hash and metadata sidecar is revalidated before creating the FrameBatch snapshot.
- [x] Snapshot manifest is a read-only index to existing Shot paths; original frame files/rows/assets are not copied or duplicated.
- [x] Snapshot fingerprint includes in-between job ID; FrameOps verification is created automatically and reused on repeated export calls.
- [x] OpenToonz package creation requires completed FrameOps verification and all frame checkpoints VERIFIED.
- [x] OpenToonz package manifest stores batch origin, FrameOps job ID, and per-frame AI provenance; package verification rechecks the source batch manifest and provenance.
- [x] Package DB transaction rechecks the AI job status, every frame approval, source/output hashes, metadata sidecars, Shot frame registrations and FRAME asset/version lineage before finalizing package registration.
- [x] Snapshot rollback archives the snapshot metadata only and preserves the Shot's source frame rows, assets and asset versions.
- [ ] Ubuntu/Windows × Python 3.10/3.12 CI must pass before merging.

### Manual acceptance still required
- [ ] Configure and call a real image-edit provider, then inspect the generated frame sequence visually.
- [ ] Run the new export command on a real project; inspect FrameOps output and SHA-256 records.
- [ ] In real OpenToonz, load the numbered level, place it into the intended Xsheet column/row, save/reopen and play the scene.
- [ ] Verify the real scene FPS, frame range, canvas size, transparency and frame exposure timing.
- [ ] Confirm READY/IMPORTED/DETACHED/ARCHIVED package lifecycle on a user workstation.
- [ ] Verify the snapshot rollback leaves all AI_DRAFT files and FRAME asset/version rows intact after the package is safely archived.
- [ ] Confirm endpoint keyframes and generated AI frames are inside Studio project storage before export; externally registered endpoint files must be copied into the project and re-registered first.
- [ ] Confirm snapshot rollback is blocked while FrameOps verification is READY/RUNNING/PAUSED and succeeds after the job is terminal.


## V0.2.7 PR #14 merge record
- [x] PR #14 squash-merged into main: 85d9d9fb082d9192c88877cd32274469b5c95b05.
- [x] PR-head CI run 49446263160 passed Ubuntu/Windows × Python 3.10/3.12 (Ubuntu: 116 passed, 1 skipped each; Windows: 117 passed each).
- [x] Read-only AI snapshot, approval/provenance gates, automatic FrameOps verification, OpenToonz package provenance verification and metadata-only rollback are covered by automated tests.
- [ ] Post-merge main CI must pass independently.
- [ ] Real Provider visual review, project-scale data validation and OpenToonz GUI Level/Xsheet/save/reopen/playback acceptance remain outstanding.
- [ ] Export requires all Shot frames, including endpoint keyframes, to reside inside Studio project storage.


## V0.2.7 Provider redirect hardening — PR #8 and PR #11 merged
- [x] PR #8 merged as `55efc0f1e11f53fe8450014f7d99986cf65127ee`; four-cell PR CI passed (Ubuntu: 108 passed, 1 skipped each; Windows: 109 passed each).
- [x] Cross-origin image download redirects strip Authorization, Proxy-Authorization and Cookie; credential-bearing URL userinfo and invalid ports are rejected.
- [x] PR #11 merged as `631caa94c236eae90a5fa362f91c624521f29556`; four-cell PR CI passed (Ubuntu: 110 passed, 1 skipped each; Windows: 111 passed each).
- [x] Authenticated text LLM `/chat/completions` requests reject redirects rather than forwarding Bearer Token to a new location.
- [x] Post-merge main push CI run `49444290592` passed all four jobs (Ubuntu: 110 passed, 1 skipped each; Windows: 111 passed each).
- [ ] Real HTTP/CDN and real LLM endpoint acceptance remains outstanding; mocked CI is not live-service verification.


## V0.2.7 LLM Provider response guardrails — PR #16 merged
- [x] Response reading is bounded to 4 MiB + 1 byte and oversized JSON is rejected.
- [x] Timeout config is finite, positive and capped at 600 seconds.
- [x] HTTP response bodies and low-level connection reasons/URLs are not exposed in ProviderError; request IDs are sanitized and length-limited.
- [x] Chat completion JSON structure and content types are validated explicitly.
- [x] Regression tests cover size limit, timeout edge cases, HTTP-body redaction, schema errors and connection-error redaction.
- [x] PR #16 run `49448589902` passed Ubuntu/Windows × Python 3.10/3.12 (Ubuntu: 129 passed, 1 skipped each; Windows: 130 passed each).
- [ ] Verify behavior against a user-authorized real LLM service; no production credential is used in automated tests.


## V0.2.7 PR #16 merge record
- [x] PR #16 squash-merged as `850d62d7072d464fabf4648415a91a21ec6a9a9e`.
- [x] All four PR-head CI jobs passed: Ubuntu 3.10/3.12 each 129 passed, 1 skipped; Windows 3.10/3.12 each 130 passed.
- [x] Post-merge main push CI run `49449072279` passed all four jobs (Ubuntu: 129 passed, 1 skipped each; Windows: 130 passed each).
- [ ] Real LLM endpoint interoperability and production-scale response/timeout behavior remain external acceptance items.


## V0.2.7 LLM Provider retry policy — PR #18 merged
- [x] Retry is opt-in and defaults to 0; maximum retry count is 3.
- [x] Only 429 and selected 5xx statuses are retried; permanent 4xx, network failures and timeouts are not retried.
- [x] Exponential backoff and numeric Retry-After are bounded; wait per attempt cannot exceed 30 seconds.
- [x] Regression tests cover retry success, retry timing, non-retryable statuses, connection errors and invalid policy values.
- [x] PR #18 run `49450096685` passed Ubuntu/Windows × Python 3.10/3.12 (Ubuntu: 142 passed, 1 skipped each; Windows: 143 passed each).
- [ ] Validate real provider Retry-After behavior using an authorized test endpoint.
- [ ] Active rate limiting, circuit breaker and mid-request cancellation remain out of scope for this patch.


## V0.2.7 PR #18 merge record
- [x] PR #18 squash-merged as `95332434f997669ada46e418b1306a731fb7abf6`.
- [x] All four PR-head CI jobs passed: Ubuntu 3.10/3.12 each 142 passed, 1 skipped; Windows 3.10/3.12 each 143 passed.
- [x] Post-merge main push CI run `49450766899` passed all four jobs (Ubuntu: 142 passed, 1 skipped each; Windows: 143 passed each).
- [ ] Real Provider Retry-After interoperability and production traffic behavior remain external acceptance items.


## V0.2.7 approved AI in-between → FrameOps → OpenToonz — merged

- [x] PR #14 merged as `85d9d9fb082d9192c88877cd32274469b5c95b05`.
- [x] PR-head Ubuntu/Windows × Python 3.10/3.12 matrix passed: Ubuntu 116 passed, 1 skipped per version; Windows 117 passed per version.
- [x] Later main push CI `49450766899` passed all four jobs, including this bridge.
- [x] Stale duplicate PR #15 and temporary audit PR #19 closed without merging; main's stronger rollback and provenance safeguards were retained.
- [ ] Real image Provider output quality, actual production Shot use, and OpenToonz GUI Level Load/Xsheet/save/reopen/playback remain manual acceptance items.


## V0.2.8 Reference Asset Library — CI pending

- [x] Four reference categories: character, scene, prop, style.
- [x] Project-contained copies with SHA-256 and byte-size records; original source files remain untouched.
- [x] SQLite metadata and immutable version-history records; duplicate content is idempotent per project/category.
- [x] DRAFT → APPROVED → ARCHIVED lifecycle, explicit lock/unlock and append-only revision to a new DRAFT version.
- [x] CLI add/list/filter/approve/archive/revise/lock operations.
- [x] Automated tests added for storage, hash, duplicate import, tags, metadata validation, state transitions and version history.
- [ ] All four Ubuntu/Windows × Python 3.10/3.12 CI jobs pass.
- [ ] GUI asset browser, semantic image search, cross-shot/FrameOps associations, copyright/source-license tracking and real art-team acceptance remain future work.
- [ ] No image content/visual quality is inferred from a successful file hash check.


## V0.2.8 Reference Asset Library — PR #20 merged

- [x] PR #20 merged to main at `d31e0efd3f9b63cbf15f0908cea19f28e76c0558`.
- [x] Ubuntu Python 3.10: 150 passed, 1 skipped.
- [x] Ubuntu Python 3.12: 150 passed, 1 skipped.
- [x] Windows Python 3.10: 151 passed.
- [x] Windows Python 3.12: 151 passed.
- [x] The four reference categories, content-addressed project-local copies, duplicate guard, status lifecycle, locking, append-only version history and CLI pass automated CI.
- [ ] Post-merge main push CI result not yet recorded.
- [ ] GUI asset browser, semantic image retrieval, cross-shot/FrameOps associations, copyright/source-license registration and real animation-team acceptance remain future acceptance items.


## V0.2.9 Image specification validation — CI pending

- [x] Read-only image metadata inspection for PNG/JPEG/TIFF/WebP/BMP.
- [x] Report canvas dimensions, color mode/space, bit depth, bands, alpha, ICC profile and frame count.
- [x] Optional canvas/color-space/bit-depth/alpha/ICC policy validation.
- [x] Mixed-profile detection with explicit override; failed quality gates return a non-zero CLI exit.
- [x] Regression tests added for RGB/RGBA, 16-bit PNG, ICC metadata, mixed profiles, invalid files and CLI exit behavior.
- [ ] All four Ubuntu/Windows × Python 3.10/3.12 CI jobs pass.
- [ ] Real CMYK/TIFF assets, large-resolution memory usage, and color-management round trips in Krita/OpenToonz remain external acceptance.
- [ ] No automatic source conversion or visual-quality judgment is performed.


## V0.2.9 Image specification validation — PR #21 merged

- [x] PR #21 merged to main at 5a5b405b1c09008a1e1cde8f200ce1ee6b4e026b.
- [x] Ubuntu Python 3.10: 161 passed, 1 skipped.
- [x] Ubuntu Python 3.12: 161 passed, 1 skipped.
- [x] Windows Python 3.10: 162 passed.
- [x] Windows Python 3.12: 162 passed.
- [x] Metadata inspection, batch profile comparison, canvas/color/depth/alpha/ICC validation and non-zero failure exit code passed automated CI.
- [ ] Real production CMYK/TIFF image assets, ICC workflow interoperability, large-resolution memory profile and Krita/OpenToonz color-management round trips remain manual acceptance.


## V0.3.0 Shot-level reference bindings — CI pending

- [x] Same-project Shot/reference binding with database-level approved-only validation.
- [x] Category-to-usage mapping: character/identity, scene/environment, prop/prop, style/visual_style.
- [x] One primary reference per Shot and usage; supporting references have configurable weight.
- [x] Deterministic manifest with approved asset version, hash, path, tags, metadata and fingerprint.
- [x] Archive exclusion and primary-slot release; unbind preserves the reference asset and its history.
- [x] Service, SQLite trigger, and CLI parser tests added.
- [ ] All four Ubuntu/Windows × Python 3.10/3.12 PR CI jobs pass.
- [ ] Live Provider image conditioning, actual visual identity consistency, GUI browsing and production-art-team acceptance remain future acceptance.


## V0.3.1 — Shot reference conditioning (PR CI pending)

- [x] Shot references are captured as immutable job snapshots only when currently APPROVED.
- [x] Only project-contained, non-symlink PNG/JPEG/WebP files under 25 MiB with matching stored size and SHA-256 are eligible.
- [x] Every request revalidates the current asset status/version/path/hash; archived, revised or tampered references block the job before request.
- [x] Default cap: four Shot references plus two endpoint keyframes; exceeding the configured 0–4 limit fails closed.
- [x] Multipart provider checks content signatures instead of trusting extensions and refuses more than six image inputs.
- [x] Generated sidecar/audit provenance includes reference asset identity, usage, version, hash and fingerprint; metadata is not used as prompt text.
- [x] PR #27 final head CI passed all four Ubuntu/Windows × Python 3.10/3.12 jobs (Ubuntu: 180 passed, 1 skipped each; Windows: 181 passed each).
- [ ] Validate real provider multipart multi-image support, reference-image ordering/semantics, billing and actual identity/environment consistency using an authorized test endpoint.
- [ ] Real OpenToonz/Krita GUI validation remains separate and is not covered by this acceptance section.


## V0.3.1 — Shot reference conditioning — PR #27 merged

- [x] PR #27 squash-merged at `e9a6d013f0e3b2ea1804fbe11d1d5010ec196842`.
- [x] Ubuntu Python 3.10: 180 passed, 1 skipped.
- [x] Ubuntu Python 3.12: 180 passed, 1 skipped.
- [x] Windows Python 3.10: 181 passed.
- [x] Windows Python 3.12: 181 passed.
- [x] Immutable approved-reference job snapshots and pre-request revalidation of approval/version/path/size/SHA-256.
- [x] Project-local non-symlink image checks, PNG/JPEG/WebP signature validation, configured 0–4 Shot-reference cap and six-image multipart maximum.
- [x] Per-frame structured reference provenance and manifest fingerprint.
- [ ] Real Provider endpoint must be checked for repeated multipart image-field support, image ordering/semantics, billing and actual character/environment/style consistency.
- [ ] GUI reference browser and real OpenToonz/Krita integration remain separate manual acceptance items.
- [ ] Post-merge main push CI run `49464591847` is pending completion.


## V0.3.2 — Shot continuity audit (PR validation pending)

- [x] Read-only audit of adjacent registered Shot frames using pHash distance and normalized pixel MAE.
- [x] Missing-frame and actual-vs-registered canvas mismatch reporting.
- [x] Configurable duplicate and abrupt-change thresholds with strict validation.
- [x] Symlink rejection and 100 MP image decode limit.
- [x] Synthetic automated tests added for duplicate candidates, abrupt changes, missing frames, dimensions, invalid thresholds and unreadable images.
- [ ] Ubuntu/Windows × Python 3.10/3.12 PR CI all green.
- [ ] Calibrate thresholds against real animation sequences, including intentional cuts, flashes, fast movement, static backgrounds and character pose changes.
- [ ] No semantic continuity score or automatic visual correction is claimed.


## V0.3.2 — Shot frame continuity audit — PR #28 merged

- [x] PR #28 squash-merged at `10eb152ceae3fbe215a61f631fd253fef2277b08`.
- [x] Ubuntu Python 3.10: 196 passed, 1 skipped.
- [x] Ubuntu Python 3.12: 196 passed, 1 skipped.
- [x] Windows Python 3.10: 197 passed.
- [x] Windows Python 3.12: 197 passed.
- [x] Read-only DCT pHash + normalized pixel MAE adjacent-frame report.
- [x] Missing/out-of-range frame and actual-vs-registered canvas mismatch reporting.
- [x] Duplicate and abrupt visual-change candidates with validated configurable thresholds.
- [x] Symlink rejection, file-size/decode-pixel limits, no frame mutation and no export gate.
- [ ] Post-merge main push run `49465758748` must complete successfully.
- [ ] Calibrate thresholds against real animation sequences and intentional cuts, flashes, fast movement and static backgrounds.
- [ ] Real Provider endpoint multipart compatibility and actual visual identity consistency, GUI reference browser, OpenToonz/Krita save/reopen/playback and production art-team acceptance remain manual/future acceptance.


## V0.3.3 — Human animation quality review

- [x] Persist quality findings per Project/Shot with category, severity, frame range, detector, structured evidence and stable deduplication key.
- [x] Persist human reviewer, decision, note and reviewed timestamp; append decision events for audit history.
- [x] Support ACCEPTED / REJECTED / RESOLVED / WAIVED; require a note for REJECTED and WAIVED; reject decisions on non-OPEN findings.
- [x] Generate candidates from the read-only continuity audit for duplicates, abrupt changes, missing frames, dimension mismatches and out-of-range frames.
- [x] CLI create/list/decide/history commands; automated detection does not alter frames or make approval decisions.
- [ ] PR Ubuntu/Windows × Python 3.10/3.12 CI must pass before merge.
- [ ] Art-team validation of thresholds, false positives/negatives and review usability remains manual.
- [ ] Semantic character identity, clothing, prop and pose consistency is not implemented by pixel heuristics; requires a separately validated visual model/provider.


## V0.3.3 — merged quality review workflow

- [x] PR #29 merged at `f447bbba2b843ccc10be9e4cb074b33c70f82045`; PR-head CI run `49466875209` passed all four Ubuntu/Windows × Python 3.10/3.12 jobs.
- [x] Persist findings, evidence, severity, detector, frame range and deduplication key.
- [x] Human ACCEPTED / REJECTED / RESOLVED / WAIVED decisions with reviewer and required rejection/waiver note.
- [x] Append-only event audit history enforced by SQLite UPDATE/DELETE rejection triggers.
- [ ] Post-merge main push CI verification.
- [ ] Real animation-team threshold calibration and semantic character/pose consistency remain manual/future work.


## V0.3.4 — Temporal flicker heuristic

- [x] Detect isolated center-frame luminance spikes across consecutive frame triplets using a configurable threshold.
- [x] Report evidence and integrate candidate findings into the human review queue.
- [x] Keep detection read-only; no automated frame changes or approval.
- [ ] PR CI must pass Ubuntu/Windows × Python 3.10/3.12 before merge.
- [ ] Validate on real animation footage including intentional flashes, camera exposure changes, localized flicker, color-only flicker and fast motion.


## V0.3.4 — merged temporal flicker audit

- [x] PR #30 merged at `562c3874f8615e35c6a0546e7605c51cd42d7cd9`.
- [x] PR-head run `49468043479`: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- [x] Three-frame global grayscale luminance-spike candidates include frame triplet and numeric evidence.
- [x] Configurable `--flicker-threshold`; candidate is recorded in persistent human review queue.
- [x] Detector remains read-only and makes no approval decision.
- [ ] Post-merge main push run `49469117480` verification.
- [ ] Calibrate on real footage, including intentional flashes, localized flicker, color-only instability and exposure changes.


## V0.3.5 — color drift and localized flicker

- [x] Add frame-wide chroma drift candidates from sampled RGB channel means with neutral-gray component removed.
- [x] Add 4×4 local luminance spike detection over three consecutive frames.
- [x] Persist both candidate types in the human review queue; keep detection read-only.
- [x] Add configurable thresholds and validation tests.
- [ ] Pass Ubuntu/Windows × Python 3.10/3.12 CI before merge.
- [ ] Validate on real animation footage with intentional palette shifts, local effects, moving objects and occlusion.


## V0.3.5 — initial CI validation

- [x] Chroma drift and localized flicker candidates covered by automated tests.
- [x] Ubuntu/Windows × Python 3.10/3.12 initial implementation run `49469746772` passed all four jobs.
- [x] Main push run `49469202795` passed all four jobs after V0.3.4.
- [ ] Re-run CI after final documentation synchronization; merge PR #31 only when the latest head is green.
- [ ] Validate on real animation footage with intentional palette shifts, local effects, moving objects and occlusion.


## V0.3.5 — color drift and localized flicker (PR #31 merged)

- [x] Frame-wide chroma drift candidates using sampled RGB channel means with neutral-gray component removed.
- [x] Localized transient luminance detection on a 4×4 grid over consecutive frame triplets.
- [x] Persist both candidate types in the human review queue; keep detection read-only.
- [x] Configurable thresholds, validation, CLI and provenance tests.
- [x] Ubuntu/Windows × Python 3.10/3.12 PR-head CI: all four jobs passed (run `49470352499`).
- [ ] Post-merge main push CI confirmation.
- [ ] Validate on real animation footage with intentional palette shifts, local effects, moving objects and occlusion.


## V0.3.6 — visual reference descriptor (implementation in progress)

- [x] Define replaceable visual descriptor provider interface.
- [x] Implement built-in normalized color-layout descriptor (4×4 RGB samples + RGB histograms).
- [x] Compare Shot frames with current approved primary character, prop and style references.
- [x] Revalidate reference project path, file size and SHA-256 before use.
- [x] Persist explainable human-review findings with reference and detector provenance; no automatic decisions or frame mutation.
- [x] Add CLI entry point and regression tests.
- [x] Initial PR-head CI run 49472299833 passed all four Ubuntu/Windows × Python 3.10/3.12 jobs (Ubuntu: 237 passed, 1 skipped each; Windows: 238 passed each).
- [ ] Re-run all four CI jobs after the follow-up provider/symlink/deprecation fixes and final documentation sync.
- [ ] Validate thresholds and false positives/negatives on real animation footage.
- [ ] Integrate and validate an actual semantic embedding provider before claiming character/clothing/prop recognition.
- [ ] Scene/environment and pose/keypoint consistency are not covered by this first slice.


## V0.3.6 — visual reference descriptor (PR #32 merged)

- [x] PR #32 merged to main at bd114e1c511130b1dacf7ed75424c884a0991874.
- [x] Replaceable descriptor provider protocol and built-in normalized 4×4 RGB-layout + RGB-histogram descriptor.
- [x] Compare Shot frames against approved primary character, prop and visual-style references.
- [x] Validate reference project containment, symlink policy, byte size and SHA-256.
- [x] Persist evidence-rich review candidates with provider/model version and human-only decision workflow.
- [x] PR-head run 49473068521 passed all four matrix jobs (Ubuntu 239 passed/1 skipped each; Windows 240 passed each).
- [x] Post-merge main push validation: merge-commit run 49473757448 was superseded by docs updates; latest main docs run 49473857986 passed all four Ubuntu/Windows × Python 3.10/3.12 jobs.
- [ ] Real footage calibration and semantic embedding provider acceptance.


## V0.3.7 — 可选 HTTP 视觉 Embedding Provider（PR #33 CI 已通过；实机验收待完成）

- [x] 默认本地 builtin 描述器，不发送网络请求。
- [x] 通过 CLI 明确选择 HTTP Provider 且显式启用 --allow-network-upload 后才允许发送图像。
- [x] 外部服务 HTTPS、loopback HTTP、URL 凭据/查询参数拒绝、重定向拒绝。
- [x] 超时、单图大小、响应大小、图像 MIME、向量维度/有限数/非零范数校验。
- [x] HTTP 异常不回显响应体、URL、密钥；记录清洗后的请求 ID 和模型/Provider 版本。
- [x] 余弦距离归一化到 0–1；来源帧和参考资产哈希写入 finding evidence。
- [x] PR #33 run 49475425120 四项 CI 全部通过：Ubuntu Python 3.10/3.12 各 263 passed、1 skipped；Windows Python 3.10/3.12 各 264 passed。
- [ ] 真实服务遵守自定义图像 Embedding 请求/响应契约；验证真实端点、超时、错误码和响应模型元数据。
- [ ] 使用经授权的真实动画片段评估角色/服装/道具语义质量与误报漏报。
- [ ] 根据具体模型版本校准阈值；审查服务商隐私、保留和训练政策。
- [ ] 真实联网测试不属于 CI；使用前由用户显式确认图片上传与潜在费用。

## V0.3.8 — 场景/环境参考连续性候选（待 CI / 实机验收）

- [x] Approved environment/scene references are included in visual reference selection.
- [x] Scene reference differences are categorized as POSSIBLE_SCENE_ENVIRONMENT_DRIFT.
- [x] One primary reference per usage is selected; otherwise the highest-weight approved reference is used.
- [x] Archived references are excluded; environment candidates are deduplicated in the human review queue.
- [ ] Ubuntu/Windows × Python 3.10/3.12 latest PR CI four jobs all pass.
- [ ] Verify scene false positives/negatives on real footage with pan/zoom, camera changes, occlusion, lighting, weather and depth-of-field changes.
- [ ] Tune threshold for each selected descriptor provider/model; no automated accept/reject or frame edits.
- [x] Windows-only 500-frame synthetic performance ceiling adjusted from 60s to 90s after run 49476495690 measured 66.22s on hosted Windows; Ubuntu ceiling remains 30s. Full PR matrix must pass before merge.


## V0.3.8 — scene/environment reference audit (PR #35 merged)

- [x] PR #35 merged to main at ca8af7ec2a26af490eff53fccbd4dc98bd41e9b6.
- [x] Approved environment references are included in the read-only visual descriptor audit.
- [x] Findings use POSSIBLE_SCENE_ENVIRONMENT_DRIFT and retain reference usage/provenance.
- [x] Primary environment reference is preferred; if absent, only the first weight-sorted supporting reference is selected.
- [x] Archived/non-approved environment references are excluded; review queue deduplicates repeat candidates.
- [x] Final PR-head run 49477846944 passed all four Ubuntu/Windows × Python 3.10/3.12 jobs (Ubuntu 266 passed/1 skipped each; Windows 267 passed each).
- [ ] Post-merge main push run 49478905320 confirmation.
- [ ] Validate scene/environment thresholds on real footage across camera motion, lighting, weather, occlusion, depth of field and intentional background changes.


## V0.3.9 — pose/keypoint sidecar continuity audit (implementation in progress)

- [x] Define and validate external pose sidecar schema with provider/model provenance.
- [x] Bind sidecar to the exact registered frame SHA-256 and reject stale annotations.
- [x] Detect adjacent-frame keypoint displacement and three-frame midpoint jitter candidates.
- [x] Persist candidates in human-review queue with deduplication; no automatic decisions or frame edits.
- [x] Add CLI audit/review commands and synthetic regression tests.
- [x] PR #39 head run `49482906787`: Ubuntu Python 3.10/3.12 each 285 passed, 1 skipped; Windows Python 3.10/3.12 each 286 passed.
- [ ] Validate sidecar compatibility with an authorized external pose estimator or animator annotation export.
- [ ] Calibrate thresholds on real animation with fast motion, occlusion, intentional pose changes and camera movement.
- [ ] No built-in pose estimation or semantic action recognition is included in this slice.


## V0.3.9 — pose/keypoint sidecar continuity audit (PR #39 merged)

- [x] PR #39 squash-merged to main (`b0711e3a3e6732362bc821a8c2228f2efa7d14fd`).
- [x] PR-head CI run `49482906787`: Ubuntu Python 3.10 285 passed/1 skipped; Ubuntu Python 3.12 285 passed/1 skipped; Windows Python 3.10 286 passed; Windows Python 3.12 286 passed.
- [x] Strict bounded JSON sidecar validation and frame SHA-256 binding.
- [x] Adjacent-frame discontinuity and three-frame jitter candidates persisted to the human-review queue; deterministic repeat de-duplication.
- [ ] Verify compatibility with an authorized external pose estimator or animator annotation export on real project frames.
- [ ] Calibrate thresholds against real animation, including fast motion, occlusion, camera movement and intentional pose changes.
- [ ] Post-merge main push CI after the final documentation commit must pass all four matrix jobs.
- [ ] No built-in pose estimation or semantic action recognition is included in this release slice.


## V0.4.0 — cross-Shot continuity profiles (PR #40 merged)

- [x] Capture approved Shot reference bindings into a project-level reusable profile.
- [x] Add/remove/list/show/delete profile entries without copying or deleting source assets.
- [x] Enforce same-project, APPROVED-only and category/usage database constraints.
- [x] Apply profiles idempotently across Shots; preserve existing target bindings by default.
- [x] Require explicit `--replace-primary` to replace or promote profile primary references.
- [x] Skip archived references and report them as unavailable.
- [ ] Pass Ubuntu/Windows × Python 3.10/3.12 CI on final PR head.
- [ ] Validate the workflow with real production Shots and the art team's reference naming/approval process.
- [ ] No automatic identity recognition, pose transfer or semantic continuity judgment is included.


## V0.4.1 — continuity profile application preview (PR #41 merged)

- [x] Preview additions, existing bindings, unavailable assets and primary conflicts without changing the Shot.
- [x] Preview explicit primary replacement/promotion without applying it.
- [x] Explicit replacement preview identifies both the promoted profile reference and the target primary reference that will be demoted.
- [x] Keep preview separate from the mutating apply command.
- [x] Read-only regression coverage verifies Shot references and audit-event count remain unchanged.
- [x] Reject cross-project target Shots and invalid option types.
- [x] PR #41 squash-merged at `c7cfab86ec8db63b76b5b1b9ee0df3d6bd9562a6`.
- [x] Final PR-head run `49487776432`: Ubuntu Python 3.10/3.12 each 299 passed, 1 skipped; Windows Python 3.10/3.12 each 300 passed.
- [ ] Validate preview output against a real production continuity profile and team approval process.



## V0.4.2 — continuity profile revision history (PR #42 merged)

- [x] Store deterministic immutable snapshots on profile creation, reference add/remove, and referenced asset archive/revision.
- [x] Include asset identity, category/usage, primary flag, weight, notes, version, hash, size and status in each snapshot; profile create/add/remove and asset lifecycle changes commit atomically with their corresponding history records.
- [x] List revisions and retrieve an exact revision with SHA-256 integrity verification.
- [x] Expose revision history and retrieval through CLI commands.
- [x] PR #42 squash-merged at `db51d7592ece0348ccec1549d6a94bc26036bf66`; final PR-head run `49491989483` passed all four Ubuntu/Windows × Python 3.10/3.12 jobs.
- [ ] Verify additive schema initialization against an existing workspace database on a representative real workspace.
- [ ] Validate CLI history output and historical snapshots on a representative real project.
- [ ] Confirm post-merge main push run `49493315791` passes all four matrix jobs.
- [ ] Revision restore, revision diff and concurrent editing safeguards are not included in this release.


## V0.4.3 — continuity profile revision diff (implementation in progress)

- [x] Compare two revisions only after verifying both stored SHA-256 digests.
- [x] Report deterministic added, removed and changed reference entries, including field-level before/after values.
- [x] Expose the read-only comparison through a CLI command.
- [x] Add synthetic regression tests for asset addition, removal and revision changes.
- [ ] Pass Ubuntu/Windows × Python 3.10/3.12 CI on the final PR head.
- [ ] Review output on a representative real project.
- [ ] No restore, rollback or mutation behavior is included.


## V0.4.4 — 连续性参考配置历史版本恢复（待 CI 验收）

- [x] 恢复前验证历史 revision 的 SHA-256。
- [x] 资产必须仍属于同一项目、状态为 APPROVED，且当前 version/SHA-256 与历史快照完全一致。
- [x] 在单个数据库事务中恢复 profile 元数据和参考条目；任何校验失败都不改变当前配置。
- [x] 恢复成功追加新 revision 和审计事件，旧历史记录保持不变。
- [x] CLI 与自动化测试已添加。
- [ ] Ubuntu / Windows × Python 3.10 / 3.12 四格 CI 全绿。
- [ ] 真实项目手工验收；不恢复历史资产文件、不回滚 Shot 绑定。



## V0.5.0 — continuity profile optimistic concurrency

- [x] Reuse append-only profile revision number as the caller's expected-version token; no schema migration required.
- [x] Check the expected revision inside the SQLite write transaction before add/remove/restore mutation.
- [x] Reject stale writes without partially changing the profile.
- [x] Expose `--expected-revision` on add/remove/restore CLI commands while preserving legacy behavior when omitted.
- [x] Add tests for guarded success, stale conflict rejection, unchanged profile references and invalid tokens.
- [ ] Pass final Ubuntu/Windows × Python 3.10/3.12 PR CI.
- [ ] Validate two-operator edit conflicts in a representative shared workspace.
- [ ] Confirm a stale writer receives a conflict and can reload/reconcile without automatic replay.


## V0.6.0 — Desktop workbench

- [x] Workbench command and Tkinter panels are available.
- [x] Project pause/takeover/release and review decisions use audited application services.
- [x] PR and main push CI passed on four Ubuntu/Windows Python 3.10/3.12 jobs.
- [ ] Manual DPI, theme, local image-format and animator workflow acceptance remains.


## V0.7.0 — Image quality audit

- [x] CLI reports possible blank and blurry images with measurable evidence.
- [x] No source image is modified or automatically accepted/rejected.
- [x] Input size/pixel bounds, symlink rejection and threshold validation are tested.
- [ ] Real animation artwork threshold calibration remains open.


## V1.0.0 release preflight foundation

- [x] Read-only project preflight checks local database, task, asset, Shot frame and review state.
- [x] Command returns an error/warning report and does not mutate project/audit state.
- [ ] Full render, external app round-trip, backup recovery, installation and release archive verification remain open.


## V1.0.0 verified project archive

- [x] Project files exported as ZIP with SHA-256 manifest and post-write verification.
- [x] Symlink and project-root escape protections are covered by implementation; output atomically replaced only after verification.
- [ ] Full render output, SQLite backup/restore and clean-machine installation are outside this archive feature and remain open.


## V1 FFmpeg 渲染验收

- [ ] 在 Ubuntu/Windows Python 3.10/3.12 CI 矩阵通过。
- [ ] 在真实项目帧上用目标平台 FFmpeg 渲染，并验证报告哈希、视频时长、画面尺寸和播放。
- [x] macOS 实机验收 N/A；用户明确要求不支持 macOS，CI 与安装路线仅覆盖 Windows/Linux。


## V1 备份/恢复与安装包验收

- [ ] Ubuntu/Windows × Python 3.10/3.12 完整测试矩阵通过。
- [x] Ubuntu/Windows × Python 3.10/3.12 包构建、Twine 检查与 CLI 启动矩阵通过；最终 run `50697683118` 全部成功。
- [ ] 在干净安装环境验证 `aianim`、`aianim-workbench`、真实 Studio 备份/恢复及素材哈希。
- [ ] 多平台 FFmpeg 编码/播放与 Krita/OpenToonz/Blender 实机工作流验收。


## V1.0.0 automated evidence

- [x] Ubuntu/Windows Python 3.10/3.12 tests passed on run `50044825313` (plus prior run `49677132706`).
- [x] Ubuntu/Windows/macOS Python 3.10/3.12 package build, metadata check and CLI smoke test passed on run `50044825315` (and prior runs `49674824587`, `49677132901`).
- [x] Windows clean-environment wheel install (`ai_animation_studio-1.0.0-py3-none-any.whl`), real FFmpeg 9.1 / ffprobe 9.1 1280×720 24fps H.264+AAC rendering (1.0s duration verified), `project-preflight`, `project-export`, and `backup-create` / `backup-restore` byte-for-byte SHA-256 comparison across all 28 project files passed on 2026-12-17.
- [ ] Validate rendered video from real production artwork and review visual playback on target players.
- [ ] Run OpenToonz/Krita/Blender GUI workflows on supported platforms and record app versions/results (not installed on the Windows verification workstation).


## V2.0.0 architecture consolidation and Environment Bootstrap — planned, not implemented

This section records the approved target architecture. It is not a claim of product implementation or release acceptance.

- [ ] Four core review perspectives: Creative Director, Script Expert, Animation Director, Audience Reviewer; specialist checks remain on-demand rubric dimensions.
- [ ] Five primary script-review dimensions with evidence-based diagnostic subcriteria and independent hard blockers.
- [ ] One Production Task Engine owns task lifecycle, queueing, retries, cancellation, recovery, audit and resource scheduling.
- [ ] One Asset Library owns metadata, versions, hashes, provenance, licensing, previews and locks.
- [ ] One three-layer Quality Pipeline: technical, visual and artistic quality.
- [ ] One Visual Style System models visual style, animation technique and rendering method as separate composable dimensions.
- [ ] Continuity configuration retains reference binding/approval/version essentials; advanced history diff/restore/concurrency features are lower priority.
- [ ] Multi-shot MVP covers script breakdown, storyboard, animatic, basic shot timing/order editing and basic continuity.
- [ ] Voice Production is organized into Voice Design, Voice Production, Audio Editing and Voice Sync, reusing common assets and tasks.
- [ ] Documentation responsibilities are separated across README, DEVELOPMENT, HANDOVER, ACCEPTANCE and TEST-REPORT.
- [ ] Environment Bootstrap detects OS, hardware, package managers, Python and required creative tools; creates a dry-run plan; installs safe authorized dependencies; enforces privilege/license/cost approval; verifies installations with smoke tests.
- [ ] Clean Windows/Linux environment tests prove idempotency, source validation, permission gates, failure isolation, reporting and recovery guidance. macOS is out of scope.
- [ ] End-to-end sample proves the consolidated systems support a real 2D animation workflow.

**Current status:** Environment Bootstrap 报告、只读 CLI、依赖分级和 install-plan dry-run 已有代码；完整 CI、真实网络/GPU/创意软件验收仍待完成。自动安装、统一任务引擎迁移和统一数据模型尚未完成。macOS 不属于支持平台。


## V2.0.0 场景真实度与环境构成验收 — planned, not implemented

本节是新增目标验收标准，不代表当前 V1.0.0 或 V2.0.0 已具备这些能力。

- [ ] SceneContextSpec 能根据地点、时段、场景活动、空间容量、剧情和镜头景别建立上下文。
- [ ] PopulationPlan 能区分主角、配角/功能角色、背景人物、路人和群体，并给出可解释的人口密度等级及镜头级建议区间。
- [ ] 群体场景不会无解释地退化成男女主加一个路人；男女主不会被简单复制成背景人群。
- [ ] 背景人物具有合理的外观/服装/位置/行为差异；重复人物和克隆式排列能够被发现并进入人工审核。
- [ ] EnvironmentLayout 能表达空间边界、入口/出口、动线、前景/中景/背景/远景及左右/相邻空间。
- [ ] 建立镜头能清楚交代人物所在环境；画面可见区域不会只剩一张孤立背景图或不合理空白边缘。
- [ ] 同一地点切换机位后，建筑、家具、门窗、道具和人物动线保持合理连续。
- [ ] 质量问题能定位至 Scene/Shot/Frame，并创建人物规模、背景活动或环境布局的局部返工任务。
- [ ] 工作日早晨上班题材样片覆盖公司入口/门禁、大堂/电梯厅与办公区，呈现与各地点和时段相符的人群活动。
- [ ] 单人办公室/深夜无人等明确低人口密度场景作为负向对照，不被系统机械填充人群。
- [ ] 样片包含 PopulationPlan、EnvironmentLayout、分镜、实际画面、审查证据和局部返工记录。
- [ ] 真实图像/逐帧/DCC 样片与专家/人工评审通过后，方可将相关任务标记完成。

**验收重点：** 不按“人数越多越好”评分，而按场景逻辑、人口合理性、人物差异、空间完整性、镜头目的和跨镜头连续性综合验收。


## V2.0.0 专业软件生态与高级技能验收 — planned, not implemented

- [ ] Software Capability Catalog 能按制作领域、输入输出、许可证、平台、硬件和工具适用性检索。
- [ ] 每款实际用于项目的工具均具有版本化 ToolSkillManifest，包含官方文档/API、脚本能力、生产配方、格式交接、已知限制和基准工程。
- [ ] L0–L4 等级由真实探测和工程测试决定；未运行/未验收的软件不能标记 ADVANCED_VERIFIED 或 PRODUCTION_READY。
- [ ] Three.js 能完成高级场景、相机、灯光、PBR、Shader、动画时间控制和确定性图像序列输出。
- [ ] Babylon.js 能完成 Node Material/Render Graph/WebGPU（按设备兼容性）、动画/粒子和逐帧输出验收。
- [ ] Unreal Engine 能完成 Sequencer/多机位/Control Rig/Niagara 与 Movie Render Queue/Graph 的可复现镜头渲染。
- [ ] Unity 能完成 Timeline/Cinemachine/Animator/Shader Graph/VFX Graph 的镜头生产和图像序列输出。
- [ ] Godot 能完成适用的 2D/2.5D/3D 场景、动画、Shader/粒子和帧级输出。
- [ ] Houdini 能完成程序化环境/群体/FX、Solaris/USD/Karma 或 PDG 的目标任务基准。
- [ ] Blender、Harmony、Moho、TVPaint、OpenToonz、Krita/Clip Studio Paint 按其定位通过高级角色/场景/动画工程基准。
- [ ] Resolve/Fusion、Nuke/Natron、After Effects/Cavalry、Kdenlive、REAPER/Ardour/Audacity 按目标职责通过高级合成/剪辑/声音基准。
- [ ] 每款软件真实版本、许可、依赖、插件、脚本接口、导入/导出和回滚限制已记录。
- [ ] 至少三条跨软件工作流完成源工程重开、格式交换、色彩/时间码校验、分轨/序列交付和渲染复现。
- [ ] 未经用户授权不购买商业软件/插件、不登录或激活账号、不覆盖现有安装、不自动下载大型模型。
- [ ] 明确验证所有新增路线均不接入/调用 AI 视频生成模型；最终视频仍由受控逐帧渲染和传统合成制作。

## V2.0.0 深度创意方向验收 — planned, not implemented

- [ ] 默认 DEEP_CREATIVE，不因第一个想法或最低制作成本直接定稿。
- [ ] 同一 Brief 至少生成 3–5 个在核心故事/冲突/人物/视觉表达上真正不同的方向。
- [ ] 每个方向包含创意钩子、中心冲突、世界设定、人物阵容、情绪路径、关键场面、视觉母题、镜头/声音设计和生产评估。
- [ ] 方向中同时存在高创意/高辨识度与生产可行方案，用户拥有最终选择权。
- [ ] 选定方案后形成相互关联的 Story/World/Character/Scene/Visual/Cinematic/Sound Bible。
- [ ] 独立评审能指出俗套、逻辑漏洞、人物单薄、空间不真实、镜头单调、声音缺失和受众困惑，并关联具体证据。
- [ ] 概念、剧本、设计、Storyboard/Animatic、动画和成片均有阶段门禁，修改后可复评。
- [ ] 资源不足时先给保留创意意图的替代制作法，再给降级方案；不得静默降级为 PPT/单背景/两主角/单镜头方案。
- [ ] 深度创作 Benchmark 通过盲评或用户评审，质量不以“生成文件/完成任务”替代。

**重要：** 新增工具和深度创作能力均属规划，只有真实工程、测试、样片和评审证据齐全后方可标记完成。


## V2.0.0 网络素材主动发现与安全导入验收 — planned, not implemented

- [ ] 根据 Brief/剧本/角色/场景/镜头/声音设计自动生成模型、动作、场景、道具、材质/HDRI、字体、图形、音效和音乐检索需求。
- [ ] 查询多个合适的公开目录/API，提供候选对照板、预览、来源、作者、格式、质量、许可、署名、价格和兼容性。
- [ ] 区分 REFERENCE_ONLY、PRODUCTION_CANDIDATE、APPROVED_PRODUCTION_ASSET、RESTRICTED、REJECTED 和 EXPIRED。
- [ ] 回到原始资产页面逐项核对许可；聚合搜索元数据不能单独作为许可证明。
- [ ] Poly Haven API 遵守 User-Agent/来源标识要求；ambientCG 逐项记录 CC0 来源和许可。
- [ ] Sketchfab 遵守认证和逐模型许可；Openverse 回源核验；Freesound 逐音频检查许可/署名。
- [ ] Adobe Stock 等付费服务允许搜索/预览；License API、购买和高清源下载必须取得用户批准。
- [ ] 未知、冲突、NC/ND/Editorial-only 或不覆盖目标用途的素材不得自动进入公司宣传片生产。
- [ ] 下载进入隔离区，执行大小/格式/Hash/压缩包/脚本/恶意文件检查；禁止自动执行未知脚本/插件。
- [ ] 检查目标软件版本、格式、依赖、Rig/材质/动画/色彩/时间基兼容性。
- [ ] 至少一个许可明确素材完成真实下载、隔离、临时工程导入、预览、保存、重开和正式资产登记。
- [ ] 搜索、许可、下载、导入、转换和派生关系可追溯，并生成最终素材授权清单。
- [ ] 无网络/无凭证/限流/404/下载中断/恶意文件等场景安全失败且可恢复。
- [ ] 不未经批准购买或消耗额度，不绕过登录/付费墙/DRM/下载限制。
- [ ] 素材检索和导入全流程不接入或调用 AI 视频生成模型。

**验收边界：** 公开可访问、可搜索或标注 free 均不自动代表可商用/可修改/可再分发，必须逐项核验原始来源许可。


## V2.0.0 Environment Bootstrap — PR #64 CI evidence (2026-12-21)

- [x] Versioned unified environment report, compatibility fields, read-only `environment-check` CLI and Skill bootstrap instructions.
- [x] Windows/Linux OS, architecture, shell and package-manager discovery.
- [x] Required/recommended/optional dependency inventory and capability resolution.
- [x] Read-only cross-platform installation dry-run with approval, license, cost, privilege and source-verification blockers; no install command is executed.
- [ ] Real DNS/TCP probe against an explicitly approved target (unit/mocked tests are not real-network acceptance).
- [ ] Real GPU/driver/compute-backend validation on representative hardware.
- [ ] Real Krita/OpenToonz/Blender/FFmpeg/ffprobe launch, script and export validation.

PR #64 merged as `674c3191856121408130b9f7201be0cc9af3b28b`. PR-head Python test run `50637562145` passed all four Windows/Linux × Python 3.10/3.12 jobs. Package build run `50637562217` passed all four Windows/Linux × Python 3.10/3.12 jobs. These CI results validate automated contracts only, not real external software/hardware/network operation.


## Package manager adapter status — 2026-12-21

- [x] Windows WinGet candidate catalog for FFmpeg/ffprobe, Krita and Blender; no executable install commands; PR #65 full CI passed (Windows/Linux × Python 3.10/3.12).
- [ ] Windows target-machine manifest/license/scope revalidation, approved installation and post-install smoke test remain outstanding (V2-1726 PARTIAL).
- [ ] Linux os-release parsing and Debian/Ubuntu apt dry-run candidates added in PR #66; awaiting complete CI and distro-specific real-world verification (V2-1728 PARTIAL).
- [ ] Fedora, Arch, openSUSE, Alpine and other Linux distribution mappings remain blocked until package identifiers and official repository metadata are verified.
- [ ] No installation was executed; no host configuration was changed.


## V2-1729 — Project-local Python environment isolation — passed in CI

- [x] Default command is read-only; no directory or package changes without explicit `--apply`.
- [x] Apply creates/reuses only project-local `.venv`, installs through that interpreter, and does not use shell/system package manager or modify global Python.
- [x] Existing valid environments are reused; unsafe/incomplete paths are rejected; failures are reported.
- [x] `--with-images` and `--with-signatures` select only declared optional extras; default package dependencies remain unchanged.
- [x] Windows/Linux × Python 3.10/3.12 test and package matrices passed.
- [x] Each CI runner performed a clean project-local `.venv` install with `--with-signatures`, then launched the installed CLI and imported cryptography 51.0.1.
- [x] AI video-generation capability remains prohibited and is not installed/enabled by this workflow.

Evidence: PR #67 merged; final PR #70 CI run `50697683124`, package run `50697683118`. These smoke tests ran only in disposable GitHub runners, not on the user's workstation.

## V2-1730 — Artifact provenance and supply-chain verification — passed in CI

- [x] Require manifest name/version, HTTPS source URL and SHA-256; enforce explicit source-host allowlist.
- [x] Reject insecure URL forms and symlink/non-regular artifact paths; fail closed on digest mismatch.
- [x] Verify optional Ed25519 signature over canonical name/version/source URL/SHA-256 metadata with a separately trusted public key.
- [x] Distinguish unsigned hash match from authenticated publisher provenance; required missing/invalid signatures fail.
- [x] Redact source URL query tokens.
- [x] CLI performs no network/download/install/execute; Windows/Linux × Python 3.10/3.12 CI and package build matrices pass, including actual Ed25519 tests.
- [x] Optional `signatures` extra installs `cryptography` only when explicitly selected; default package install remains dependency-light.

Evidence: PR #70 merged; final test run `50697683124` (Ubuntu 375 passed/3 skipped; Windows 376 passed/2 skipped), package run `50697683118` (all four builds passed).

## V2-1731 — Per-item approval gates — implementation pending CI

- [ ] Seven required gates per item; all begin pending.
- [ ] Decisions bind to package/version/source/license/cost/privilege/status fingerprint.
- [ ] Approver, reason and timezone-aware timestamp required; N/A needs specific explanation.
- [ ] Missing, rejected, duplicate, unknown, malformed and stale decisions block review completion.
- [ ] Local review records never authenticate identity or authorize installation; external trusted approval integration remains required.


## V2-1731 — Per-item approval review gates — merged, partial

- [x] Seven mandatory gates are attached to every selected install-plan item; all start pending.
- [x] Decisions bind to the package/version/source/license/cost/privilege/status fingerprint; missing, rejected, duplicate, unknown, malformed and stale decisions block review completion.
- [x] CLI reports review completeness without authorizing installation.
- [ ] Trusted approver identity and policy authorization provider is not yet integrated. Local records cannot authorize installation.

Evidence: PR #71 merged; test workflow run `50700701960` and package workflow run `50700701994` passed all Windows/Linux × Python 3.10/3.12 jobs.

## V2-1732 — Idempotent install execution, failure isolation, retries, logs and rollback — merged, partial

- [x] Exact execution fingerprint binds the package plan, exact command, rollback command and retry/timeout policy to trusted approval.
- [x] Dry-run and missing/invalid trusted authorization block before filesystem writes or subprocess execution.
- [x] Execute argument arrays only with `shell=False`; reject command shells, inline scripting and Windows command scripts.
- [x] Project-local atomic ledger and exclusive lock provide idempotency; successful items are not executed twice.
- [x] Bounded retry policy only retries explicitly retryable exit codes; timeouts are not retried by default.
- [x] Each install/rollback subprocess timeout is configurable from 1 to 1,800 seconds (30 minutes); default is 1,800 seconds.
- [x] A stale RUNNING ledger entry blocks and requires manual reconciliation.
- [x] Batch items fail independently; later items continue unless stop-on-failure is selected.
- [x] Logs redact tokens/passwords and retain bounded output tails.
- [x] Rollback runs only for explicitly declared rollback commands with separate trusted rollback authorization.
- [x] Windows/Linux × Python 3.10/3.12 tests and package builds pass.
- [ ] Trusted external identity/policy verifier is integrated into a production application; until then no real installer can be authorized.

Evidence: PR #72 merged as `a086953756dba69415eadfdcd58b92da177d185a`; Python tests run `50710371874` (Ubuntu 430 passed/3 skipped on both Python versions; Windows 431 passed/2 skipped on both versions); package build run `50710371860` passed all four Windows/Linux × Python 3.10/3.12 jobs.

The CLI `install-execution-plan` only creates a dry-run plan. No package manager or installer was executed.

## V2-1733 — Post-install version verification and minimum smoke tests — merged, partial

- [x] Verify supported tool executable discovery and explicit executable overrides without installing or changing system configuration.
- [x] Check version output and optionally enforce a literal expected-version substring.
- [x] FFmpeg smoke test performs a deterministic 16×16 null render and writes no output file.
- [x] FFprobe smoke test inspects a generated temporary WAV fixture and removes it afterward.
- [x] Blender smoke test performs a headless factory startup using a fixed internal expression.
- [x] Krita/OpenToonz report version-only status unless a stable documented headless smoke contract exists; do not claim full verification.
- [x] Timeout, nonzero exit, missing executable, version mismatch and secret-redaction cases fail safely.
- [x] All version/smoke subprocesses redirect HOME/USERPROFILE/APPDATA/XDG config/cache/temp paths and Blender-specific user directories into temporary directories removed after probing.
- [x] A post-install result gate requires SUCCEEDED, installation_performed=true and an exact dependency_id match before probing.
- [x] Windows/Linux × Python 3.10/3.12 tests and package builds pass.
- [ ] Run real smoke tests against approved target-machine FFmpeg, ffprobe, Blender, Krita and OpenToonz installations; CI uses mocked binaries and cannot replace workstation acceptance.

Evidence: PR #73 merged as `0da8997851a64d17a886105f5955091f84595f3b`; Python test run `50712588137` (Ubuntu Python 3.10/3.12 each 453 passed, 3 skipped; Windows Python 3.10/3.12 each 454 passed, 2 skipped); package build run `50712588200` passed all four Windows/Linux × Python 3.10/3.12 jobs.

Verification never installs software or accesses the network. Temporary fixtures and user-profile directories are removed after each probe.


## V2-1734 — Alternative tools and production-route decisions when dependencies are missing — pending CI

- [ ] Route catalog covers Python, FFmpeg, ffprobe, Krita, OpenToonz, Blender and Pillow with explicit supported/excluded capabilities.
- [ ] Default quality floor preserves required capabilities; reduced-quality and deferred-delivery policies are separate and must be selected explicitly.
- [ ] A 3D requirement cannot silently fall back to a 2D-only application.
- [ ] A missing OpenToonz route may propose Blender 2D workflow change only when the required capabilities are covered and Blender is confirmed available.
- [ ] Missing FFprobe may propose FFmpeg metadata fallback only when FFmpeg is confirmed available and caller accepts reduced metadata fidelity.
- [ ] Missing FFmpeg may only defer encoded delivery while retaining frame sequence/audio assets; no AI video-generation fallback is allowed.
- [ ] If no inventory override is supplied, CLI probes local tools using existing read-only detectors; unknown tool availability and malformed inventories fail closed.
- [ ] Every route includes limitations, quality impact, missing capabilities, user approval requirement and automatic_switch_allowed=false.
- [ ] No route installs, downloads or automatically switches software; automatic inventory detection may run bounded read-only version probes but never opens a production GUI/project or writes output.
- [ ] CLI returns nonzero when no safe route exists and never silently drops required capabilities.
- [ ] Windows/Linux × Python 3.10/3.12 tests and package builds pass.


## V2-1720/V2-1723 probe robustness on non-UTF-8 Windows code pages — verified on a zh-CN workstation

- [x] Shell and tool version probes return a version string when a native command writes the legacy console code page under Python UTF-8 mode (`cmd /c ver` on cp936).
- [x] Decoding never raises inside a subprocess reader thread; undecodable bytes are replaced, UTF-8 and ASCII output is unchanged.
- [x] Injected test runners may return `str` or `bytes`; probes decode both.
- [x] Local full suite on zh-CN Windows 11 completes without `PytestUnhandledThreadExceptionWarning` (497 passed, 4 skipped, 0 warnings).
- [ ] Windows/Linux × Python 3.10/3.12 CI and package builds pass (English-locale runners; cp936 behaviour is covered by the workstation run above).
- [x] Real FFmpeg 9.1 on the workstation: `ffmpeg` and `ffprobe` report `TEST_PASSED` through their documented `-version` flag and all eight encoders are probed; this build rejects `--version`.
- [x] Real bounded DNS/TCP probe (no payload): `api.github.com:443` and `pypi.org:443` REACHABLE; an unreachable `github.com:443` is reported as UNREACHABLE, not as reachable.
- [x] Real GPU probe on this workstation: NVIDIA GeForce RTX 2050, 4 GiB VRAM, driver 621.24 via nvidia-smi; backends reported as cuda=true, vulkan=true, rocm=false, directml=false.
- [ ] Real Krita, OpenToonz and Blender version/script/export probes: not installed on this workstation yet.

## V2-1735 Unified Production Task Engine — accepted on Windows and Linux workstations; local volumes only

- [x] A single task record supports task type, project, parent task, priority, lifecycle status, retry budget, worker lease, progress, checkpoint and audit history.
- [x] Generic tasks must be claimed by a worker before RUNNING; only the lease owner may complete or transition a running task. A real non-owner process made 9,600 heartbeat/checkpoint/claim/finish/cancel/retry attempts against running tasks on Windows and on Linux: zero succeeded and nothing changed.
- [x] Priority-based `claim_next` atomically selects one eligible task; default worker lease is 1,800 seconds (30 minutes), and heartbeats extend only a live lease. Twelve real worker processes claimed 1,200 tasks on each platform: every task claimed exactly once, zero claim races, zero lock waits over the busy timeout, and the serialized claim order never took a lower priority before a higher one.
- [x] Expired leases recover from persisted checkpoints; pending cancellation wins over lease recovery; stale workers cannot renew or checkpoint after expiry. Verified on wall-clock 10-second leases with concurrent recoverers: exactly one recovery per task, checkpoint and attempt retained, stale workers fenced out.
- [x] Retry is bounded by max_attempts; terminal states and invalid transitions are rejected.
- [x] Task events are append-only; malformed checkpoint payloads and non-finite progress are rejected.
- [x] Existing `tasks` rows and `Studio.create_task/update_task` remain compatible through an additive adapter; IDs and deliverables are preserved. A pre-upgrade database with 20,000 legacy rows opened in 1.09 s (Windows) / 0.99 s (Linux); the original table was unchanged, reopening never re-imports, and an interrupted migration resumes without duplicates.
- [x] FrameOps `get_job` and Inbetween `_snapshot` lazily register/synchronize specialized job status with canonical tasks while retaining domain checkpoints (unit and CI coverage for create/run/retry/cancel paths and upgrade-time legacy-job mapping; the workstation harness exercises the generic engine).
- [x] Listing is paged: `production-task-list` returns at most 200 tasks by default, so callers page with `--offset` or narrow with `--lease-owner`. Found by the workstation harness, which initially completed only 200 of 240 claimed tasks.
- [x] Windows/Linux × Python 3.10/3.12 CI and package builds pass (runs recorded in TEST-REPORT.md for the merged head).
- [x] Real multi-process lease/concurrency and upgrade-time migration pass on representative workstations: Windows 11 10.0.26200 (NTFS, Python 3.12.10, SQLite 3.49.1) and Linux (WSL2 Ubuntu 24.04.5, kernel 6.18, ext4, Python 3.12.3, SQLite 3.45.1); `tests/manual/acceptance_task_engine.py` reported 37/37 checks on each.
- [x] Network filesystem locking semantics: such volumes are reported as unsupported for multi-process leases rather than accepted. `storage_advisory` flags Windows remote drives and Linux nfs/cifs/9p/virtiofs mounts, sets `multi_process_leases_guaranteed: false` and logs one `network_storage_warning`. Verified against a real UNC path on Windows and real 9p mounts (`/mnt/c`, `/mnt/d`) in WSL2; the harness refuses to certify a shared folder.

**Boundary:** multi-process claiming and lease fences are supported only when the Studio database is on a local volume. Concurrent workers on network shares or virtual-machine shared folders are not supported and were not tested on physical NAS hardware.


## V2-1723, V2-1648/1649, V2-1736–V2-1741 — real Windows workstation acceptance (2026-12-24)

- [x] PR #76 and PR #77 merged into `main` (`1332e19`); combined local suite passed (`545 passed, 6 skipped, 0 warnings` under `PYTHONUTF8=1`).
- [x] Real Krita 5.3.5 (`D:\360\Krita\bin\krita.exe`): version probe `TEST_PASSED`, fixed OpenRaster top-to-bottom layer order (`Sketch → Ink → Color`), and verified yellow Ink strokes composite above opaque blue Color layers via CLI `--export`.
- [x] Real Blender 5.3.1 (`D:\360\Blender\blender.exe`): `verify_installed_tool("blender")` `VERIFIED`, read-only `inspect_blend`, and isolated working-copy headless `render_blend_frames` (120 frames, animated frame hashes differ, source `.blend` preserved).
- [x] Real FFmpeg 9.1 / ffprobe 9.1: `detect_tools` reports `TEST_PASSED` with 8 encoders probed; `verify_installed_tool` `VERIFIED`.
- [x] Hard AI video prohibition policy enforced across config loading, provider builders, and `ProductionTaskEngine.create`.
- [x] Unified Asset Library (`V2-1736`), three-tier Quality Pipeline (`V2-1737`), Visual Style System (`V2-1738`), four-perspective/five-dimension Review Model (`V2-1739`), and offline-first Voice Production (`V2-1740`) implemented with CLI and unit tests.
- [x] 10.0-second end-to-end sample (`V2-1741`) rendered using real Krita 5.3.5 + Blender 5.3.1 + FFmpeg 9.1: `640×360`, 24 fps, 240 frames, H.264/AAC, `duration=10.0s`, 321,144 bytes, SHA-256 `20e45b8b56f8a2a0085a7aff58e4154b0249da6636bde419fbb6fe951ebf41f9`, preflight passed, export 379 files, backup 381 files, restored 379/379 SHA-256 match.
- [ ] OpenToonz is not installed on this workstation; real `.tnz`/GUI workflow acceptance remains open.
