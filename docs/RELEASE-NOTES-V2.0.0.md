# AI Animation Studio V2.0.0 阶段性发布说明（Milestone Release Notes）

- **发布日期**：2026-12-26
- **进度状态**：`docs/V2.0.0-DEVELOPMENT.md` **`837 / 853`（98.1%）**，剩余 **16 项**外部/人工门禁待完成
- **适用平台**：Windows 11 / Linux（**不支持 macOS**）
- **核心红线**：`ai_video_generation = "PROHIBITED"`（严禁接入或调用任何 AI 视频生成模型）；默认只接入**免费公开、免 API Key** 数据源与 GitHub CC0 目录，不接入商业付费或需账号凭证 API

## 一、本阶段新增核心能力与实机验收证据

所有下列指标均来自本机实测清单、`ffprobe` 或本地 `unittest` 输出（输出根目录已统一迁移至 **`D:\ai-animation-studio-output`**，可用 `AI_ANIMATION_OUTPUT_DIR` 覆盖）：

1. **免费公开素材适配器与实网只读探测**（`V2-0315`、`V2-1473`、`V2-1855`～`V2-1857`、`V2-1859`）
   - 模块：`studio/public_asset_adapters.py` + `tests/test_public_asset_adapters.py`（7/7 通过，`b548d62`）
   - `scripts/probe_public_assets.py` → `public_assets_live_probe.json`：`poly_haven`（3 组 `CC0-1.0` HDRI）、`ambientcg`（3 组 `CC0-1.0` 贴图）、`openverse`（3 组参考图）全部 **`TEST_PASSED`**
   - 需账号凭证/商业付费 API（`V2-1700`、`V2-1858`、`V2-1860`～`V2-1862`）按范围决策标记为 `N/A`

2. **免密公开素材 E2E 发现→隔离校验→Blender 导入闭环**（`V2-1886`、`V2-1891`）
   - 脚本：`scripts/public_asset_e2e_pipeline.py`、`scripts/blender_import_hdri_check.py`
   - 清单：`D:\ai-animation-studio-output\public_asset_e2e\public_asset_e2e_manifest.json`（**`TEST_PASSED`**）
   - 样本：Poly Haven `aarfontein_broken_dam`（`CC0-1.0`，`1,330,430` B，SHA-256 `72a00152d67baa3204cfc0a206bee0b5d2d1e9734765b3edb207ed47c438dfb0`），通过 HTTPS 白名单、`25 MB` 上限与 Radiance HDR 文件头校验，并由 Blender `5.3.1` 导入保存 `polyhaven_hdri_e2e.blend`（`107,434` B）与渲染 `polyhaven_hdri_e2e.png`（`266,558` B）

3. **Blender 5.3.1 三渲二与 3 路多风格对照样张**（`V2-1461`、`V2-1553`、`V2-1576`、`V2-1579`、`V2-1660`）
   - 基础三渲二验收：`output/v2_local_acceptance_report.json`（核心 `unittest` 15/15，`cel_sample.blend`、6 帧独立 PNG、`cel_preview.mp4`）
   - 多风格 3 路对照：`scripts/blender_multistyle_3ways.py` → `D:\ai-animation-studio-output\multistyle_3ways\multistyle_manifest.json`（`cel_anime_blue` `227,225` B / `warm_pastel_storybook` `227,001` B / `noir_monochrome` `234,828` B，`all_hashes_unique=true`）

4. **30 秒多场景实机成片与非静态连续运动校验**（`V2-1518`、`V2-1577`、`V2-1625`、`V2-1630`、`V2-1634`、`V2-1636`、`V2-1776`、`V2-1781`）
   - 脚本：`scripts/blender_30s_multiscene_sample.py`、`scripts/mux_30s_sample.py`、`scripts/check_30s_motion_stability.py`、`scripts/generate_pilot_dossier.py`
   - 成片：`morning_office_30s.mp4`（`ffprobe`：`h264` `480×270` `24/1` fps `720` 帧 + `aac`，`duration=30.000000s`，`805,200` B；`bed_30s.wav` `1,440,044` B）
   - 运动稳定性：`stability_report.json`（3 镜头各 `120/120` 帧 SHA-256 唯一，`identical_pairs=0`；人口规模 `5 → 4 → 3` 人）

5. **10 秒 24FPS 2D 分层视差样片**（`V2-1520`）
   - 脚本：`scripts/generate_2d_10s_sample.py`（纯 Python 标准库预生成背景 + 行切片渲染，带实时进度输出）
   - 清单：`D:\ai-animation-studio-output\sample_2d_10s\sample_2d_manifest.json`（`240/240` 独立 SHA-256 帧、`24fps`、`10s`、`320×180`、10s WAV 音轨、`ffmpeg_exit=0`、`sample_2d_10s.mp4` `203,702` B）

6. **本机运行环境探测**（`V2-1721`、`V2-1722`）
   - Windows 11（`10.0.26200`，16 逻辑线程）、`NVIDIA GeForce RTX 2050`（`4096 MiB`，驱动 `621.24`）
   - Python `3.12.10`、Git `2.55.0.windows.2`、`Blender 5.3.1`、`Krita 5.3.5`、`FFmpeg/ffprobe`（`libopenh264`/`h264_mf`/`mpeg4`）、`OpenToonz`（已安装，`GUI` 交互待人工验收）
   - 磁盘：`D:\` 可用空间 **`176.51 GB`**（默认输出目录 `D:\ai-animation-studio-output`）

## 二、诚实能力边界与剩余 16 项待办

以下 16 项尚未标记完成，均属真实外部环境、人工 GUI 或真实人类评估门禁（未做任何模拟或虚标）：

- **人工 GUI / 真实观众 / 盲听盲评（5 项）**：`V2-1521`、`V2-1662`（OpenToonz GUI 交互往返 `PENDING_MANUAL_GUI`）、`V2-1674`（真实目标观众测试 `NOT_EXECUTED`）、`V2-1717`（真人配音盲听对比）、`V2-1851`
- **手绘原画 / 整片 E2E / 完整矩阵（5 项）**：`V2-1468`（3 风格样张已渲染，缺真实观众评估）、`V2-1509`、`V2-1515`、`V2-1657`（需真实 Krita 手绘原画清稿样片）、`V2-1673`
- **跨平台 / 外部可信身份门禁 PARTIAL（6 项）**：`V2-1726`（WinGet）、`V2-1728`（Linux apt）、`V2-1731`～`V2-1734`

## 三、本机同步与运维提示

- 仓库根目录纯 ASCII 辅助启动器（本地未跟踪、不入库）：`push_to_github.bat`、`run_v2_acceptance.bat`、`run_v2_30s_sample.bat`、`run_public_assets_probe.bat`、`migrate_output_to_d.bat`、`run_2d_10s_sample.bat`、`run_multistyle_3ways.bat`、`run_public_asset_e2e.bat`
- 请双击 `push_to_github.bat` 将本地 `main` 提交同步至远端 GitHub；冲突的旧 PR #62（`feat/v1.0-ffmpeg-platform-acceptance`）需在 GitHub 网页端手动关闭。
