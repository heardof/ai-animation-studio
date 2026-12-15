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


## Image download redirect credential isolation — validation pending
- Cross-origin allow-listed image download redirects now remove Authorization, Proxy-Authorization and Cookie headers before following the redirect.
- Redirect targets containing embedded user information are rejected.
- Regression tests cover cross-origin header stripping and credential-bearing URL rejection.
- Initial run `49442133563`: Ubuntu/Python 3.12 reported 1 failed, 107 passed, 1 skipped because the test expected the credential-specific rejection before allow-list matching. Validation order was corrected; the updated head must pass the full matrix.


## V0.2.7 AI in-between → FrameOps/OpenToonz bridge
- Added `studio.inbetween_batch.create_inbetween_frame_batch` and CLI `inbetween-batch-create JOB_ID`.
- Promotion fails closed unless the job is complete, covers the entire Shot range and every generated intermediate is APPROVED.
- Rechecks source frame/asset identity, file hashes, image dimensions and project/Shot state. Endpoint keyframes may originate outside the workspace but are copied into the managed batch directory; generated intermediate files must already be within project storage.
- Batch-owned copies preserve original AI output files. Existing linked AI FRAME assets receive a new version; endpoints without linked assets receive new FRAME assets. Frame rows, assets, versions and batch registration are transactional.
- The manifest retains source job identity and endpoint hashes. Repeated promotion is idempotent.
- Automated tests cover promotion followed by FrameOps verification, idempotency, approval/range guards and CLI parsing.
- CI status: pending for the latest PR head. Fake Provider tests do not validate real model quality or OpenToonz GUI behavior.
