# AI Animation Studio 测试报告

## V0.2.0

- 自动化测试：30 passed（pytest）。
- 新增 4 项 OpenToonz 场景适配测试：读取场景元数据、拒绝危险 XML 声明/错误扩展名、生成映射计划并验证只读、拒绝缺失帧文件。
- 编译检查：`python -m compileall -q studio tests` 通过。
- CLI 冒烟：`python -m studio.cli --help` 通过；场景检查与映射计划命令通过临时样例文件验证。
- ZIP 完整性：构建后使用 `zipfile.testzip()` 验证。

### 测试边界

本轮没有安装或启动真实 OpenToonz。场景 XML 使用合成样例测试，不能视为 OpenToonz 官方场景文件的跨版本兼容性验收。映射计划仅生成 JSON，不修改 `.tnz` 文件，也不创建 OpenToonz 原生 level 文件。


## V0.2.5 OpenToonz scene parser safety — CI pending
- DTD/entity declarations are now checked across the entire input, bounded by the existing 64 MiB scene limit. This closes the gap where leading whitespace/comments could place declarations beyond the previous 1 MiB prefix scan.
- Mapping-plan output is prevented from overwriting the selected .tnz scene, manifest JSON, or any referenced source frame (including symlink-resolved aliases).
- Regression tests cover the late-DTD case and all three protected output targets.
- Status: implementation committed to feature/v0.2.5-opentoonz-scene-safety; current branch CI is pending.


## V0.2.5 PR #5 merge and CI evidence — 2026-12-15
- PR #5 merged to `main` at `7a897fcea511368cadd71cf1bd53e0996c99fa40`.
- PR-head run `49436498094`: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed. Ubuntu 3.10 and 3.12 each reported 91 passed, 1 skipped; both Windows jobs succeeded.
- Post-merge main run `49437003960`: Ubuntu 3.10 and 3.12 passed; Windows 3.10 and 3.12 were still in progress when this report was updated.
- No macOS CI was used. Real OpenToonz GUI compatibility and `.tnz` write/save automation are not covered by these synthetic parser tests.


## V0.2.6 AI in-between Provider — implementation and automated coverage (CI pending)

### Implemented modules
- `studio/providers.py`: OpenAI-compatible image editing adapter; multipart endpoint construction; two reference images; base64 response parsing; optional URL response restricted to an allow-list; API-key environment variable handling; response-size and image-signature validation.
- `studio/inbetween.py`: persisted in-between job/frame checkpoint lifecycle; endpoint SHA-256 snapshot checks; per-job POSIX/Windows process lock; atomic artifact writes; Pillow image decode/dimension checks; recoverable interrupted checkpoints; safe-boundary cancellation; failed-frame retry; human per-frame approval/rejection.
- `studio/db.py`: additive `inbetween_jobs` and `inbetween_job_frames` tables and indexes.
- `studio/cli.py`: provider check, create/run/retry/status/cancel/approve/reject CLI commands.
- Approved output is inserted transactionally into `frames`, `assets` and `asset_versions` as AI_DRAFT with SHA-256 version history. Generated-but-unreviewed or rejected frames are not inserted into the Shot frame table.

### New automated tests
- `tests/test_image_provider.py`: multipart endpoint, two reference images, base64 decoding, configuration/API-key guard, and untrusted URL host rejection.
- `tests/test_inbetween.py`: multi-call checkpoint execution, output metadata, per-frame approval/rejection, failed-frame retry, paused-project guard, source-keyframe tamper blocking, cancellation and output-hash tamper protection.
- Test doubles are used for the remote image service; no API key, paid API call or actual model output is used by CI.
- Required CI matrix: Ubuntu + Windows × Python 3.10 + 3.12. No macOS jobs.
- CI outcome: PR run `49440656217` completed successfully on all four jobs. Ubuntu/Python 3.10: 105 passed, 1 skipped; Ubuntu/Python 3.12: 105 passed, 1 skipped; Windows/Python 3.10: 106 passed; Windows/Python 3.12: 106 passed. No macOS jobs.

### Validation boundary
- Provider config check is offline-only and does not prove network reachability.
- The fake provider validates adapter contracts and lifecycle behavior, not model quality, temporal continuity, visual identity preservation, provider billing, network reliability or local GPU inference.
- Real provider/OpenToonz/Krita integration remains a separate manual acceptance gate.


## V0.2.6 PR #6 merge verification — 2026-12-15
- PR #6 was squash-merged: `9b9c4db2b0474178cbfb7f8c6c5a6f3e0a5d0983`.
- PR head `af0d0c751bd0f5f9a109039a5e4a25d8ffa254da`; run `49440656217` passed Ubuntu/Windows × Python 3.10/3.12.
- PR-head test totals: Ubuntu 3.10 and 3.12 each 105 passed / 1 skipped; Windows 3.10 and 3.12 each 106 passed.
- Post-merge main CI has not yet been confirmed. CI uses a fake image Provider; no real endpoint request, model quality, visual continuity, billing, or GPU inference was tested.

## Image Provider API redirect hardening — validation pending
- Authenticated `/images/edits` requests now reject HTTP redirects instead of following them. This prevents credentials and reference-frame multipart bodies from being sent to an unexpected redirect target.
- Added regression coverage for redirect rejection. Full four-cell CI is pending.


## V0.2.6 Provider redirect hardening — PR #7 merge and CI
- PR #7 merged at `8904ea263ec1540ec73dcc21b898015936631bab`.
- PR-head run `49441362909` passed all four Ubuntu/Windows × Python 3.10/3.12 jobs.
- Change: authenticated image-generation multipart API requests reject redirects; generated-image downloads remain governed by their separate allow-listed-host redirect policy.
- CI uses mocked HTTP responses. It verifies redirect rejection but does not prove real provider compatibility or model quality.
- Post-merge main CI is a separate pending verification.


## V0.2.6 PR #7 Provider redirect hardening — merged
- PR #7 head `5889892c9a1dfd573cb2ca504e5aa20fddc4b37f` squash-merged as `8904ea263ec1540ec73dcc21b898015936631bab`.
- Workflow run `49441362909`: Ubuntu/Python 3.10 and 3.12 each **106 passed, 1 skipped**; Windows/Python 3.10 and 3.12 each **107 passed**.
- Authenticated image-edit API requests now reject redirects. This verifies the redirect policy with mocked transport tests; it does not constitute a real endpoint/network test.
- The post-merge `push` workflow is tracked separately and must be checked independently.


## PR #8 image download redirect credential isolation — merged
- PR #8 squash-merged as `55efc0f1e11f53fe8450014f7d99986cf65127ee`.
- Latest PR-head run `49442267944`: Ubuntu/Python 3.10 and 3.12 each **108 passed, 1 skipped**; Windows/Python 3.10 and 3.12 each **109 passed**.
- Cross-origin allow-listed image download redirects strip Authorization, Proxy-Authorization and Cookie; redirect targets with embedded userinfo or invalid ports are rejected.
- Tests exercise urllib redirect request objects with mocked data; no real CDN/network integration was performed. Post-merge main CI remains a separate gate.


## V0.2.7 LLM Provider redirect hardening — PR #11 validation pending
- Authenticated `/chat/completions` requests now use a dedicated opener with the shared redirect-rejecting handler.
- Tests cover the configured endpoint, timeout, Authorization header, parsed response and redirect rejection.
- The earlier PR #9 head passed four CI jobs, but PR #8 advanced `main`, requiring this follow-up branch based on the merged tree; PR #11 full matrix is pending.
- No live LLM endpoint or production credential is used in CI.


## V0.2.7 approved AI frame → FrameOps → OpenToonz bridge — CI pending

### Implementation under test
- studio/inbetween_bridge.py creates a read-only frame-batch snapshot only when the full current Shot range exists and every AI in-between checkpoint is approved; snapshot fingerprint is bound to the source job ID.
- Snapshot frames reference existing Shot files; no frame row, FRAME asset or asset version is copied, removed, or re-registered.
- Manifest persists batch origin and per-frame AI provenance: job, prompt hash, provider/model/request ID, endpoint hashes, generated output SHA-256 and metadata sidecar SHA-256.
- A FrameOps verification job is created automatically. OpenToonz package creation and package verification both require a completed FrameOps job with every checkpoint VERIFIED.
- OpenToonz package manifest carries the original batch origin, FrameOps job ID and per-frame provenance.
- Snapshot rollback archives only metadata/previews; it does not remove source Shot frames or assets.

### New tests
- tests/test_inbetween_bridge.py: full approved AI frame flow, FrameOps gate, OpenToonz package provenance, package verification, idempotent snapshot/FrameOps job reuse, revoked-approval block, changed-endpoint block, active-package rollback guard, safe snapshot archive preserving source frames/assets, unapproved-job block and sidecar-tamper block.
- Full matrix pending: Ubuntu/Windows × Python 3.10/3.12; no macOS jobs.
- No real image service request or OpenToonz GUI operation is performed in CI.

### Test boundaries
- FrameOps validation confirms file path containment, byte hash and image dimensions; it does not evaluate animation smoothness.
- OpenToonz output remains a +extras package and mapping plan. The .tnz scene is not edited.
- Real OpenToonz load/exposure/save/reopen/playback and real model image quality require manual workstation acceptance.

### CI regression fixes and operational boundary
- Initial CI exposed lazy FrameOps schema initialization before the existing-job lookup; schema initialization is now explicit.
- Initial CI exposed a package-builder loop-variable bug that copied the final source frame's provenance onto every packaged frame; package creation now carries provenance alongside each verified source tuple.
- Snapshot rollback now blocks while its FrameOps verification job is READY, RUNNING or PAUSED; it is permitted after the verification job reaches a terminal state.
- All Shot frames, including endpoint keyframes, must be inside Studio project storage. The bridge is read-only and does not import or copy external source files.


## V0.2.7 PR #14 merge and CI evidence
- PR #14 merged to main at 85d9d9fb082d9192c88877cd32274469b5c95b05.
- PR-head Actions run 49446263160 passed Ubuntu/Windows × Python 3.10/3.12.
- Ubuntu 3.10: 116 passed, 1 skipped; Ubuntu 3.12: 116 passed, 1 skipped.
- Windows 3.10: 117 passed; Windows 3.12: 117 passed.
- CI uses fake image Provider output. It validates approval/provenance, FrameOps hash/dimension checks, OpenToonz package staging/verification and safe snapshot rollback; it does not establish real model visual quality or OpenToonz GUI compatibility.
- Post-merge main CI is a separate pending check.


## V0.2.7 Provider redirect hardening — PR #8 and PR #11 merged
- PR #8 merge `55efc0f1e11f53fe8450014f7d99986cf65127ee`; PR-head run `49442267944`: Ubuntu 3.10/3.12 each **108 passed, 1 skipped**; Windows 3.10/3.12 each **109 passed**.
- PR #11 merge `631caa94c236eae90a5fa362f91c624521f29556`; PR-head run `49443798549`: Ubuntu 3.10/3.12 each **110 passed, 1 skipped**; Windows 3.10/3.12 each **111 passed**.
- Post-merge main push run `49444290592` passed all four jobs: Ubuntu 3.10/3.12 each **110 passed, 1 skipped**; Windows 3.10/3.12 each **111 passed**.
- Image-download cross-origin redirects strip Authorization, Proxy-Authorization and Cookie; embedded URL credentials and invalid ports are rejected. Authenticated LLM `/chat/completions` requests fail closed on 3xx.
- Tests use mocked transports/fake responses; no live CDN redirect or real LLM endpoint was exercised.


## V0.2.7 LLM Provider response guardrails — PR #16 merged
- `OpenAICompatibleProvider.generate()` reads at most 4 MiB + 1 byte and rejects oversized JSON responses.
- `llm.timeout_seconds` must be finite, positive and <= 600 seconds; invalid values fail as `ProviderError`.
- HTTP error bodies and urllib connection reasons/URLs are not copied into task errors; only status and sanitized request ID may be exposed.
- Response schema is validated before extracting assistant content.
- Added tests for response-size limit, timeout boundaries (including huge integers, NaN and Infinity), HTTP body redaction, invalid response schema and URL/credential leakage prevention.
- PR #16 run `49448589902` passed all four jobs: Ubuntu 3.10/3.12 each **129 passed, 1 skipped**; Windows 3.10/3.12 each **130 passed**. No live LLM endpoint is called.


## V0.2.7 PR #16 merge and validation record
- Squash merge: `850d62d7072d464fabf4648415a91a21ec6a9a9e`.
- PR-head run `49448589902`: Ubuntu 3.10/3.12 each **129 passed, 1 skipped**; Windows 3.10/3.12 each **130 passed**.
- Post-merge main push run `49449072279` passed all four jobs: Ubuntu 3.10/3.12 each **129 passed, 1 skipped**; Windows 3.10/3.12 each **130 passed**.


## V0.2.7 LLM Provider retry policy — PR #18 merged
- Retry is opt-in: `llm.max_retries` defaults to 0 and is capped at 3, avoiding silent duplicate POST requests or unexpected provider charges.
- Only HTTP 429/500/502/503/504 are retried. Permanent 4xx errors, connection failures and timeouts are not retried.
- Exponential backoff is configurable (0–10 seconds base); numeric `Retry-After` is honored and capped at 30 seconds per wait.
- Regression tests cover 429 Retry-After, 503 exponential backoff, permanent HTTP errors, network errors and invalid retry configuration.
- PR-head run `49450096685` passed all four jobs: Ubuntu 3.10/3.12 each **142 passed, 1 skipped**; Windows 3.10/3.12 each **143 passed**. No live provider endpoint is called.


## V0.2.7 PR #18 merge and validation record
- Squash merge: `95332434f997669ada46e418b1306a731fb7abf6`.
- PR-head run `49450096685`: Ubuntu 3.10/3.12 each **142 passed, 1 skipped**; Windows 3.10/3.12 each **143 passed**.
- Post-merge main push run `49450766899` passed all four jobs: Ubuntu 3.10/3.12 each **142 passed, 1 skipped**; Windows 3.10/3.12 each **143 passed**.


## V0.2.7 approved AI in-between FrameOps/OpenToonz bridge — PR #14 merged

- PR #14 merged at `85d9d9fb082d9192c88877cd32274469b5c95b05`.
- PR-head CI run `49446263160` passed all four jobs: Ubuntu 3.10/3.12 each **116 passed, 1 skipped**; Windows 3.10/3.12 each **117 passed**.
- Post-merge main run `49446789328` was cancelled; a later main push run `49450766899` passed all four jobs (Ubuntu 3.10/3.12 each **142 passed, 1 skipped**; Windows 3.10/3.12 each **143 passed**), including the merged bridge tests.
- PR #15 was a stale duplicate of PR #14 and is closed without merge. A temporary rebase audit PR #19 was also closed after detecting that its branch would remove safeguards already present on main. No changes from #15/#19 were merged.
- CI uses fake Provider output and synthetic frames; live Provider behavior, visual continuity and OpenToonz GUI import/playback remain external acceptance.


## V0.2.8 Reference Asset Library — PR validation pending

- Added SQLite reference asset and immutable version-history tables with additive initialization.
- Added safe project-local file import, SHA-256 verification, atomic copy, duplicate-content detection, category/tag/status filtering, approval/archive lifecycle, explicit locking and append-only revision history.
- Added CLI commands for add/list/approve/archive/revise/lock.
- Added focused tests for storage integrity, idempotency, search filters, lifecycle gates, revisions, input limits and CLI parsing.
- Expected CI: Ubuntu/Windows × Python 3.10/3.12. Test counts and pass/fail results will be recorded only after GitHub Actions completes.
- Tests use synthetic byte files; no image visual quality, GUI browser or real art workflow is validated.


## V0.2.8 Reference Asset Library — PR #20 merged

- PR #20 squash merge: `d31e0efd3f9b63cbf15f0908cea19f28e76c0558`.
- PR-head workflow run `49456215558`: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- Ubuntu 3.10: **150 passed, 1 skipped**; Ubuntu 3.12: **150 passed, 1 skipped**.
- Windows 3.10: **151 passed**; Windows 3.12: **151 passed**.
- The test run covers the full existing suite plus reference asset import, hash integrity, idempotency, filtering, approval/archive, locking, immutable version history, revision and CLI parsing.
- No real image Provider, GUI asset browser, visual similarity, semantic search or OpenToonz/Krita GUI operation is validated by this run.
- Post-merge main push CI is tracked separately and has not yet been observed in the available run list.


## V0.2.9 Image specification validation — PR validation pending

- Added metadata inspection for PNG/JPEG/TIFF/WebP/BMP: canvas, pixel count, format, mode/color-space classification, bit depth, channels, alpha, animation frame count and ICC metadata.
- Added batch profile comparison, strict optional canvas/color/depth/alpha/ICC checks, and an explicit mixed-profile override.
- Quality-gate failure returns exit code 2; inspection and validation are read-only and do not convert source images.
- Added focused Pillow-generated regression tests, including 16-bit grayscale PNG and embedded sRGB ICC profile.
- CI is pending; test results will be recorded only from the completed Ubuntu/Windows × Python 3.10/3.12 Actions run.
- Generated fixture images do not replace real CMYK/TIFF/Krita/OpenToonz color-management interoperability and high-resolution performance acceptance.


## V0.2.9 Image specification validation — PR #21 merged

- PR #21 squash merge: 5a5b405b1c09008a1e1cde8f200ce1ee6b4e026b.
- PR-head workflow run 49457837254: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- Ubuntu 3.10: 161 passed, 1 skipped; Ubuntu 3.12: 161 passed, 1 skipped.
- Windows 3.10: 162 passed; Windows 3.12: 162 passed.
- The test run includes read-only metadata parsing, 16-bit grayscale PNG depth detection, ICC profile fingerprint/description, alpha and canvas mismatch checks, mixed-profile policy and CLI quality-gate exit behavior.
- No real CMYK/TIFF production artwork, Krita/OpenToonz GUI color conversion or production-resolution memory benchmark was exercised.
- Post-merge main push CI is recorded separately from PR-head merge validation.


## V0.3.0 Shot-level reference bindings — CI pending

- Added SQLite-backed Shot/reference associations with strict same-project, approved-only and category-to-usage constraints.
- Added one-primary-reference-per-Shot-and-usage uniqueness, binding/unbinding, primary switching, listing and deterministic approved-only manifest generation.
- Added audit events and immutable source asset behavior; archive removes the asset from active manifests and releases its primary slot.
- Added CLI parser and service/database tests for cross-project rejection, unapproved assets, category mismatch, duplicate binding, primary selection, archive behavior, unbinding and manifest fingerprint stability.
- CI results will be recorded from the final PR-head Ubuntu/Windows × Python 3.10/3.12 matrix only.
- The structured manifest is not yet uploaded or injected into a live image-generation Provider request; no model consistency score is claimed.


## V0.3.1 — Shot reference conditioning (PR CI pending)

- Added immutable per-job snapshots for the approved Shot references attached at job creation.
- Revalidates approval status, asset version/path/size/SHA-256, project-contained storage and PNG/JPEG/WebP signatures before provider requests.
- Sends up to four approved Shot references plus the two temporal endpoint keyframes (six image inputs total) through the existing multipart image_field_name.
- Records the reference manifest fingerprint and structured provenance in every generated frame sidecar and audit event.
- Metadata remains provenance data and is not interpolated into the model prompt.
- Automated tests cover injection, tamper/revision blocking, over-limit rejection, multipart limits and byte-sniffed MIME.
- Real multi-image endpoint compatibility and visual consistency remain manual acceptance; no API credentials are used in CI.


## V0.3.1 — Shot reference conditioning — PR #27 merged

- PR #27 squash merge: `e9a6d013f0e3b2ea1804fbe11d1d5010ec196842`.
- PR-head workflow run `49463863419` passed all four Ubuntu/Windows × Python 3.10/3.12 jobs.
- Ubuntu 3.10: **180 passed, 1 skipped**; Ubuntu 3.12: **180 passed, 1 skipped**.
- Windows 3.10: **181 passed**; Windows 3.12: **181 passed**.
- Coverage includes approved Shot reference snapshotting, project-local path and symlink checks, byte-signature validation, size/SHA-256 integrity, archive/revision invalidation, maximum reference count, multipart six-image cap and per-frame provenance.
- The suite uses fake providers; real endpoint multipart compatibility, visual conditioning quality and production billing were not exercised.
- Post-merge main push run `49464591847` is tracked separately.


## V0.3.2 — Shot continuity audit (PR validation pending)

- Added read-only adjacent-frame visual audit using 64-bit perceptual hash and normalized 32×32 grayscale pixel MAE.
- Reports missing frame numbers, registered-vs-actual dimension mismatches, duplicate candidates and abrupt visual-change candidates.
- Thresholds are explicit and validated; the command never modifies source frames or blocks exports.
- Rejects symlink frame paths and images exceeding the 100 MP decode limit.
- Synthetic Pillow tests cover duplicate frames, abrupt changes, missing frames, dimension mismatch, invalid thresholds and invalid image payloads.
- This is a heuristic visual-change report, not semantic character/action understanding. Real art-team threshold calibration remains manual.


## V0.3.2 — Shot frame continuity audit — PR #28 merged

- PR #28 squash merge: `10eb152ceae3fbe215a61f631fd253fef2277b08`.
- PR-head workflow run `49465178935` passed all four jobs:
  - Ubuntu Python 3.10: **196 passed, 1 skipped**.
  - Ubuntu Python 3.12: **196 passed, 1 skipped**.
  - Windows Python 3.10: **197 passed**.
  - Windows Python 3.12: **197 passed**.
- Added a read-only adjacent-frame audit based on 64-bit DCT perceptual hash and normalized 32×32 grayscale pixel MAE.
- Reports missing/out-of-range frame numbers, registered-vs-actual dimension mismatches, possible duplicates and abrupt visual changes; CLI command: `shot-continuity-audit`.
- Validates thresholds, rejects symlink frame paths and bounds file bytes/decode pixels. Does not alter frames or block exports.
- Synthetic Pillow tests cover duplicates, abrupt changes, missing frames, dimension mismatch, symlink and invalid-image rejection, threshold validation and CLI parsing.
- Post-merge main push run `49465758748` was queued at documentation update time; its result is tracked separately.
- This heuristic is not semantic continuity understanding; real sequence threshold calibration and review of intentional cuts/flashes/fast motion remain manual.


## V0.3.3 — Persistent animation quality review workflow

- Added SQLite-backed quality review findings and append-only decision events, linked to project and Shot.
- Converts continuity audit signals into deduplicated OPEN review candidates for possible duplicates, abrupt visual changes, missing frames, dimension mismatches and out-of-range frames.
- Human decisions: ACCEPTED, REJECTED, RESOLVED and WAIVED. Reviewer identity is mandatory; rejection/waiver requires a note; closed findings cannot be silently overwritten.
- Added CLI create/list/decide/history commands and tests for deduplication, required reviewer/note, decision transitions, filters and immutable source-frame count.
- Automated detection only creates candidates. It does not claim semantic identity/action understanding, alter frames or automatically approve output.
- PR CI and post-merge CI results are recorded only after GitHub Actions completes.


## V0.3.3 — PR #29 merged

- PR #29 squash-merged to main at `f447bbba2b843ccc10be9e4cb074b33c70f82045`.
- PR-head workflow run `49466875209`: all four jobs passed (Ubuntu/Windows × Python 3.10/3.12).
- Added SQLite-backed human quality review, candidate deduplication, reviewer decisions and decision history.
- Added CLI create/list/decide/history and tests for deduplication, review constraints, decision transitions and immutable frame inventory.
- Follow-up hardening: SQLite triggers now prevent UPDATE/DELETE of quality review event history.
- Post-merge main push CI is tracked separately and is not inferred from PR-head CI.


## V0.3.4 — Temporal luminance flicker candidates

- Added a three-frame isolated luminance-spike heuristic using sampled 32×32 grayscale means.
- Requires neighboring frames to be close in mean luminance while the center frame deviates by the configured threshold (default 0.20; accepted range 0.05–0.80).
- Reports frame triplet and luminance evidence; adds `POSSIBLE_TEMPORAL_LUMINANCE_FLICKER` flag.
- Integrates candidates into the persistent human review queue as `POSSIBLE_LUMINANCE_FLICKER`.
- Tests cover isolated flash-like spike, gradual ramp non-detection, invalid thresholds, CLI options and review queue integration.
- This is a coarse global-luminance heuristic, not semantic judgment; intentional flashes may be flagged and localized/color-only flicker may be missed.
- PR CI results are pending and must be recorded after all four matrix jobs finish.


## V0.3.4 — PR #30 merged

- PR #30 squash merge SHA: `562c3874f8615e35c6a0546e7605c51cd42d7cd9`.
- PR-head Actions run `49468043479`: all four jobs passed — Ubuntu and Windows, Python 3.10 and 3.12.
- Added a three-frame global grayscale luminance-spike heuristic and configurable CLI threshold.
- Flicker candidates are persisted in the human quality-review queue with frame-triplet evidence; detection remains read-only.
- Known limitations: intentional flashes can be flagged; local-region and color-only flicker can be missed. Real footage calibration remains outstanding.
- Post-merge push run `49469117480` was in progress when this report was updated; its result is not inferred from PR CI.


## V0.3.5 — color drift and localized flicker (PR validation pending)

- Added frame-wide RGB chroma drift detection using 32×32 sampled channel means with neutral-gray component removed.
- Added localized transient luminance detection on a 4×4 grid over consecutive frame triplets; excludes events affecting at least half the tiles to avoid duplicating global flash candidates.
- Added candidate categories `POSSIBLE_COLOR_DRIFT` and `POSSIBLE_LOCALIZED_FLICKER` to persistent human review.
- Added threshold validation, CLI parser, equal-luminance chroma-shift, neutral-gray brightness-change exclusion and localized-spike tests.
- Updated detector provenance label to `continuity-v3`.
- PR CI has not yet completed; no pass claim is made.


## V0.3.5 — initial implementation CI results

- Code head `4580c0729d25ba67269cbb425d86d4b38798a5b4`, run `49469746772`: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- Ubuntu Python 3.10: 221 passed, 1 skipped; Ubuntu Python 3.12: 221 passed, 1 skipped.
- Windows Python 3.10: 222 passed; Windows Python 3.12: 222 passed.
- Main push run `49469202795` for the V0.3.4 merge/docs baseline: all four matrix jobs passed.
- Documentation was then synchronized with the verified results; the updated PR head must complete a fresh four-cell CI run before merge.


## V0.3.5 — color drift and localized flicker (PR #31 merged)

- PR #31 merged to `main`: `7d32fb495d5ad6d903c5d04ff693c383c06d5888`.
- Final PR-head workflow run `49470352499`: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- Ubuntu Python 3.10: 221 passed, 1 skipped; Ubuntu Python 3.12: 221 passed, 1 skipped.
- Windows Python 3.10: 222 passed; Windows Python 3.12: 222 passed.
- Coverage includes near-equal-luminance chroma shift, neutral-gray brightness exclusion, localized three-frame spike, threshold validation, CLI options and persisted review provenance.
- Post-merge main push run `49470930688` was queued at the time of this update; its result must be checked independently.
- Real footage calibration and semantic identity/pose evaluation remain manual/future acceptance.


## V0.3.6 — visual reference descriptor (implementation in progress)

- Added studio/visual_descriptors.py: provider protocol, built-in 4×4 RGB layout + per-channel histogram descriptor, normalized feature validation and mean absolute distance.
- The audit uses approved, Shot-bound primary character/prop/style references only; reference path, byte size and SHA-256 are revalidated before descriptor extraction.
- Added persistent quality-review integration with evidence containing reference ID/version/hash, provider/version, frame number, normalized distance and threshold.
- Added CLI quality-review-visual-create and tests for candidate detection, identical-image exclusion, review deduplication, tamper rejection, parameter validation and CLI parsing.
- This is a color/layout heuristic, not semantic recognition of character identity, clothing, pose or prop category.
- Status: tests have been authored but have not yet been executed in CI. No pass claim is made.


### V0.3.6 initial PR-head CI run

- Run 49472299833 on the initial implementation head: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- Ubuntu Python 3.10 and 3.12: 237 passed, 1 skipped each.
- Windows Python 3.10 and 3.12: 238 passed each.
- Initial run exposed Pillow Image.getdata deprecation warnings. The implementation was updated to use RGB byte buffers, reject symlinked reference directories, and test injected provider validation.
- A fresh four-cell CI run is required for the latest code and documentation head; the initial run is not treated as final merge evidence.


## V0.3.6 — visual reference descriptor (PR #32 merged)

- PR #32 squash-merged to main at bd114e1c511130b1dacf7ed75424c884a0991874.
- Final PR-head workflow run 49473068521: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- Ubuntu Python 3.10: 239 passed, 1 skipped; Ubuntu Python 3.12: 239 passed, 1 skipped.
- Windows Python 3.10: 240 passed; Windows Python 3.12: 240 passed.
- Coverage includes built-in descriptor stability/range, different-image candidate generation, identical-image exclusion, injected provider contract, invalid-vector rejection, review queue deduplication, reference size/hash tampering, threshold/max-frame validation and CLI parsing.
- Follow-up removed Pillow Image.getdata deprecation warnings and added symlinked reference-directory rejection before the final CI run.
- Post-merge main push run 49473757448 was queued after merge and must be checked independently.
- The built-in descriptor is a color/coarse-layout heuristic only. Semantic character/clothing/pose recognition and real footage calibration are not claimed.


### V0.3.6 post-merge main push CI

- Merge commit push run 49473757448 was cancelled by the subsequent documentation commits.
- Latest main documentation commit push run 49473857986 completed successfully: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- Windows Python 3.10 and 3.12 each reported 240 passed; Ubuntu jobs also completed successfully.


## V0.3.7 — HTTP visual embedding Provider（PR #33 merged）

- Added an opt-in HTTPVisualEmbeddingProvider with a documented JSON image-input contract; it is not advertised as compatible with text-only embedding APIs.
- Network upload remains disabled by default. CLI requires provider selection, endpoint/model values, and explicit --allow-network-upload.
- Security controls: HTTPS except loopback HTTP, no URL credentials/query/fragment, no redirects, 1–120 second timeout, 8 MiB image limit, 4 MiB response limit, restricted image MIME types, bounded numeric vectors and cosine-distance validation.
- Error output excludes response bodies, API keys and endpoint URLs. Evidence records provider/model version, sanitized request IDs, reference version/hash, frame SHA-256 and normalized cosine distance.
- Added mocked request tests for payload, opt-in, endpoint policy, timeout, image/response bounds, redaction, malformed vectors, redirect rejection and CLI flags.
- No real network request, model call, image upload or paid inference is performed in CI. Latest branch CI is required before merge.

### V0.3.7 merge verification

- PR #33 squash-merged at d21c26bc3e839a31c9be45090a3481f08e5e8786 on 2026-12-15.
- PR-head workflow run 49475425120: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- Ubuntu Python 3.10: 263 passed, 1 skipped; Ubuntu Python 3.12: 263 passed, 1 skipped.
- Windows Python 3.10: 264 passed; Windows Python 3.12: 264 passed.
- Post-merge main push run 49476181279 was in progress when this documentation update began; verify the latest main documentation commit push run after docs commits. Do not report a canceled/superseded run as passed.

## V0.3.8 — Scene/environment reference audit（CI pending）

- Add approved Shot environment references to the visual similarity audit.
- Emit POSSIBLE_SCENE_ENVIRONMENT_DRIFT while retaining reference usage, asset identity and descriptor provenance.
- Preserve one primary reference per usage; if no primary exists, use the highest-priority (weight-sorted) approved reference. Archived references are excluded.
- Add tests for scene reference inclusion, archived exclusion, primary selection, human-review persistence and de-duplication.
- Detection remains descriptor similarity, not a judgement of intended camera motion, lighting, weather, depth of field or scene direction. Real footage calibration remains manual.

### CI timing guard adjustment

- Windows Python 3.10 run 49476495690: 266 passed; the existing 500-frame synthetic performance baseline measured 66.22s against a 60s Windows hosted-runner ceiling.
- Raised only the Windows CI timing ceiling to 90s to tolerate hosted-runner variance; Ubuntu remains 30s. This changes a test guard, not FrameOps runtime behavior. Full matrix rerun required.


## V0.3.8 — scene/environment reference audit (PR #35 merged)

- PR #35 squash-merged to main at ca8af7ec2a26af490eff53fccbd4dc98bd41e9b6.
- Final PR-head workflow run 49477846944: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- Ubuntu Python 3.10 and 3.12: 266 passed, 1 skipped each.
- Windows Python 3.10 and 3.12: 267 passed each.
- Tests cover approved environment reference inclusion, archived reference exclusion, primary-reference selection over supporting references and human-review queue deduplication.
- Initial run 49476495690 exposed an existing Windows 3.10 synthetic 500-frame FrameOps timing ceiling: 66.22s exceeded the 60s CI threshold. The Windows-only CI ceiling was adjusted to 90s (not a production throughput claim); final run 49477846944 passed.
- Post-merge main push run 49478905320 was queued after merge and requires separate confirmation.


## V0.3.9 — pose/keypoint sidecar continuity audit (implementation in progress)

- Added studio/pose_audit.py to validate adjacent per-frame JSON sidecars; no image-based pose inference is claimed.
- Sidecars bind schema/provider/model version and normalized keypoint coordinates/confidence to the exact frame SHA-256.
- Added adjacent-frame mean normalized keypoint displacement and three-frame midpoint deviation candidates.
- Added read-only CLI audit and persistent human-review queue integration with deduplication.
- Added tests for discontinuity, jitter, missing sidecars, stale frame hashes, provider/model consistency, invalid coordinates, option validation, review persistence and CLI parsing.
- Status: tests authored but not yet run in CI. Real pose-estimator integration and animation footage calibration remain manual/future acceptance.


## V0.3.9 — pose/keypoint sidecar continuity audit (PR #39 merged)

- PR #39 squash merge: `b0711e3a3e6732362bc821a8c2228f2efa7d14fd`.
- PR-head workflow run `49482906787`: all four matrix jobs succeeded.
- Ubuntu Python 3.10: 285 passed, 1 skipped (19.67s); Ubuntu Python 3.12: 285 passed, 1 skipped (16.81s).
- Windows Python 3.10: 286 passed (238.89s); Windows Python 3.12: 286 passed (280.54s).
- Coverage includes strict bounded sidecar schema, frame SHA-256 binding/stale annotation rejection, provider/model consistency, normalized finite keypoints/confidence, adjacent-frame discontinuity, three-frame jitter, missing annotations, deduplicated human-review persistence and CLI parsing.
- Post-merge main push run `49483722296` was queued at merge time; final documentation commit requires its own main push CI confirmation.
- No real pose model inference or real-footage calibration is claimed; these remain manual acceptance items.


## V0.4.0 — cross-Shot continuity profiles (PR #40 merged)

- Added project-scoped reusable profiles that capture approved reference bindings from a source Shot or accept individual approved references.
- Profile entries retain reference asset IDs and usage/primary/weight/notes; they do not duplicate source files.
- SQLite constraints enforce project ownership, approved status, category/usage compatibility and one primary reference per usage.
- Applying a profile to another Shot is idempotent. Existing bindings are preserved; primary conflicts default to supporting references. `--replace-primary` explicitly promotes/replaces primary bindings.
- Archived entries remain visible as unavailable and are skipped on application.
- Added CLI and regression tests for capture/apply, project boundaries, approval gates, archive behavior, primary conflicts/replacement, idempotency, deletion and direct database constraint enforcement.
- PR #40 head CI run `49484989673` passed all four jobs: Ubuntu Python 3.10/3.12 each 296 passed, 1 skipped; Windows Python 3.10/3.12 each 297 passed. Real production workflow and team naming/permissions remain manual acceptance.


## V0.4.1 — continuity profile application preview (PR #41 merged)

- PR #41 squash merge commit: `c7cfab86ec8db63b76b5b1b9ee0df3d6bd9562a6`.
- Final PR head `13379236f810107b7d3d59d95429dca1bb673737`, workflow run `49487776432`: all four Ubuntu/Windows × Python 3.10/3.12 jobs succeeded.
- Ubuntu Python 3.10 and 3.12: 299 passed, 1 skipped each.
- Windows Python 3.10 and 3.12: 300 passed each.
- Preview classifies additions, primary promotions, existing bindings, unavailable assets and primary conflicts without mutating Shot bindings or audit events.
- Explicit `--replace-primary` preview lists both the promoted profile reference and the target primary reference that will be demoted.
- Regression tests cover read-only behavior including unchanged audit-event count, cross-project rejection, invalid options, archived assets, primary conflict and promotion/replacement planning.
- V0.4.0 post-merge main push run `49486280581` also passed all four jobs: Ubuntu Python 3.10/3.12 each 296 passed, 1 skipped; Windows Python 3.10/3.12 each 297 passed.
- Real production workflow and team approval/naming validation remain manual acceptance; CI uses synthetic test projects and does not prove real-world art workflow usability.



## V0.4.2 — continuity profile revision history (in progress)

- Added an append-only revision table for continuity profiles. Each profile creation/add/remove operation records a deterministic JSON snapshot with a monotonically increasing revision number, reason, timestamp and SHA-256.
- Added revision list and exact-revision retrieval APIs. Retrieval recomputes the digest and rejects a mismatched snapshot rather than reporting it as verified.
- Added CLI commands: `continuity-profile-history PROFILE_ID` and `continuity-profile-revision PROFILE_ID REVISION`.
- Added tests for revision numbering, historical snapshot stability after later edits, archive/revise lifecycle snapshots (including cleared primary status and new asset version/hash) and CLI parsing. Profile create/add/remove and asset archive/revise operations share one SQLite transaction with their corresponding snapshots.
- Test execution: not yet run in this environment. PR-head Ubuntu/Windows × Python 3.10/3.12 CI is required before merge.
- Limitation: snapshots provide traceability, not restore/diff or concurrent-edit conflict handling. Deleting a profile cascades its revision history in accordance with the existing explicit profile-delete behavior.


## V0.4.2 — continuity profile revision history (PR #42 merged)

- PR #42 squash merge commit: `db51d7592ece0348ccec1549d6a94bc26036bf66`.
- Final PR-head workflow run `49491989483` passed all four matrix jobs:
  - Ubuntu Python 3.10: 303 passed, 1 skipped.
  - Ubuntu Python 3.12: 303 passed, 1 skipped.
  - Windows Python 3.10: 304 passed.
  - Windows Python 3.12: 304 passed.
- Coverage includes immutable snapshot creation, deterministic SHA-256 verification, revision numbering, history retrieval, profile create/add/remove atomicity, asset archive/revise atomicity, archived primary flag normalization and CLI commands.
- Post-merge main push run `49493315791` is running; its result is tracked separately.
- Real project workflow and team usage remain manual acceptance. Revision restore/diff and concurrent-edit conflict handling are not included.


## V0.4.3 — continuity profile revision diff (implementation in progress)

- Added a read-only diff API that verifies both revision SHA-256 digests before comparing snapshots.
- Matches reference entries by asset ID and reports deterministic added, removed and field-level changed values.
- Includes CLI `continuity-profile-diff PROFILE_ID FROM_REVISION TO_REVISION`.
- Regression tests cover added/removed references, asset version/hash/status changes, invalid or missing revisions and CLI parsing.
- PR-head Ubuntu/Windows × Python 3.10/3.12 CI is pending; no local test execution is claimed.
- Diff does not restore revisions or mutate profiles, assets or Shot bindings.


## V0.4.3 — continuity profile revision diff (PR #43 merged)

- PR #43 squash merge commit: `3ef7eddd0aced61054567ad7ee674f2e9cff2682`.
- Final PR-head workflow run `49494796968`: all four Ubuntu/Windows × Python 3.10/3.12 jobs passed.
- Coverage includes SHA-256 verification of both revisions, deterministic added/removed/changed reference reporting, field-level before/after values, invalid/missing revision handling and CLI parsing.
- Main push run `49493832950` for the preceding main documentation commit completed successfully in all four matrix jobs. The post-merge commit requires separate CI confirmation.
- Representative real-project output readability remains manual acceptance; no restore/rollback or Shot/profile mutation is implemented.


## V0.4.4 — continuity profile revision restore (implementation)

- Added an atomic restore operation for a SHA-256-verified historical profile snapshot.
- Restore requires each historical asset to still exist in the same project, remain APPROVED, and exactly match the historical version and SHA-256. Stale, archived, draft, missing, or cross-project references reject the entire operation.
- Successful restore replaces only the profile metadata and reference set, then appends a new immutable revision with reason restored_from_revision:N and an audit event. It never rewrites prior revisions or restores asset files / Shot bindings.
- CLI: continuity-profile-restore PROFILE_ID REVISION.
- Added tests for restore success, append-only history, integrity retention, stale-asset atomic rejection and CLI parsing.
- PR CI is pending; no test pass is claimed until the Ubuntu/Windows × Python 3.10/3.12 matrix completes.



## V0.5.0 — optimistic concurrency guards for continuity profiles

- Added an optional `expected_revision` token to profile reference add/remove and historical revision restore.
- The expected revision is checked after acquiring SQLite's `BEGIN IMMEDIATE` write lock and before any profile mutation. A stale token raises a clear conflict error and the transaction performs no partial update.
- Added CLI `--expected-revision` to `continuity-profile-add`, `continuity-profile-remove` and `continuity-profile-restore`. Omitting it preserves backward compatibility; concurrent clients should always supply the revision they last read.
- Added regression coverage for successful version-guarded writes, stale add/remove/restore rejection, unchanged references after rejected writes and invalid expected-revision types/ranges.
- PR CI is pending. No cross-platform pass is claimed until all four Ubuntu/Windows × Python 3.10/3.12 jobs complete.
- Real shared-workspace multi-operator contention remains manual acceptance; SQLite locking is exercised by the transaction path but hosted unit tests do not simulate production network filesystems.


## V0.6.0 — Desktop workbench

Tkinter entry point, project/shot/batch/task/asset/frame/review panels, pause/takeover controls and human review actions were added. PR and post-merge CI passed Ubuntu/Windows × Python 3.10/3.12. Interactive DPI/theme and local image-format behavior remains manual acceptance.


## V0.7.0 — Image quality audit

Added read-only blank-frame and blur heuristics, 100 MiB/100 MP limits, symlink rejection, threshold validation, CLI wiring and synthetic tests. CI tests use generated images only; no animator-calibrated production thresholds are claimed.


## V1.0.0 project preflight

Read-only project checks cover SQLite integrity/foreign keys, project/task states, asset existence/hash, declared Shot frame coverage, frame existence, and open review findings. Synthetic tests verify warnings and no audit-event mutation. External software and release-package behavior remain unverified by this feature.


## V1.0.0 verified project archive

Added deterministic file inventory with per-file SHA-256, ZIP CRC verification, archived payload hash revalidation, symlink/path containment rejection, file/count limits and atomic output replacement. Synthetic tests verify contents and manifest. Does not constitute full-video rendering or database backup.


## V1 FFmpeg Shot 渲染

新增 `render-shot` CLI，渲染 Shot 已登记帧，校验帧连续性、项目目录边界与尺寸一致性，并生成带 SHA-256 的交付报告。CI 覆盖参数构造与报告生成；需在安装 FFmpeg 的目标系统另行验收实际编码器与播放兼容性。


## V1 备份/恢复和安装包

增加 SQLite 在线一致性备份、SHA-256 文件清单、ZIP CRC 验证和安全恢复；归档恢复前验证路径、大小、哈希、SQLite integrity 与 foreign keys。CI 工作流在 Ubuntu、Windows、macOS 构建 Python wheel/sdist 并启动 CLI。矩阵结果待本分支运行后记录。


## V1.0.0 backup and package CI results

- PR #61 merge SHA `1121457dd2144c548e862393f1b0074aedc6a5d5`.
- Test workflow run `49677132706`: Ubuntu/Windows × Python 3.10/3.12, all four jobs passed.
- Package workflow run `49677132901`: Ubuntu/Windows/macOS × Python 3.10/3.12 completed successfully across all six jobs. macOS Python 3.10 completed in matching workflow run `49674824587`; the other five combinations completed in run `49677132901`.
- Package jobs build wheel/sdist, run Twine metadata checks, install the wheel and invoke both CLI help commands.
- These are CI and packaging checks; no actual macOS GUI animation workflow or Krita/OpenToonz/Blender rendering was tested.


## V1.0.0 Skill 完善、音视频渲染与 Windows 实机验证（2026-12-17）

- `python -m compileall -q studio tests`：通过。
- `python -m pytest -q`（Windows Python 3.12.16）：**328 passed, 1 skipped**（95.69s），包含真实 FFmpeg/ffprobe 渲染集成测试（`tests/test_rendering_integration.py` 中的无音轨与 WAV 音轨+CRF 测试）及音频路径越界/CRF 校验测试。
- GitHub Actions `Python tests` run `50044825313`（Ubuntu/Windows × Python 3.10/3.12 四格全绿）与 `Build installable packages` run `50044825315`（Ubuntu/Windows/macOS × Python 3.10/3.12 六格全绿）全部通过。
- 独立虚拟环境构建 `ai_animation_studio-1.0.0-py3-none-any.whl`（150,789 字节）与 `ai_animation_studio-1.0.0.tar.gz`（222,237 字节），Twine 检查通过，安装后执行 `aianim --version`、`aianim --help`、`aianim-workbench --help`、24 帧 1280×720 H.264+AAC MP4 实机渲染（1.0s，23,663 字节，SHA-256 `a768bf0eba7156814393e67748a7568ecb1e2f3f7c65ad85b9a540411a6ef912`）、`project-preflight`、`project-export`（28 文件）、`backup-create`（30 文件）及 `backup-restore` 全量项目文件 SHA-256 比对均通过。


## 2026-12-19 — Architecture optimization and Environment Bootstrap documentation update

- Scope: documentation-only update on branch docs/v2.0.0-complete-development-plan.
- Updated SKILL.md to version 1.1.0 with mandatory environment inventory, dependency planning, safe auto-install policy, platform package-manager guidance, post-install smoke tests and honest local-execution boundaries.
- Added V2.0.0 Chapter 27 defining the ten approved architecture consolidations and tasks V2-1719 through V2-1741.
- Updated HANDOVER and ACCEPTANCE to distinguish approved plans from implemented product capabilities.
- Confirmed the V2 plan still explicitly prohibits AI video-generation model registration/configuration/exposure/calls; traditional DCC rendering and FFmpeg assembly remain allowed.
- Product code changes: none.
- Local environment detection/install performed: no; this cloud repository operation cannot inspect or install software on the user's PC.
- Automated tests/CI for this documentation-only change: not run in this update. Do not treat this record as a passing test result.
- Remaining: implement Environment Bootstrap in code, add safe installer adapters and tests, migrate task/asset/quality/style/voice modules incrementally, then run CI and clean-machine acceptance.


## 2026-12-20 — Scene Composition Intelligence documentation update

- Scope: documentation/Skill-only update on `docs/v2.0.0-complete-development-plan`.
- Updated `SKILL.md` to 1.2.0 with mandatory scene-context analysis, population planning, anti-shortcut constraints, environment-space completeness, multi-angle continuity and scene-composition review.
- Added V2.0.0 Chapter 28 and tasks V2-1742 through V2-1781 (40 tasks), including data contracts, population density/role planning, environment layout, visual audits, targeted rework and workplace-scene acceptance.
- Updated V2 release requirements, HANDOVER and ACCEPTANCE to keep the new capability explicitly planned until implementation and sample acceptance.
- Product code changes: none.
- Animation/sample output: none.
- Automated tests/CI: not run; this documentation-only update is not test evidence.
- Current product status: V1.0.0 baseline; the new Scene Composition Intelligence system is planned, not implemented.


## 2026-12-20 — Professional software ecosystem and deep creative direction documentation update

- Scope: documentation/Skill-only update on `docs/v2.0.0-complete-development-plan`.
- Updated `SKILL.md` to 1.3.0 with a broad V2 tool matrix, advanced per-application Skill Pack requirements, evidence-based L0–L4 levels, cross-app interchange and default DEEP_CREATIVE policy.
- Added Chapter 29 with tasks V2-1782 through V2-1831 (50 tasks) for Three.js/Babylon.js, Unreal/Unity/Godot, Houdini/Blender/Maya/Cinema 4D, 2D animation, compositing, editing, audio and interoperability.
- Added Chapter 30 with tasks V2-1832 through V2-1851 (20 tasks) for divergent creative exploration, design bibles, independent critique and anti-shortcut quality gates.
- Updated HANDOVER, ACCEPTANCE and README to distinguish V2 targets from current V1.0.0 implementation.
- Product code changes: none. Software installs/connections: none. Animation sample: none.
- Automated tests/CI: not run; this documentation-only change is not test evidence.


## 2026-12-20 — Online Asset Intelligence documentation update

- Scope: documentation/Skill-only update on `docs/v2.0.0-complete-development-plan`.
- Updated `SKILL.md` to 1.4.0 with mandatory multi-source online asset discovery, asset states, per-item licensing, download approvals, quarantine/security validation, software import and provenance.
- Added Chapter 31 and tasks V2-1852 through V2-1891 (40 tasks), covering Poly Haven, ambientCG, Sketchfab, Openverse, Freesound, Adobe Stock and later provider candidates.
- Added restrictions for CC license variants, paid assets, credentials, login/paywall/DRM bypass and untrusted asset packages.
- Product code changes: none. Online assets downloaded/imported: none. Automated tests/CI: not run; this is not test evidence.


## 2026-12-20 — Environment Bootstrap / install-plan dry-run CI update

- PR #64 current branch includes unified Environment Bootstrap report/CLI, runtime and hardware inventory, tool/dependency inventory, and the new `aianim install-plan` read-only planner.
- Install-plan tests assert no install command/package ID is guessed, no installation/system mutation occurs, unsupported platforms are rejected, and optional dependency selection is deterministic.
- Earlier PR-head run 50636221437: Ubuntu Python 3.10/3.12 passed (338 passed, 3 skipped each); Windows Python 3.12 had 338 passed, 2 skipped and 1 failed because the Linux memory-probe fixture monkeypatched `os.sysconf` without allowing the attribute to be absent on Windows. Windows Python 3.10 was canceled when a newer run superseded it.
- The fixture has been corrected. A new CI run was triggered by subsequent commits; do not claim success until all four Python matrix jobs and package jobs complete.
- No local pytest execution is claimed (repository container cannot resolve github.com). No real network target, GPU backend, Krita/OpenToonz/Blender install or actual user-machine install has been validated.


## 2026-12-21 — Environment Bootstrap PR #64

- PR #64 squash-merged to main: `674c3191856121408130b9f7201be0cc9af3b28b`.
- Python tests run `50637562145`: all four jobs succeeded (Windows/Linux × Python 3.10/3.12).
- Package build run `50637562217`: all four jobs succeeded (Windows/Linux × Python 3.10/3.12).
- Automated coverage includes unified report schema/legacy compatibility, safe read-only probes, bounded network probe behavior with mocks/timeouts, hardware/tool inventory, dependency tier/capability resolution, and install-plan safety/CLI behavior.
- Environment/install-plan commands are read-only; no packages were installed and no system settings changed.
- Not validated: real DNS/TCP reachability, real GPU/driver compute, actual DCC/editor launch and export, and local-machine installation. These remain explicit acceptance gaps.


## 2026-12-21 — Package manager adapters

- PR #65 Windows WinGet candidate catalog passed the complete PR CI matrix: Windows/Linux × Python 3.10/3.12 for Python tests and package builds.
- PR #66 adds Linux os-release parsing and Debian/Ubuntu apt candidate dry-run coverage. CI is pending; no result is claimed yet.
- Safety behavior: os-release is parsed as data, never sourced; apt/winget are never executed; install_command remains null; unknown distro/package metadata stays blocked.
- Real Windows/Linux package installation and smoke tests have not been performed.


## 2026-12-21 — PR #66 Linux package metadata adaptation

- PR #66 squash merge: `a3f4be4cd334029c31f25670cd6b28c5b5d4eefc`.
- Head SHA: `9ce6c6ee96cb86daf39be6a7ac42ce25e4b5cace`.
- Python test matrix: Ubuntu/Windows × Python 3.10/3.12 — all passed.
- Package build matrix: Ubuntu/Windows × Python 3.10/3.12 — all passed.
- This proves automated behavior only. Real Debian/Ubuntu package metadata/license/scope review and approved installation smoke test remain outstanding; V2-1728 remains PARTIAL.

## 2026-12-21 — V2-1729 implementation pending CI

- Added project-local venv plan/apply implementation and CLI command on `v2/python-venv-isolation-main`.
- Tests cover dry-run, explicit apply, optional extra, platform-specific interpreter path, reuse, unsafe path rejection, symlink rejection, failure reporting and pip suppression when venv creation does not produce an interpreter.
- No actual environment was created and no packages were installed in this development session.
- CI and real clean-directory smoke tests have not yet run; V2-1729 remains unchecked.


## 2026-12-21 — V2-1730 supply-chain verification implementation pending CI

- Added offline source-host allowlist and SHA-256 verification with mandatory manifest digest.
- Added optional Ed25519 verification over canonical JSON provenance metadata (name, version, source URL and SHA-256) using a separately supplied trusted public key; the manifest cannot provide its own trust anchor.
- Added CLI and tests for source URL rejection, allowlist mismatch, hash mismatch, symlink rejection, unsigned/required-signature behavior, canonical signature tampering, query redaction and CLI exit status.
- No network/download/install/execute operation was performed. CI and package builds have not yet run on this clean branch.


- Added optional `signatures` extra (`cryptography>=41`) and `venv-setup --with-signatures`; default dependency installation remains unchanged.
- Updated test workflow to install the explicit signature extra so Ed25519 success and metadata-tampering tests execute in CI.
- Latest CI after this change is pending; no test result is claimed yet.


## 2026-12-21 — PR #70 final CI evidence (V2-1729 / V2-1730)

- PR #67 merge commit: `a9a9a7120e1dc5942199d03a8239444909d03897`.
- PR #70 merge commit: `7e991c9a00e1e47753d042acb51106cf0f38379b`.
- Test workflow run `50697683124`: Ubuntu Python 3.10 — 375 passed, 3 skipped; Ubuntu Python 3.12 — 375 passed, 3 skipped; Windows Python 3.10 — 376 passed, 2 skipped; Windows Python 3.12 — 376 passed, 2 skipped.
- Package workflow run `50697683118`: Ubuntu/Windows × Python 3.10/3.12 all passed.
- The test workflow installed optional `signatures` extra and exercised real Ed25519 valid-signature and canonical-metadata-tampering tests.
- All four runners created and installed the project-local `.venv` with `--with-signatures`, ran the installed `aianim --help` and imported cryptography 51.0.1. These installs occurred only in disposable GitHub runners.
- V2-1729 and V2-1730 accepted at code/CI level. V2-1731 remains pending independent PR validation and external identity/policy integration.


## 2026-12-21 — V2-1732 implementation merged and CI passed

- Added `studio/install_execution.py`: guarded execution plan, separate execution fingerprint binding the exact command/rollback/retry policy, project-local atomic ledger, exclusive lock, idempotent success skip, interrupted RUNNING protection, bounded retries, timeout behavior, batch failure isolation, redacted JSONL logs and explicit rollback authorization.
- Apply requires an injected application-owned trusted verifier to confirm both identity and installation policy authorization; local approval records alone cannot pass.
- Added dry-run-only CLI `install-execution-plan`; no CLI path executes an installer.
- Added tests for dry-run/no-side-effects, missing/stale/tampered authorization, shell rejection, idempotency, retries, timeout, rollback, failure isolation, locks, corrupt ledger, symlink state paths and CLI behavior.
- No package manager, installer, host configuration or rollback command was executed.


## 2026-12-21 — V2-1732 30-minute execution timeout

- Install and rollback subprocess timeout range is now 1–1,800 seconds (30 minutes); default is 1,800 seconds (30 minutes).
- Boundary tests accept 1,800 seconds and reject 1,801 seconds; default timeout is 1,800 seconds.
- PR #72 merged as `a086953756dba69415eadfdcd58b92da177d185a`. Test run `50710371874`: Ubuntu Python 3.10/3.12 each 430 passed, 3 skipped; Windows Python 3.10/3.12 each 431 passed, 2 skipped. Package run `50710371860`: all four platform/Python builds passed.
- V2-1732 remains PARTIAL until trusted external identity/policy integration; no real installer was run.

## 2026-12-21 — V2-1733 post-install verification merged and CI passed

- Added `studio/install_verification.py` with version checks and safest available smoke probes for FFmpeg, ffprobe, Blender, Krita and OpenToonz.
- FFmpeg uses a deterministic null render; ffprobe inspects a temporary WAV fixture; Blender performs fixed headless factory startup. Krita/OpenToonz remain version-only because no stable documented headless smoke contract is available.
- Added read-only `verify-installation` CLI and a post-install result gate requiring a successful installation result with a matching dependency ID.
- No installation or network access is performed. Version and smoke probes redirect common user profiles, XDG directories, temporary paths and Blender-specific user directories into disposable per-probe directories, then clean them up.
- PR #73 merged as `0da8997851a64d17a886105f5955091f84595f3b`. Python run `50712588137`: Ubuntu Python 3.10/3.12 each 453 passed, 3 skipped; Windows Python 3.10/3.12 each 454 passed, 2 skipped. Package run `50712588200`: all four Windows/Linux × Python 3.10/3.12 jobs passed.
- V2-1733 remains PARTIAL/NEEDS_REAL_WORLD_TEST for actual installed binaries; Krita/OpenToonz are version-only pending documented smoke contracts. No installer or network access was used.


## 2026-12-21 — V2-1734 alternative production routes implementation pending CI

- Added `studio/alternative_routes.py` with explicit tool fallback catalog and capability/quality-floor matching.
- Default `preserve` policy accepts only full capability coverage and workflow changes that preserve output quality. Reduced-quality/deferred routes require explicit policy.
- Missing FFmpeg can only defer encoded delivery while preserving frame sequence/audio assets; AI video-generation fallback is prohibited.
- Added `alternative-routes` CLI; it auto-detects the local tool inventory through existing read-only probes unless explicitly overridden. No installer, package manager, network call or automatic switch occurs.
- Added tests for capability mismatch, availability fail-closed behavior, quality floors, deterministic output, deferred delivery, no-AI-video policy and CLI exit codes.
- CI has not run on this branch yet.


## Native command output decoding under Python UTF-8 mode — fix branch

- Reproduced on a zh-CN Windows 11 workstation (OEM code page 936, Python 3.12.10, `PYTHONUTF8=1`): `main` reports 487 passed, 4 skipped, 138 warnings. Each warning is a `UnicodeDecodeError` raised inside a subprocess reader thread by `text=True` decoding of GBK output from `cmd /c ver`, and `bootstrap._probe_version` returned `version: None`.
- After the fix: `bootstrap._probe_version([COMSPEC, "/c", "ver"])` returns `Microsoft Windows [版本 10.0.26200.9457]`; the full suite on this branch head runs 497 passed, 4 skipped, 0 warnings in 149.8 s on the same machine.
- `tests/test_native_output_decoding.py` (9 tests): `decode_output` handles UTF-8, ASCII, existing text and undecodable bytes; `run_text` returns text from a real child process writing non-UTF-8 bytes; injected-runner results are decoded in place; `cmd /c ver` reports a version on any console code page. Two tests run only where the OEM code page is cp936 and are skipped elsewhere, including on the English-locale CI runners.
- CI for this branch: pending.
- FFmpeg/ffprobe probe flag: on the workstation FFmpeg 9.1 (gyan.dev essentials) exits with `0xABAFB008` for `ffmpeg --version` and `1` for `ffprobe --version` ("Option not found"), while `-version` exits 0 on both. Before the fix `detect_tools` reported `LAUNCHABLE`, `tested: false`, capabilities `NOT_PROBED`; after it, `TEST_PASSED` with capabilities `PROBED` and libx264, libx265, libvpx-vp9, libaom-av1, prores_ks, gif, png and ffv1 all present. A real null render (`-f lavfi -i color=c=black:s=16x16:d=0.1 -f null -`) exits 0.
- Real workstation `environment-check` (Windows 11 26200, read-only, `--network-target`): DNS/TCP `api.github.com:443` RESOLVED/REACHABLE, `pypi.org:443` RESOLVED/REACHABLE, `github.com:443` RESOLVED/UNREACHABLE at probe time; GPU NVIDIA GeForce RTX 2050, 4 GiB VRAM, driver 621.24 via nvidia-smi, backends cuda=true, vulkan=true, rocm=false, directml=false; winget v1.30.320; PowerShell 5.1.26100.9444; `cmd /c ver` reports `Microsoft Windows [版本 10.0.26200.9457]`; Krita, OpenToonz and Blender are NOT_FOUND on this machine. stderr of the whole check is empty.

## V2-1735 Unified Production Task Engine — PR #76; workstation acceptance passed on Windows 11 and Linux

- Added `studio/task_engine.py` with canonical task records, explicit state transitions, priority ordering, bounded retries, worker leases (default 1,800 seconds / 30 minutes), heartbeats, JSON checkpoints, cancellation, expired-lease recovery, parent tasks and append-only event history.
- Added legacy adapter for the original `tasks` table and routed `Studio.create_task/update_task` through the unified lifecycle while preserving the old table/API.
- Added external specialized-job link/sync primitives; FrameOps `get_job` and Inbetween `_snapshot` lazily register and synchronize domain-job status with canonical tasks while preserving frame-level checkpoint stores.
- Added CLI commands for create/list/show/claim/claim-next/checkpoint/heartbeat/finish/ack-cancel/retry/cancel/resume-expired.
- `tests/test_task_engine.py` (50 tests) covers legacy migration including batched commits and interrupted-migration resume, lifecycle transitions, priority claiming, listing pagination and lease-owner filtering, worker leases, checkpoint validation, retry budget, cancellation, expired-lease recovery, FrameOps/Inbetween status adapters, external-job ownership fencing, append-only audit, storage advisory and CLI.
- Local full suite on the PR head (Windows 11, Python 3.12.10, UTF-8 mode): 537 passed, 4 skipped; main baseline on the same machine 487 passed, 4 skipped.
- CI: the previous PR head `75fbc34` passed all eight checks (Python tests run `50811353786`, package run `50811353774`). The final merged head's runs are recorded in the PR #76 merge entry of HANDOVER.md.
- Workstation acceptance: `python tests/manual/acceptance_task_engine.py --workers 12 --tasks 1200 --legacy-tasks 20000`, 37/37 checks on each platform.
  - Windows 11 10.0.26200, NTFS, Python 3.12.10, SQLite 3.49.1, 16 logical CPUs: 12 processes claimed 1,200 tasks in 10.2 s (117.8 claims/s), 0 SQLite lock waits, 0 claim races, priority order never violated; 9,600 non-owner attempts rejected with no change; wall-clock 10-second leases: stale workers fenced, exactly one concurrent recovery per task, checkpoint retained; 20,000-row legacy migration 1.09 s, reopen 0.005 s.
  - Linux WSL2 Ubuntu 24.04.5, kernel 6.18, ext4, Python 3.12.3, SQLite 3.45.1, 16 CPUs: claims in 8.9 s (135.6 claims/s), 0 lock waits, 0 claim races; 9,600 attempts rejected; migration 0.99 s, reopen 0.002 s.
  - Shared-folder observation (database on WSL `/mnt/d`, 9p; 4 processes × 100 tasks): `storage_advisory` reported `network_filesystem: true`, the storage check and the run FAILED by design, and the functional checks passed on this loopback share at 32.6 claims/s with reopen 0.174 s. Physical NAS hardware was not tested; concurrent workers on shared volumes are unsupported.
- Defects found by the workstation harness and fixed in this PR: silent 200-row truncation in `ProductionTaskEngine.list()` (only 200 of 240 claimed tasks were completed on the first run), one-transaction-per-row legacy migration (5,000 rows took 39.3 s before batching), and no detection of network/shared database volumes.
- No installer, package manager, network service or AI video-generation capability was invoked by these tests.


## V2 Core Architecture, Blender Adapter, Krita Fix & 10s Real Sample (2026-12-24)

- Merged PR #77 (`fix/native-command-output-decoding`) and PR #76 (`v2/production-task-engine`) into `main` (`1332e19`); full Windows `PYTHONUTF8=1` suite passed **545 passed, 6 skipped, 0 warnings**.
- Real Krita 5.3.5 testing caught reversed OpenRaster `<stack>` order in `studio/krita.py` (`Color` above `Ink`/`Sketch`); fixed to `Sketch → Ink → Color` and verified pixel compositing in `tests/test_krita.py::test_real_krita_ora_layer_compositing`.
- Added `studio/blender.py` (`blender-check`/`blender-inspect`/`blender-render`) and `tests/test_blender.py` (including real Blender 5.3.1 headless inspect/render); added `studio/video_policy.py` and `tests/test_video_policy.py`.
- Added `studio/asset_library.py`, `studio/quality_pipeline.py`, `studio/visual_style.py`, `studio/review_model.py`, `studio/voice_production.py`, and `tests/test_v2_architecture.py`.
- Fixed CI failure in `51573492225` by keeping `studio/tools.py`'s generic `_probe_generic` call for Blender so `test_environment_bootstrap.py`'s monkeypatch of `tools.subprocess.run` remains honored.
- 10-second end-to-end sample (`V2-1741`) on Windows 11 with Krita 5.3.5 + Blender 5.3.1 + FFmpeg 9.1 / ffprobe 9.1 passed: H.264/AAC `640×360` 24fps, 240 frames, 10.0s, 321,144 bytes, SHA-256 `20e45b8b56f8a2a0085a7aff58e4154b0249da6636bde419fbb6fe951ebf41f9`, backup/restore 379/379 SHA-256 verified.
