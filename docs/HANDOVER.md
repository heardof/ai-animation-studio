# 当前权威状态摘要（2026-12-26 V2.0.0 免费公开路线收官冲刺：837 / 853 = 98.1%）

> 本摘要优先于下方历史记录。以下内容均为实机执行、实网只读探测与本地 `unittest` / `ffprobe` 核验结果；远端推送与最新 CI 状态以实际 GitHub Actions 记录为准。

- **当前进度（`docs/V2.0.0-DEVELOPMENT.md`）**：`V2-` 编号任务 **`done=837, todo=16, total=853`（98.1%）**。
- **默认输出目录**：**`D:\ai-animation-studio-output`**（`scripts/_output_dir.py`，可用 `AI_ANIMATION_OUTPUT_DIR` 覆盖；`D:\` 可用空间 `176.51 GB`）。
- **今日新增并实测通过的真实证据**：
  - **公开素材适配器（免 API Key）**：`studio/public_asset_adapters.py` + `tests/test_public_asset_adapters.py`（7/7 通过，`b548d62`）；实网只读探测 `scripts/probe_public_assets.py` → `public_assets_live_probe.json`（`poly_haven` / `ambientcg` / `openverse` 全部 **`TEST_PASSED`**，勾选 `V2-0315`、`V2-1473`、`V2-1856`、`V2-1857`、`V2-1859`）。
  - **范围收敛（免费公开 / GitHub 优先）**：按用户决策将需账号凭证或商业付费 API 标为 `N/A`（`V2-1700`、`V2-1858`、`V2-1860`、`V2-1861`、`V2-1862`），`V2-1855` 聚焦免费公开目录与 GitHub CC0 索引。
  - **本机硬件与运行环境探测**：`scripts/probe_host_runtime.py` → `output/host_runtime_probe.json`（Windows 11 `10.0.26200`、16 线程、`NVIDIA GeForce RTX 2050 4096 MiB`、driver `621.24`、Python `3.12.10`、Git `2.55.0.windows.2`，勾选 `V2-1721`、`V2-1722`）。
  - **Blender 5.3.1 三渲二实机渲染**：`output/v2_local_acceptance_report.json`（核心 `unittest` 15/15、`cel_sample.blend`、`cel_recipe.json`、6 帧独特 PNG、`cel_preview.mp4`，勾选 `V2-1553`、`V2-1576`、`V2-1660`）。
  - **30 秒多场景实机成片**：`scripts/blender_30s_multiscene_sample.py` + `scripts/mux_30s_sample.py` → `morning_office_30s.mp4`（`ffprobe`：`h264` `480×270` `24/1` fps `720` 帧 + `aac`，`duration=30.000000s`，`805,200` B；`bed_30s.wav` `1,440,044` B；勾选 `V2-1625`、`V2-1630`、`V2-1634`、`V2-1636`、`V2-1776`）。
  - **非静态连续运动校验**：`scripts/check_30s_motion_stability.py` → `stability_report.json`（3 镜头各 `120/120` 帧 SHA-256 唯一、`identical_pairs=0`，勾选 `V2-1518`）。
  - **10 秒 24FPS 2D 分层样片实测**：`scripts/generate_2d_10s_sample.py` → `D:\ai-animation-studio-output\sample_2d_10s\sample_2d_manifest.json`（`240/240` 独立 SHA-256 帧、`24fps`、`10s`、`320×180` 分层视差背景 + 角色摆臂跳跃、10s WAV 音轨、`ffmpeg_exit=0`、`sample_2d_10s.mp4` `203,702` B，勾选 `V2-1520`）。
  - **3 路多风格对照实测**：`scripts/blender_multistyle_3ways.py` → `D:\ai-animation-studio-output\multistyle_3ways\multistyle_manifest.json`（Blender `5.3.1` 渲染 `cel_anime_blue` / `warm_pastel_storybook` / `noir_monochrome`，`all_hashes_unique=true`，勾选 `V2-1461`、`V2-1579`；`V2-1468` 因缺真实人工观众评估仍保持未完成并注明）。
  - **免密公开素材 E2E 闭环实测**：`scripts/public_asset_e2e_pipeline.py` + `scripts/blender_import_hdri_check.py` → `D:\ai-animation-studio-output\public_asset_e2e\public_asset_e2e_manifest.json`（Poly Haven `aarfontein_broken_dam` `CC0-1.0` HDRI `1,330,430` B → 隔离校验通过 → Blender `5.3.1` 导入保存 `.blend` `107,434` B 与 PNG `266,558` B，勾选 `V2-1886`、`V2-1891`）。
  - **端到端样片归档与复盘**：`scripts/generate_pilot_dossier.py` → `morning_office_pilot_dossier.json`（同步 `V2-1301`～`V2-1330`，勾选 `V2-1577`、`V2-1781`；其中真实观众测试明确标 `NOT_EXECUTED`，OpenToonz GUI 明确标 `PENDING_MANUAL_GUI`）。
- **已核验本机 DCC / 媒体工具**：
  - `Blender`（`D:\360\Blender\blender.exe` 5.3.1，无头渲染实测 `TEST_PASSED`）
  - `Krita`（`D:\360\Krita\bin\krita.exe` 5.3.5）、`FFmpeg` / `ffprobe`（`D:\360\Krita\bin\ffmpeg.exe`，`libopenh264`/`h264_mf`/`mpeg4`）
  - `OpenToonz`（`D:\360\OpenToonz\OpenToonz.exe`、`D:\360\OpenToonz\tcomposer.exe` 已安装并探测通过；GUI 交互往返待人工验收）
- **本地未跟踪辅助启动器（纯 ASCII，不入库）**：`push_to_github.bat`、`run_v2_acceptance.bat`、`run_v2_30s_sample.bat`、`run_public_assets_probe.bat`、`migrate_output_to_d.bat`、`run_2d_10s_sample.bat`、`run_multistyle_3ways.bat`、`run_public_asset_e2e.bat`。
- **硬约束**：严禁 AI 视频生成（`ai_video_generation = "PROHIBITED"`）；不支持 macOS；不接入商业/需凭证 API；绝不输出或回显 GitHub PAT。
- **剩余 16 项未勾选任务**：
  - 人工 GUI / 真实观众 / 盲评（5）：`V2-1521`、`V2-1662`（OpenToonz GUI）、`V2-1674`、`V2-1717`、`V2-1851`
  - 手绘原画 / 整片 E2E / 完整矩阵（5）：`V2-1468`（缺真实观众评估）、`V2-1509`、`V2-1515`、`V2-1657`、`V2-1673`
  - 跨平台 / 外部可信身份门禁 PARTIAL（6）：`V2-1726`、`V2-1728`、`V2-1731`～`V2-1734`
- **已知外部阻塞项**：
  - PR #62（`feat/v1.0-ffmpeg-platform-acceptance`）存在冲突待 GitHub 网页端手动关闭。
  - 本机需双击 `push_to_github.bat` 将最新 `main` 提交推送至远端 GitHub。


---

# 当前权威状态摘要（2026-12-20 网络素材主动检索与安全导入）

> 本摘要优先于下方历史记录。本轮只更新 V2.0.0 Skill/规划/验收文档；不代表在线 Provider 已集成或已经下载素材。

## 用户新增要求
- AI 不仅能调用本地软件，也应主动从互联网寻找合适的角色、场景、模型、动作、道具、贴图、HDRI、字体、音效、音乐和可合法使用的影像参考。
- 检索必须从 Brief/剧本/镜头/声音设计自动拆分需求，进行多源查询与候选比较。
- 明确区分灵感参考、待审核生产素材、批准生产资产和受限/拒绝素材。
- 搜索结果需核验作者、原始来源、许可证、署名、商业使用、修改/再分发和客户交付范围。
- 付费、账号、额度、购买须用户批准；下载内容先隔离、安全扫描，再在临时工程导入和重开验证后才进入正式 Asset Library。

## V2.0.0 新增规划
- 新增第三十一章：Online Asset Intelligence（网络素材主动发现、授权核验与安全导入）。
- 新增 V2-1852 至 V2-1891，共 40 项任务。
- 候选 Provider：Poly Haven、ambientCG、Sketchfab、Openverse、Freesound、Adobe Stock；BlenderKit、Fab、OpenGameArt、itch.io 等作为后续候选，逐项核验 API、认证、许可和条款。
- 搜索覆盖 2D/3D 模型、动作、场景、道具、材质/HDRI、字体/图形、音效/音乐和授权允许的影像素材。
- 新增 AssetDiscoveryProvider、AssetLicenseRecord、AssetSourceSnapshot、AssetDownloadApproval、AssetImportReport。
- 搜索、下载、购买、导入彼此分离；每一步都受许可、安全、费用和用户授权约束。

## 当前实施状态
- 新能力仍属 V2.0.0 规划；在线 Provider 尚未集成，未执行真实素材下载或导入。
- 本次没有修改产品代码、安装软件、生成样片或运行测试/CI。
- AI 视频生成仍被禁止；在线素材搜索和传统素材导入不属于 AI 视频生成。
- 分支：`docs/v2.0.0-complete-development-plan`；尚未合并 main。

---

# 当前权威状态摘要（2026-12-20 专业软件生态与深度创作要求）

> 本摘要优先于下方历史记录。本次只更新 Skill/规划/验收文档，不代表新增软件已安装或集成。

## 用户新增要求
- 制作软件不应局限于 Blender、Krita、OpenToonz、FFmpeg；用户明确提出 Three.js 等实时/程序化 3D 技术也应加入。
- 每款纳入生产路线的软件都要有专属高级技能，而不是只会启动软件、调用默认模板或完成最基础操作。
- AI 默认采用深度创作方式：深入探索故事、世界观、人物阵容、场景、视觉母题、镜头、声音和制作技术，不因“容易完成”而选择最简单方案。

## V2.0.0 新增规划
- 新增第二十九章：专业制作软件生态与高级工具技能体系。
- 扩展候选工具：Three.js、Babylon.js、Unreal Engine、Unity、Godot、Houdini、Blender、Maya、Cinema 4D、Toon Boom Harmony、Moho、TVPaint、OpenToonz、Krita、Clip Studio Paint、DaVinci Resolve/Fusion、Nuke、Natron、After Effects、Cavalry、Kdenlive、REAPER、Ardour、Audacity、FFmpeg 等。
- 每款启用软件必须具备版本化 ToolSkillManifest、官方文档/API、进阶制作配方、脚本/自动化能力、基准工程和 L0–L4 证据化技能等级；L3/L4 必须有真实工程与渲染/集成测试。
- 新增跨软件交换标准与工具路由，覆盖 OpenUSD、glTF/GLB、FBX、Alembic、OpenEXR、OpenColorIO/ACES、OpenTimelineIO 等，实际兼容性必须逐版本验证。
- 新增第三十章：Deep Creative Direction，默认 DEEP_CREATIVE，要求 3–5 个实质不同的创意方向、Story/World/Character/Scene/Visual/Cinematic/Sound Bible、独立评审和反仓促交付门禁。
- 新增任务 V2-1782 至 V2-1851，共 70 项（工具生态 50 项、深度创作 20 项）。
- 继续禁止 AI 视频生成模型。Three.js/Babylon.js/游戏引擎的受控逐帧渲染属于传统图形/动画生产，不是 AI 视频生成。

## 当前实施状态
- V2.0.0 仍是规划，候选软件不代表已安装、已适配、已达到高级技能。
- V1.0.0 的现有真实边界未改变；仅现有 Krita/OpenToonz/Blender/FFmpeg 等部分能力有仓库适配，且实际自动化边界见 README/HANDOVER。
- 本轮未安装软件、未改产品代码、未制作样片、未运行产品测试或 CI。
- 后续应先建立 ToolCapabilityCatalog/ToolSkillManifest 和可验证的 Three.js 逐帧基准，再逐条扩展其他工具；深度创作门禁与工具选择应同步进入创作流程。
- 分支：`docs/v2.0.0-complete-development-plan`；尚未合并 main。

---

# 当前权威状态摘要（2026-12-20 场景真实度与环境构成优化）

> 本摘要优先于下方历史记录。此次只更新 V2.0.0 规划和 Skill 规范；不代表产品代码已实现。

## 用户指出的核心质量问题
- AI 经常选择制作成本最低的构图：人物只剩男女主，或男女主加一名路人。
- “信息安全宣传片—早上上班”等场景缺少符合现实逻辑的员工、同事、功能角色和正常人流。
- 环境常只有一块主体背景，左右、前后景、相邻空间缺少合理延展。
- 修正目标不是所有场景一律增加人数，而是根据地点、时间、活动、空间容量、剧情和镜头范围决定合理人口与环境构成；空场/少人场景须有剧情或用户指定依据。

## V2.0.0 新增规划
- 新增第二十八章：Scene Composition Intelligence（场景真实度与环境构成智能）。
- 新增任务 V2-1742 至 V2-1781，共 40 项，覆盖场景语义分析、人口密度与角色分层、背景人物差异、环境布局、画面空间覆盖、多机位连续性、质量审查、局部返工和上班场景样片验收。
- 新增数据契约：SceneContextSpec、PopulationPlan、EnvironmentLayout、SceneCompositionReport、CompositionOverride。
- 加入防简单化规则：不得无解释地把群体场景缩减为男女主和一个路人；不得复制男女主充当背景人物；不得以一张孤立背景图替代完整的场景空间。
- 增加负向验收：明确要求独处的单人办公室/深夜场景不能被机械增加人群。
- 继续遵守 AI 视频生成禁用约束；允许静态图像、逐帧、2D/2.5D/3D DCC 和传统合成路线。

## 当前实施状态
- V2.0.0 仍是规划，以上能力尚未由产品代码实现。
- 本次只做文档/Skill 规范更新，没有生成动画样片，没有运行产品测试或 CI。
- 下一阶段应先实现 SceneContextSpec/PopulationPlan/EnvironmentLayout 的最小数据切片和镜头级场景验收，再接入真实图像/逐帧/DCC 制作链。
- 分支：`docs/v2.0.0-complete-development-plan`；尚未合并 main。

---

# 当前权威状态摘要（2026-12-19 架构优化与环境自动安装）

> 本摘要优先于下方历史记录。以下优化已写入 Skill 与 V2.0.0 规划，尚未代表产品代码实现。

## 用户已确认：全部十项架构优化
1. 专家评审收敛为创意导演、编剧专家、动画导演、观众评审四个核心视角。
2. 剧本一级评分收敛为五维，细项保留为证据/诊断标签。
3. 所有模块统一使用 Production Task Engine。
4. 质量检查统一为技术、视觉、艺术三层。
5. 所有素材统一进入 Asset Library。
6. 风格、技法、渲染配方统一进入 Visual Style System。
7. 连续性配置保留必要参考/审批/版本能力，高级历史管理降优先级。
8. 多镜头先交付拆镜、Storyboard、Animatic、基础编辑和连续性。
9. 配音收敛为 Voice Design、Voice Production、Audio Editing、Voice Sync 四模块。
10. README、DEVELOPMENT、HANDOVER、ACCEPTANCE、TEST-REPORT 明确唯一职责，减少重复状态。

## 新增用户要求：Environment Bootstrap
- Skill 每次首次启动、新机器迁移或依赖特定软件任务前，先检查用户环境。
- 探测 OS、包管理器、Python、Git、硬件、GPU、磁盘，以及 Krita、OpenToonz、Blender、FFmpeg/ffprobe 等软件的版本、路径和真实可用性。
- 用户已授权范围内自动安装免费、开源、可信来源、无需管理员权限且无额外许可/费用的必需依赖。
- 管理员权限、商业许可、付费、账号、驱动、系统服务、大型模型下载和覆盖已有软件必须逐项征得用户批准。
- 安装后重新探测并执行 smoke test；生成环境报告、安装日志和失败/回滚信息。
- 不因单一软件缺失阻断全部生产：按能力切换 2D/3D、真人配音/已配置 TTS、CPU/GPU 路线。
- 远程云端对话不能直接安装用户电脑软件；必须在用户本机代理/终端有执行能力且获授权时才能真正安装。否则只生成安装计划，不声称已安装。

## 必须继续遵守的范围
- 当前及 V2.0.0 禁止 AI 视频生成模型的接入、注册、配置、暴露和调用。
- 允许静态图像、逐帧/中间帧、传统 DCC 动画渲染和 FFmpeg 音画合成。
- 不自动下载或安装未配置的模型服务。

## 实施状态
- [x] 用户确认十项全部优化。
- [x] 更新 SKILL.md：版本 1.1.0，新增 Environment Bootstrap，收紧 AI 视频生成禁令。
- [x] 更新 V2.0.0-DEVELOPMENT.md：新增第二十七章，定义统一架构、实施顺序及 V2-1719 至 V2-1741 任务。
- [ ] 尚未修改产品代码；Environment Bootstrap、统一任务引擎/资产库/质量流水线等均待实现。
- [ ] 尚未在用户本机执行软件检测或安装；需在本机执行代理/终端环境中完成。
- [ ] 尚未执行本次文档变更的完整回归测试或 CI；需后续验证分支和提交状态。
- [ ] 更新 ACCEPTANCE.md 与 TEST-REPORT.md 的状态映射，防止文档状态分叉。

开发分支：docs/v2.0.0-complete-development-plan


# 当前权威状态摘要（2026-12-19 用户范围调整）

> 本摘要优先于下方历史开发记录；下方旧阶段记录仅作为历史过程和证据，不代表当前范围或开发状态。

## 当前项目范围约束（必须遵守）
- **禁止 AI 视频生成能力和调用。** 用户当前没有视频生成模型，项目不得接入、注册、配置、暴露或调用文生视频、图生视频、视频续写/延长、视频到视频或 AI 视频编辑模型。
- 不得预留可被启用的视频生成 Provider，也不得在 Agent、UI、CLI、配置或任务队列中暴露入口。
- 允许静态图像生成/编辑、逐帧绘制、中间帧生成、2D/3D DCC 动画和传统渲染。
- 允许用 FFmpeg 等传统工具把静态帧、DCC 渲染、专业配音、音乐、音效和字幕合成为 MP4/MOV 成片。传统视频合成不属于 AI 视频生成。
- 未来只有用户明确要求解除限制时，才能重新讨论视频生成能力。

## 专业配音要求（新增）
- 配音必须成为动画创作流程的一等环节，不是最后随便添加一个 TTS。
- 根据视觉风格、题材、角色性格、故事情绪和目标受众选择旁白/口播/角色声线。
- 提供配音导演、声音选角、风格标签、语言/口音、语速/音色/情绪参数、至少三种试音方案、逐句试听和用户批准。
- 支持多角色声线一致性、对白表演指导、真人录音导入、已配置服务的 TTS/专业配音 Provider、发音词典、多语言、口型时间码、多轨混音和声音授权追踪。
- 不假设项目已经拥有某个配音模型；服务需用户配置并授权，未配置时仍可使用真人录音。

## V2.0.0 当前状态
- 产品代码 main 仍以 V1.0.0 为基线；本次只修改规划与交接文档，未声称已实现配音功能或视频禁用代码。
- V2.0.0 规划分支：`docs/v2.0.0-complete-development-plan`。
- 规划已明确 AI 视频生成不属于当前及 V2.0.0 版本范围，新增 V2-1648/V2-1649 禁用策略和负向测试任务。
- 专业配音系统新增 V2-1689 至 V2-1718 共 30 项任务。
- 仍需在后续代码实现阶段将禁用策略落到 Provider Registry、配置校验、Agent 工具、UI/CLI 和任务队列，并加入拒绝调用测试。
- 配音系统目前是规划，不代表已有 TTS Provider 或专业配音服务已经连接。
- 规划任务必须逐项通过代码、自动化测试、真实软件/服务和样片证据后才能勾选。

## 本次文档提交
- 开发计划：明确静态图像/逐帧生产路线，删除 AI 视频生成能力的接入/调用规划，并加入硬性禁用及负向测试。
- 开发计划：新增专业配音与风格化口播系统，包括声音选角、试音、表演指导、多角色一致性、真人录音、TTS 适配、口型时间码和授权治理。
- HANDOVER：同步用户范围约束与后续实施要求。

开发计划：`docs/V2.0.0-DEVELOPMENT.md`  
分支：`docs/v2.0.0-complete-development-plan`

---

# 当前权威状态摘要（2026-12-19 自审更新）

> 本摘要优先于下方历史开发记录；下方 V0.x/V1.0.0 记录仅作为历史过程和证据，不代表所有旧待办仍是当前状态。

## 仓库状态
- main HEAD：`58aa04ab85ab658523dd04057ecbf082143a3f02`。
- 产品代码基线：V1.0.0；README/SKILL 当前仍以 V1.0.0 为基线。
- V2.0.0 开发计划分支：`docs/v2.0.0-complete-development-plan`。
- V2.0.0 当前是规划文档，不是已实现或已发布版本；本分支尚未合并 main，也尚未建立 V2 规划 PR。
- PR #62（真实 FFmpeg/ffprobe 跨平台渲染测试）在本次审查时仍 open、未合并且 mergeable=false。不得把 PR 分支代码记为 main 已实现。
- 当前规划文档包含 V2-0001 至 V2-1688 的任务编号；截至本次自审，V2 任务均为未勾选，后续必须逐项以代码、自动化测试、真实工具/模型和样片证据更新。

## V2.0.0 自审结论
- 已规划：创意方向/早期评审、视觉风格库、跨媒介参考资产、2D/3D/混合动画路线、动画技法与渲染配方、多镜头导演/分镜/Animatic、连续性检查和剪辑。
- 本次补齐：统一模型能力与视频生成、2D 原画和角色表演、配音/口型/音乐/音效、DCC 真实执行、Storyboard/Sequence/Audio 时间轴工作台、后台任务/资源调度、安全治理、真实模型与艺术质量验收。
- 明确未实现：完整视频生成、多镜头导演执行、Storyboard/Animatic 编辑器、2D 原画全链路、Blender 三渲二自动工程、OpenToonz 原生 Level/Xsheet 自动写入、音频生产链和完整专业时间轴。
- V2.0.0 规划任务编号范围修正：第二十三章 V2-1470 至 V2-1522；第二十四章 V2-1523 至 V2-1580；第二十五章 V2-1581 至 V2-1638；第二十六章新增 V2-1639 至 V2-1688。

## 本次自审提交
- 开发计划新增第二十六章“完整性自审与 V2.0.0 发布前补齐项”。
- 修正第二十三至第二十五章任务编号范围标题。
- 明确规划与实现边界，列出代码基线、当前 PR 状态和 V2 发布完整性门槛。
- 本次只修改规划/交接文档，没有声称新增产品代码功能。

开发计划：`docs/V2.0.0-DEVELOPMENT.md`  
分支：`docs/v2.0.0-complete-development-plan`

---

# 当前开发状态 — V1.0.0（Skill 与核心代码已完成，外部桌面软件 GUI 验收待用户环境）

- [x] PR #57 项目只读预检已合并，SHA `1c5e7369b65e13d21c6a50cf2e052288e617960f1`。
- [x] PR #58 项目 ZIP 导出与哈希清单验证已合并，SHA `70330a52f4bc008dd0caa8b728e4689230a8d265`。
- [x] PR #59 FFmpeg Shot 渲染交付已合并，SHA `28da17b0d2e42b23b3c47fb57f10aeec6f05d8cb`；Ubuntu/Windows × Python 3.10/3.12 测试全绿（run 49672382470）。输出媒体带 SHA-256 渲染报告；FFmpeg 可用，ffprobe 可选。
- [x] PR #61 SQLite 在线快照备份与验证恢复已合并，SHA `1121457dd2144c548e862393f1b0074aedc6a5d5`；只恢复到新目录或空目录。
- [x] PR #61 测试矩阵 Ubuntu/Windows × Python 3.10/3.12 全绿（run 49677132706）。
- [x] wheel/sdist 构建、Twine 检查和 CLI 启动在 Ubuntu/Windows/macOS × Python 3.10/3.12 全矩阵通过：macOS Python 3.10 在 run 49674824587 成功，Python 3.12 在 run 49677132901 成功；其余平台/版本也在两轮中通过。
- [x] 整合 PR #62 代码改进（`-frames:v` 精确帧数渲染与 `tests/test_rendering_integration.py`），并扩展 `render-shot` 支持项目内音轨合成（`--audio`）与画质参数（`--crf`）及 `ffprobe` 音视频流检查。
- [x] 完善 `SKILL.md` 至 `1.0.0`、`pyproject.toml` 至 `1.0.0`、`studio/cli.py`（`--version`）与 `studio/core.py` 能力报告。
- [x] Windows 实机干净安装与 FFmpeg 实测完成（2026-12-17）：`ai_animation_studio-1.0.0-py3-none-any.whl` 独立环境安装通过；使用真实 FFmpeg 9.1 / ffprobe 9.1 将 24 帧 1280×720 PNG + WAV 音轨渲染为 H.264/AAC MP4（1.0s，23,663 字节，SHA-256 已核验）；`project-preflight`、`project-export`（28 文件）、`backup-create`（30 文件）与空目录 `backup-restore` 逐文件 SHA-256 比对完全一致。
- [ ] Krita/OpenToonz/Blender GUI 流程与真实动画项目素材艺术验收仍需在 Windows/Linux 用户环境完成；当前工作站未安装 Krita、OpenToonz、Blender。macOS 不属于支持平台。

# 当前开发状态 — V0.7.0 图像质量与可靠性审查（开发中）

- [x] V0.4.1 PR #41 已 squash 合并至 main；本阶段从 main 创建分支 `feat/v0.4.2-continuity-profile-revisions`。
- [x] 新增 `continuity_profile_revisions`，保存配置创建、参考添加/移除，以及引用资产归档/修订时的不可变 JSON 快照、递增版本号、变更原因、时间和 SHA-256。配置创建/编辑以及资产归档/修订与对应快照均在同一 SQLite 事务中提交，避免状态变化成功而历史快照遗漏。
- [x] 新增历史列表与指定版本读取 API；读取时重新计算 SHA-256，校验失败则拒绝返回 VERIFIED。
- [x] 新增 CLI：`continuity-profile-history`、`continuity-profile-revision`。
- [x] 新增回归测试：版本递增、历史快照不受后续修改影响、资产后续归档不改变旧版本快照、CLI 参数解析。
- [ ] V0.4.2 尚未完成 PR CI；必须 Ubuntu/Windows × Python 3.10/3.12 四项全绿后才能合并。
- [ ] 需确认现有旧数据库初始化时自动创建 revision 表；迁移兼容测试待 CI。
- [ ] 需补充版本历史/读取的 CLI 使用文档与完整人工验收；真实团队配置流程仍待用户环境验收。
- [ ] profile 删除会按既有删除语义级联清除其版本快照；版本快照在 profile 存续期间不可更新。

## V0.4.2 当前实现边界
版本快照用于追溯配置在每次编辑时的内容，不是自动恢复/回滚功能；本阶段尚未提供 revision restore、两版本 diff 或并发编辑冲突解决。资产文件本体不复制，快照保存资产 ID、类别/用途、主参考、权重、备注、资产名称、版本、哈希、大小和当时状态。

## 当前开发状态 — V0.3.9 Pose/Keypoint Continuity Audit（开发中）

- [x] V0.3.8 PR #35 已 squash 合并，merge SHA：ca8af7ec2a26af490eff53fccbd4dc98bd41e9b6。
- [x] V0.3.8 PR-head run 49477846944 四项全绿：Ubuntu Python 3.10/3.12 各 266 passed、1 skipped；Windows Python 3.10/3.12 各 267 passed。
- [x] V0.3.9 分支 feat/v0.3.9-pose-keypoint-audit 已创建。
- [x] 新增外部 pose sidecar 读取与校验：schema_version、provider/model_version、坐标/置信度范围、1 MiB sidecar 限制、256 keypoint 限制。
- [x] sidecar 绑定对应帧 SHA-256；帧变更后阻断过期标注；拒绝符号链接帧/sidecar。
- [x] 新增相邻帧关键点平均位移（pose discontinuity）与三帧中间帧偏离首尾插值（pose jitter）候选。
- [x] 新增 pose-continuity-audit、quality-review-pose-create CLI，并接入持久化人工审核队列及去重。
- [x] 测试文件 tests/test_pose_audit.py 已编写，覆盖跳变、抖动、缺少 sidecar、帧哈希过期、模型版本一致性、坐标/阈值校验、审核队列和 CLI。
- [ ] V0.3.9 尚未完成 CI 验证；Ubuntu/Windows × Python 3.10/3.12 四项全绿后才能合并。
- [ ] 本阶段不从像素推断姿势；必须由外部姿势模型或人工提供 sidecar。快速动作、遮挡和有意姿势变化会造成候选，真实动画素材校准待完成。
- [ ] 后续：真实 pose provider 接入、场景/姿势语义模型验收、GUI 审核面板、FrameOps 返工联动、Krita/OpenToonz 实机工作流。

## 已完成版本基线 — V0.3.8 Scene/Environment Reference Audit（PR #35 已合并）

- [x] PR #35 squash 合并 SHA：ca8af7ec2a26af490eff53fccbd4dc98bd41e9b6。
- [x] PR-head run 49477846944 四项全绿：Ubuntu Python 3.10/3.12 各 266 passed、1 skipped；Windows Python 3.10/3.12 各 267 passed。
- [x] approved environment/scene references 纳入视觉候选，finding 类别 POSSIBLE_SCENE_ENVIRONMENT_DRIFT。
- [x] 每个 usage 优先主参考；没有主参考时选已有权重排序的第一张支持参考。
- [x] 排除 archived/non-approved 参考；候选仍只进入人工审核，不自动判断或修改帧。
- [x] Windows 500-frame FrameOps 合成性能测试阈值从 60s 调整到 90s（实测 66.22s）；这是 hosted CI 容差，不是生产性能承诺。
- [ ] PR #35 合并后的 main push run 49478905320 被后续文档同步替代；最新 main 文档 push run 49479026079 正在验证。

## 已完成版本基线 — V0.3.7 HTTP Visual Embedding Provider（PR #33 已合并）

- [x] V0.3.6 PR #32 已 squash 合并至 main，merge SHA：`bd114e1c511130b1dacf7ed75424c884a0991874`。
- [x] 从 main `7dce91135611eda314c9d5b9d69bef967690f56c` 创建 V0.3.7 分支 `feat/v0.3.7-visual-embedding-provider`。
- [x] 新增通用 HTTP 图像 Embedding Provider：显式网络上传 opt-in、HTTPS/loopback 限制、重定向拒绝、超时与请求/响应大小限制、错误脱敏。
- [x] 候选证据扩展：embedding 模型/Provider 版本、请求 ID、帧哈希、参考哈希、归一化余弦距离。
- [x] CLI 仍默认 builtin 且离线；远端调用必须提供 endpoint/model 并显式添加 `--allow-network-upload`。
- [ ] V0.3.7 PR-head 与合并后 main push 的 Ubuntu/Windows × Python 3.10/3.12 CI 结果待核实。
- [ ] 真实本地/远端视觉服务兼容性、模型质量、隐私/保留策略和阈值校准仍需用户环境验收；CI 不发送图像。

## 已完成版本基线 — V0.3.6 Visual Reference Descriptor（PR #32 已合并）

- [x] PR #31 V0.3.5 已 squash 合并，merge SHA：7d32fb495d5ad6d903c5d04ff693c383c06d5888。
- [x] V0.3.5 合并后 main push run 49471030806：Ubuntu/Windows × Python 3.10/3.12 四项全部成功。
- [x] PR #32 已 squash 合并至 main：https://github.com/heardof/ai-animation-studio/pull/32
- [x] V0.3.6 merge SHA：bd114e1c511130b1dacf7ed75424c884a0991874；main HEAD 已核实为同一提交。
- [x] 最终 PR-head workflow run 49473068521：四项全部成功。Ubuntu Python 3.10/3.12 各 239 passed、1 skipped；Windows Python 3.10/3.12 各 240 passed。
- [x] 新增 VisualDescriptorProvider 接口与 builtin-color-layout-v1（4×4 RGB 布局 + RGB 直方图）；可注入 mock/未来 embedding provider。
- [x] 对比 Shot 登记帧与当前 APPROVED 的角色/道具/风格主参考；引用前校验项目内路径、大小、SHA-256，并拒绝符号链接参考目录。
- [x] 超阈值结果写入持久化人工审核队列，记录参考 ID/版本/hash、provider/version、距离和阈值；支持去重；不自动批准或修改帧。
- [x] CLI：quality-review-visual-create；包版本提升至 0.3.6；README、TEST-REPORT、ACCEPTANCE 已同步。
- [x] PR #32 合并提交 push run 49473757448 因后续文档同步被取消；最新主线文档提交 push run 49473857986 已四项全绿（Ubuntu/Windows × Python 3.10/3.12）。
- [ ] 当前描述器只检测颜色/粗布局差异，不识别角色身份、服装语义、姿势或道具类别；真实动画素材校准仍待完成。
- [ ] 下一阶段：增加可选语义 embedding provider 适配层（本地/远端），必须先落实超时、响应体限制、错误脱敏、来源/模型版本、mock 测试和隐私/网络开关，再开展真实模型验收。
- [ ] 场景/环境参考、姿势/keypoint 比较、GUI 审核面板、FrameOps 返工联动及 Krita/OpenToonz 实机工作流仍待后续。

# AI Animation Studio — 后续任务总交接清单

## 当前开发状态 — V0.3.3 Quality Review（PR #29 已合并）

- [x] PR #29 已 squash 合并至 main：https://github.com/heardof/ai-animation-studio/pull/29。
- [x] Merge SHA：`f447bbba2b843ccc10be9e4cb074b33c70f82045`。
- [x] PR-head workflow run `49466875209` 四项全绿：Ubuntu Python 3.10/3.12、Windows Python 3.10/3.12 全部成功。
- [x] 持久化质量审查 finding、候选去重、人工决定、审查人/说明/时间与审计事件；CLI 支持 create/list/decide/history。
- [x] 检测仅生成候选，不自动批准、不修改帧、不声称语义视觉理解。
- [ ] 合并后 main push workflow 需要独立核实；PR-head 四格成功不代表 post-merge CI 已成功。
- [ ] 真实动画师阈值校准、真实 Provider 语义一致性、GUI 审查面板、逐帧批注与 FrameOps 返工队列仍待后续。


> 本文档以“尚未完成、后续必须做”为主体。只有代码、测试和验收证据齐备后，才能将待办 `[ ]` 改为 `[x]`。每次开发结束必须更新本文件、README、TEST-REPORT、ACCEPTANCE，并生成版本包。

## 1. 当前基线

- 当前仓库 main 基线：**V0.3.0**（V0.2.8 参考资产库、V0.2.9 图像规格检查和 V0.3.0 Shot 级参考资产绑定均已合并）。
- 当前开发目标：**V0.3.1 Shot 参考图注入 Provider**。作业创建时保存已审批参考资产版本快照；每次请求前校验审批状态、版本、项目内路径、文件大小与 SHA-256；参考图随端点关键帧一并进入多图 multipart 请求。真实 Provider 多图兼容性和模型视觉一致性仍需实机验收。
- 技术基础：Python 3.10+、SQLite、CLI；目标平台为 Windows / Linux；macOS 不在支持范围。
- 已有基础：项目/任务/专家/镜头/帧/资产/版本/缺陷/审计数据；暂停与用户接管；OpenAI-compatible 文本 Provider 和串行 AI Director；Krita ORA 模板与安全副本导出；V0.1.3 PNG 帧批次导入和 OpenToonz 可执行文件探测；V0.1.4 常见栅格图像、预览、批次清单、幂等导入和归档回滚。
- 已完成项只作为基线，不是本清单的主要内容。真实 Krita / OpenToonz 运行仍需用户机器验收。
- 用户最高控制权：随时暂停、接管、锁定素材；任何 AI 或自动化流程不得绕过。

## 2. 未完成任务总清单

### A. OpenToonz 深度适配
- [ ] 在 Windows / Linux 分别验证 OpenToonz 可执行文件发现与版本识别；macOS N/A。
- [ ] 调研并确认各平台、各版本可用的场景文件格式与 CLI 能力；禁止假设存在未验证命令。
- [x] `.tnz` XML 通用只读解析：提取可识别的尺寸、帧率及 level/column/exposure-like 节点（真实版本语义仍待实机确认）。
- [ ] 在用户确认后创建可被 OpenToonz 实际打开的场景模板。
- [x] 为已登记帧批次生成 level / column / exposure 映射计划 JSON（仅计划，不写入场景）。
- [x] 实现 OpenToonz +extras 导入包 staging、目标 level/列/行计划、源/包 SHA-256 校验、manifest/mapping-plan 校验、READY/IMPORTED/DETACHED/ARCHIVED 生命周期及安全归档；失败的文件 staging/DB 登记会清理或回滚。
- [ ] 自动修改 .tnz、写入 exposure table、在软件中保存/重开仍未实现；当前必须由用户在 OpenToonz GUI 执行 Level → Load Level、放入 Xsheet 并保存。
- [ ] 实机验证场景打开、保存、重开和逐帧播放；记录软件版本与验收证据。

### B. 逐帧生产管理完善
- [x] 支持 JPEG、TIFF、WebP、BMP 等常见栅格格式（Pillow 可选依赖；PSD 未实现）。
- [x] 支持批次联系表和 GIF 逐帧播放预览；缩略图缓存仍待实现。
- [x] 帧率转换支持保持帧号、最近帧重采样、降帧和复制帧策略，需明确批准后执行；每次转换保留源批次、备份帧/资产/Shot 元数据并提供专用回滚。该能力只重采样/复制既有绘图，不生成 AI 中间帧。
- [x] 支持批次登记、重复导入幂等保护和归档回滚；镜头版本与批次差异管理仍待实现。
- [ ] 支持图像色彩空间、位深、透明通道、尺寸与画布基准校验。
- [x] 批次差异报告新增清单 SHA-256 完全一致的重复帧组与不完整帧元数据；近似帧沿用 Shot 感知连续性审计，不在批次 diff 中推断。异常只报告，不隔离/修改帧。\n- [ ] 自动隔离异常帧和跨批次近似帧筛选仍待实现。
- [ ] 支持断点续传、批次取消、失败重试和幂等导入。
- [ ] 将帧批次、帧状态和版本变化完整呈现在审计记录中。

### C. AI 图像生成与可编辑资产
- [x] 建立统一图像生成 Provider 协议，并实现 OpenAI-compatible /images/edits 适配器；本地服务仅在兼容该 HTTP 协议时可直接使用，原生 ComfyUI 等仍需专用适配器。
- [ ] 建立完整的角色、场景、道具、风格参考图资产规范与可检索引用关系（当前仅持久化中间帧作业的两张端点图和哈希）。
- [ ] 生成分镜草图、角色设定、背景和关键帧图像；真实调用必须保存原始输出和元数据。
- [x] 中间帧生成元数据记录提示词、模型、Provider、请求 ID、生成时间、端点帧哈希、输出 SHA-256 与尺寸；通用提示词版本库、随机种子/费用追踪仍待实现。
- [ ] 将生成结果转换为可编辑图层/资产；明确区分扁平图与真正分层文件。
- [x] 中间帧支持逐帧人工接受/拒绝；接受后以 AI_DRAFT FRAME asset/version 登记。局部重绘、人工锁定与已接受帧的历史回滚仍待实现。
- [ ] 建立版权、肖像、素材来源和生成内容风险记录。

### D. Krita 深度集成
- [ ] 用户机器真实验证 ORA 导入和 KRA / ORA CLI 导出。
- [ ] 调研 Krita Python 插件接口，制作可安装/卸载的桥接插件。
- [ ] 获取文档画布、图层、可见性、图层名称和合成状态。
- [ ] 实现创建图层、导入参考图、图层命名与导出等可审计操作。
- [ ] 实现 AI 草图/线稿/上色结果进入独立图层，绝不覆盖用户锁定图层。
- [ ] 提供用户确认弹窗或待执行操作队列；允许随时中止。
- [ ] 验证不同 Krita 版本兼容性和异常恢复。

### E. 逐帧动画生产能力
- [ ] 定义关键帧、原画、动画检查、清稿、上色、中间帧等状态机。
- [ ] 实现角色结构/骨骼/姿态参考与镜头连续性约束。
- [x] 实现关键帧到中间帧的 Provider 请求工作流、逐帧持久化检查点、失败重试和逐帧人工审核；真实模型动作连续性仍须人工验收。
- [ ] 实现线稿清理、上色、阴影、高光和图层分离流程。
- [ ] 实现帧间一致性检查（角色外观、比例、服装、道具、背景和镜头）。
- [ ] 支持局部返工，不因单帧修改而静默覆盖其他帧。
- [x] 实现人工逐帧批准/拒绝；批量批准和 GUI 审核面板仍待实现。

### F. Blender / FFmpeg / 音视频合成
- [ ] Blender 可执行文件发现、版本探测和真实场景导入验收。
- [ ] 设计 2D / 2.5D 镜头、景深、镜头运动和场景合成流程。
- [ ] FFmpeg / ffprobe 参数化适配，验证编码器、容器和平台差异。
- [ ] 实现镜头预览、代理文件、渲染队列、暂停、取消和失败重试。
- [ ] 实现音频对白、配乐、音效、字幕与时间轴同步。
- [ ] 实现分辨率、帧率、码率、色彩和音频规格配置。
- [ ] 输出 MP4 / MOV / 图像序列等交付格式，并生成渲染报告和哈希。

### G. 桌面 GUI 与人工接管工作台
- [ ] 选定跨平台桌面 GUI 技术栈并验证打包方案。
- [ ] 项目仪表盘：任务状态、进度、风险、待审核事项。
- [ ] 分镜/镜头管理界面与镜头时间线。
- [ ] 帧序列浏览器：缩略图、播放、差异比较、帧号跳转。
- [ ] 资产浏览器：版本、锁定、来源、哈希、关联镜头。
- [ ] AI Director 专家工作流面板，显示输入、输出、模型、状态和成本。
- [ ] 人工接管：暂停队列、编辑输出、锁定资产、继续或取消任务。
- [ ] 操作确认、撤销/重做、快捷键和无障碍支持。

### H. AI Director 与模型可靠性
- [ ] 支持更多文本模型 Provider 和本地模型服务。
- [ ] 从串行岗位扩展为可配置 DAG 工作流；并行执行必须有资源/依赖控制。
- [ ] 专家输出使用结构化 Schema，失败时校验、重试或转人工。
- [ ] 增加上下文裁剪、项目记忆、资产检索和引用追踪。
- [ ] 记录 Token、延迟、费用、请求 ID、模型版本和失败原因。
- [x] OpenAI-compatible LLM Provider 请求超时值校验（1–600 秒）及显式启用的瞬时 HTTP 错误重试/退避已实现；[ ] 主动限流、断路器和请求中途取消仍待实现。
- [ ] 所有模型输出默认待审核，不能自动提升为最终资产。

### I. 质量控制与自动审查
- [ ] 图像质量检测：模糊、噪点、尺寸、透明边缘、空白帧和损坏文件。
- [ ] 动画质量检测：闪烁、抖动、角色漂移、帧间跳变和穿帮。
- [ ] 镜头连续性与角色一致性检查。
- [ ] 音视频质量检测：黑帧、静音、音画不同步、编码错误。
- [ ] 缺陷分级、定位、截图/帧引用、责任岗位和复测闭环。
- [ ] 质量门禁规则可配置，禁止仅凭模型自评放行。

### J. 执行引擎、资源与安全
- [ ] 统一后台任务队列、并发限制、优先级和资源调度。
- [ ] 长任务进度、取消令牌、断点恢复和崩溃恢复。
- [ ] CPU / GPU / 内存 / 磁盘监控与容量预警。
- [ ] 外部工具调用白名单、参数校验、超时和日志脱敏。
- [ ] API Key 使用系统密钥库或环境变量；禁止写入仓库、日志和交接文档。
- [ ] 项目路径隔离、路径穿越防护、文件大小限制和恶意文件检查。
- [ ] 数据库迁移、备份、恢复和并发访问测试。

### K. 跨平台、安装与发布
- [ ] Windows 10/11 安装与运行验收。
- [x] macOS Intel / Apple Silicon 安装与运行验收 N/A（用户明确排除 macOS 支持）。
- [ ] Linux 主流发行版安装与运行验收。
- [ ] 外部软件路径配置、中文/空格路径、权限和非管理员运行测试。
- [ ] 制作安装包、首次启动向导、依赖检查和卸载程序。
- [ ] 建立版本迁移、兼容性矩阵、升级/回滚方案。
- [ ] CI 自动化测试、静态检查、安全扫描和构建产物校验。

### L. 测试、文档与验收
- [ ] 为每个外部工具建立真实安装环境端到端验收记录。
- [ ] 建立端到端样例项目：从需求、分镜、角色、关键帧到视频输出。
- [ ] 建立性能基准：帧批次规模、内存、导入速度、渲染耗时。
- [ ] 建立故障注入测试：断网、磁盘满、进程崩溃、权限不足和模型超时。
- [ ] 每个版本更新 README、HANDOVER、TEST-REPORT、ACCEPTANCE。
- [ ] 每个版本构建 ZIP 并校验完整性；上传 ZIP 和关键文档到 Library。
- [ ] 验收报告区分自动化测试、模拟测试、真实软件测试和用户验收。

## 3. 版本路线建议

| 版本 | 主要目标 | 状态 |
|---|---|---|
| V0.1.3 | OpenToonz 探测 + PNG 帧批次基础管理 | 已实现代码；真实 OpenToonz 未验收 |
| V0.1.4 | 帧预览、常见图像格式、批次幂等/归档回滚 | 已实现基础版；跨平台和大批次未验收 |
| V0.2.0 | OpenToonz 场景只读检查与曝光映射计划 | 已实现基础版；原生写入和实机验收未完成 |
| V0.2.2 | FrameOps 校验、检查点、分批执行与恢复流程 | 已合入 main |
| V0.2.3 | FPS 转换计划/审批/执行/回滚 | 已合入 main；四格 CI 全通过 |
| V0.2.4 | OpenToonz +extras 栅格导入包与人工 Xsheet 工作流 | 已合入 main；真实 GUI 导入验收待做 |
| V0.2.5 | OpenToonz 场景安全加固 | 已合入 main；PR CI 四格通过 |
| V0.2.6 | AI 图像编辑 Provider + 中间帧检查点与逐帧审核 | 本分支实现中；CI 待验证 |
| V0.3.0 | 通用图像生成、参考资产管理与可编辑图层资产 | 待开发 |
| V0.4.0 | 关键帧/中间帧生产与审核 | 待开发 |
| V0.5.0 | Blender / FFmpeg 合成渲染 | 待开发 |
| V0.6.0 | 跨平台桌面 GUI 与人工接管 | 已合入 main；实机验收待做 |
| V0.7.0 | 质量检测、资源调度和恢复机制 | 待开发 |
| V1.0.0 | 完整端到端工作流、Skill 文档、FFmpeg 交付、预检/导出/备份恢复与包发布 | Skill/代码/测试/Windows 实机 FFmpeg 与备份恢复已验证；Krita/OpenToonz/Blender GUI 实机验收待用户环境 |

## 4. V0.1.3 本次实现基线

- [x] OpenToonz 可执行文件发现和非破坏性版本探测逻辑（模拟进程测试）。
- [x] PNG 帧序列解析、帧号排序、重复帧/缺帧/越界/尺寸检查。
- [x] 帧批次复制到项目工作区，原始文件保持不变。
- [x] 复制后 SHA-256 校验，生成 JSON 批次清单。
- [x] SQLite 帧登记使用单次事务；重复登记被拒绝。
- [x] 暂停/用户接管/取消/阻塞状态禁止批次导入。
- [x] README、测试报告、验收清单和本交接文档更新。
- [ ] 用户电脑真实 OpenToonz 探测与版本兼容验收。
- [ ] OpenToonz 场景/曝光表读写和自动化。
- [ ] JPEG/TIFF/PSD 等格式、预览、播放和批次回滚。

## 5. 每次开发任务的强制交接模板

每次任务必须写清：
1. 版本号、日期、任务目标。
2. 新增/修改文件与关键实现。
3. 实际执行的测试命令和原始结果。
4. 模拟测试、真实软件测试、用户验收分别列明。
5. 已完成、未完成、已知限制和风险。
6. 下一步优先级及可执行命令。
7. ZIP 文件名、大小、完整性校验结果、Library 上传结果。

不得把“代码已写”写成“软件集成已验收”；不得把 Fake Runner 写成真实软件测试；不得把图像占位、透明画布或文本提示词写成已生成动画素材。

## 6. V0.1.4 实施记录

- [x] JPEG/TIFF/WebP/BMP 读取（Pillow 可选依赖）。
- [x] 联系表 JPG 与 GIF 帧预览。
- [x] `frame_batches` 持久化批次表、内容指纹与 manifest。
- [x] 同一批次重复导入返回 `ALREADY_IMPORTED`。
- [x] `frame-batch-list` 列表命令。
- [x] `frame-batch-rollback` 将批次归档、撤销帧登记，保留归档文件。
- [x] 26 项自动化测试通过；编译与 CLI 检查通过。
- [ ] Windows/Linux 实机验收和大批次性能测试。
- [ ] PSD 图层保真、缩略图缓存、断点续传与帧率转换。

## 7. 当前下一优先级

**先完成 V0.2.2 集成验收，再进入 V0.2.3**。当前 FrameOps 源码已经进入代码分支，但新增测试、全量测试、故障恢复、并发/磁盘压力和三平台验证尚未执行。完成这些门禁后，再优先使用真实 OpenToonz 场景样本验证 `.tnz` 解析与版本差异，完成导入预览、备份、人工确认、失败回滚，并在真实软件中打开、保存、重开和播放验收。

## 7. V0.2.0 实施记录（本轮）

### 已完成
- [x] 新增 `studio/opentoonz_scene.py`：只读解析 `.tnz` XML，输出可识别的画布、帧率、level、column、xsheet 和 exposure-like 节点。
- [x] XML 安全限制：拒绝超过 64 MiB 的场景文件及 DOCTYPE/ENTITY 声明。
- [x] 新增帧批次到 OpenToonz 的映射计划生成器，输出候选 level 名称、column 编号、xsheet 行和源帧路径。
- [x] 对 FPS 和画布尺寸差异生成警告；检查帧清单路径存在。
- [x] 新增 CLI：`opentoonz-scene-inspect`、`opentoonz-map-plan`。
- [x] 映射计划只生成 JSON，不改写 `.tnz`，不生成伪造的原生 level 文件。
- [x] 新增 4 项测试；全量测试 30 passed。

### 仍未完成（下一步必须做）
- [ ] 由用户提供真实 OpenToonz 生成的 `.tnz` 样本，验证解析器对真实 XML 字段的理解。
- [ ] 建立真实 OpenToonz level 文件生成/导入机制，优先研究官方支持的文件格式或脚本 API。
- [ ] 将映射计划转为可导入曝光表，并在真实软件中打开、保存、重开、播放验收。
- [ ] 实现目标场景备份、写入前 diff 预览、用户确认、失败恢复。
- [ ] 完成 Windows/Linux 的真实软件兼容矩阵；macOS 不属于目标平台。

### 已知限制
- `.tnz` XML 的字段结构与语义可能随 OpenToonz 版本变化；当前为通用只读解析器，不承诺完整语义覆盖。
- `opentoonz-map-plan` 是导入建议，不是实际场景导入。
- 本轮没有真实 OpenToonz 安装环境，未执行实机端到端测试。


## 8. V0.2.2 FrameOps 交接记录（2026-12-15）

### 已交付（本地集成包记录；以本地包及测试报告为依据）
- [x] 帧文件 SHA-256 与图像尺寸校验。
- [x] SQLite 任务记录与逐帧检查点。
- [x] 分批执行及断点恢复流程。
- [x] 失败帧重试与操作取消入口。
- [x] 项目暂停/人工接管状态保护。
- [x] 帧率转换计划与人工审批入口（计划审批，不直接改写帧内容）。
- [x] 帧批次差异比较能力。
- [x] 操作审计记录。
- [x] 对应 CLI：`frame-ops-create-verify`、`frame-ops-run`、`frame-ops-resume`、`frame-ops-retry`、`frame-fps-plan`、`frame-fps-approve`、`frame-batch-diff`。
- [x] FrameOps 补丁自带测试在隔离测试环境中 25 passed（使用临时兼容 shim 提供上游 `studio.frames.image_dimensions` 与 `studio.util` 接口）。
- [ ] 尚未在完整仓库中运行全量测试；不得将上述 25 项局部测试视为集成验收。

### 必须继续完成（源码已入分支，以下是验收门禁）
- [x] 在 `studio/frameops.py` 加入仓库原生 FrameOps 实现；新增 `tests/test_frameops.py` 测试。
- [x] 将 FrameOps CLI 命令接入 `studio/cli.py`，并更新 README、测试报告、验收清单与版本号。
- [ ] 在干净环境按 README 安装依赖并运行全量测试；当前新增测试尚未执行，不能标记集成验收通过。
- [ ] 验证进程中断、机器重启、SQLite 锁、磁盘空间不足等情况下的检查点恢复。
- [ ] 验证多进程并发下取消、暂停、人工接管与恢复之间不存在竞态或绕过保护。
- [ ] 对大批次执行性能与内存测试。
- [x] FrameOps 逐帧校验、重试、取消请求、FPS 审批和批次差异均写入审计事件。
- [x] FPS 转换执行器已在 V0.2.3 实现：独立计划/审批/执行、源批次保留、备份校验及专用回滚；详见本文末尾 V0.2.3 记录。
- [x] 批次差异比较覆盖新增、删除、哈希变化、尺寸变化和未变化帧。
- [ ] 完成 Windows / Linux 的 CLI 与 SQLite 行为验证；本项目 CI 不再安排 macOS。
- [ ] 将逐帧状态与现有 frames/assets 版本生命周期完整关联，并验证批次回滚语义。

### 本次 GitHub 同步状态
- [x] GitHub App 安装已检测到，账户为 `heardof`，仓库选择范围为 all。
- [x] 文档交接 PR #1 已创建并保持 Open（尚未合并）。
- [x] 本代码分支 `feature/v0.2.2-frameops-code` 已提交 FrameOps 模块、CLI、测试与文档。
- [x] 代码 PR #2 已存在并保持 Open（尚未合并）。
- [ ] 代码 PR #2 的 CI、完整测试与代码审查尚未完成。

## 9. 后续版本必须完成的阶段门禁

1. **V0.2.4 OpenToonz**：导入包已支持 +extras 暂存、SHA-256 清单、Xsheet 映射、人工导入确认和安全归档；仍需用户在真实软件中完成 Load Level、放入 Xsheet、保存/重开/播放验收。
2. **V0.2.4 Krita**：可安装桥接插件、图层读写、锁定图层保护、真实 KRA/ORA 往返验收。
3. **V0.2.6 AI 中间帧**：OpenAI-compatible 图像编辑 Provider、端点关键帧输入、逐帧检查点、失败重试、人工逐帧审核；真实模型质量/成本/并发策略仍待验收。
4. **V0.4.x 逐帧动画生产**：关键帧/中间帧工作流、帧间一致性、逐帧审核、局部返工与版本回滚。
5. **V0.5.x 合成渲染**：Blender/FFmpeg 适配、音画同步、渲染队列、暂停/取消/恢复、成品校验。
6. **V0.6.x 桌面工作台**：跨平台 GUI、项目/镜头/帧/资产浏览、人工接管与操作确认。
7. **V0.7.x 质量与执行引擎**：自动质检、资源调度、故障恢复、安全隔离和审计闭环。
8. **V1.0.0 正式发布**：端到端样例项目、跨平台安装验收、性能/故障测试、文档与安装包完整交付。

所有阶段都必须保留用户随时暂停、接管、锁定资产和拒绝 AI 输出的最高权限。未通过真实软件验收的集成不得标记为完成。


## 10. 2026-12-15 补丁复核补充

- ZIP 原始包 SHA-256：`ec5a879b85c0133f5111eaf1fc26bea306290ed616f20ff18946bc538f83ef69`。
- 修订版本地 ZIP：`AI-Animation-Studio-V0.2.2-FrameOps-Integration-REV1.zip`；测试报告已修正，明确 25 项测试的隔离测试边界。
- 独立测试：`python -m pytest -q tests` → **25 passed**；`python -m compileall -q studio tests` → 通过。
- 测试环境使用临时 shim 补足未随 overlay ZIP 提供的上游模块；shim 未包含在补丁中。因此本结果只证明 FrameOps 补丁自带逻辑测试通过，不证明完整仓库集成通过。
- 直接在 overlay ZIP 上运行 pytest 的首次收集失败，原因是 overlay 不包含上游 `studio.frames`；这属于补丁包结构预期，不应隐藏。
- 下一门禁：在本分支完整仓库执行新增测试和全部上游测试，审查差异、运行 CLI 冒烟，再完成故障/性能/跨平台验收。


## 11. V0.2.2 仓库原生实现同步（2026-12-15）

### 已提交到 `feature/v0.2.2-frameops-code`
- [x] 新增 `studio/frameops.py`：持久化 FrameOps 作业、逐帧检查点、SHA-256 与尺寸校验、分批执行、暂停保护、取消请求、失败帧重试、FPS 计划/审批记录、批次差异比较。
- [x] 新增 `tests/test_frameops.py`：覆盖作业持久化、分批恢复、哈希失败与重试、暂停/取消、FPS 审批、批次差异、路径越界和终态幂等。
- [x] `studio/cli.py` 新增命令：`frame-ops-create-verify`、`frame-ops-run`、`frame-ops-resume`、`frame-ops-retry`、`frame-ops-cancel`、`frame-fps-plan`、`frame-fps-approve`、`frame-batch-diff`。
- [x] `studio/core.py` 初始化环境报告增加 FrameOps 能力状态。
- [x] `pyproject.toml` 版本号更新为 0.2.2。
- [x] README、TEST-REPORT、ACCEPTANCE 同步更新。
- [x] 新增 `.github/workflows/tests.yml`，配置 Python 3.10/3.12 × Ubuntu/Windows 自动测试矩阵；按用户要求不安排 macOS。
- [x] GitHub Actions run #9：Ubuntu 与 Windows 的 Python 3.10/3.12 四个矩阵单元全部通过，每个单元全量测试 43 passed，compileall 通过。
- [x] 新增的 12 项 FrameOps 测试及上游全量测试已在四个矩阵单元通过。
- [x] 本轮将 CI 操作系统矩阵收敛为 Ubuntu/Windows，移除 macOS；新配置提交后等待新一轮 Actions 确认。
- [ ] 进程/机器中断恢复、SQLite 锁、磁盘满、多进程竞态、大批次压力和 Windows/Linux 实机测试仍未执行。

### 实现边界
- FrameOps 目前是验证/管理层，不会修改源图像，不会写入 OpenToonz 场景。
- FPS 方案最初仅保存审批；该限制已由 V0.2.3 执行器取代，支持四类 copy-on-write 最近帧转换及 SHA-256 备份回滚。
- 每次 `frame-ops-run` 最多处理一个配置批次；仍有待处理帧时，需再次执行 `frame-ops-resume` 或 `frame-ops-run`。
- 当前实现是按 HANDOVER 验收要求重建的仓库原生实现，并非从此前本地 overlay ZIP 逐字节恢复；此前 25 passed 仍仅属于隔离补丁测试结果。
- 代码 PR #2 已包含本轮提交；CI 与完整仓库验收仍是合并前门禁。

### 下一步执行顺序
1. 干净 checkout 本分支，安装项目与 pytest 依赖。
2. 执行 `python -m compileall -q studio tests`、`python -m pytest -q tests/test_frameops.py`、`python -m pytest -q`。
3. 修复全部集成失败后，执行 CLI 冒烟与故障/性能测试。
4. 完成三平台验证后，再考虑 PR #2 合并。


## 12. CI 范围调整（2026-12-15）

- [x] 按用户明确要求，GitHub Actions 不再测试 macOS。
- [x] `.github/workflows/tests.yml` 的操作系统矩阵调整为 Ubuntu 与 Windows，Python 版本保持 3.10/3.12（共 4 个 CI 单元）。
- [x] 已有 run #9 的 Ubuntu/Windows 四个单元全部通过，均为全量测试 43 passed；但该 run 使用旧矩阵配置。
- [x] 本次移除 macOS 的新 workflow 已由 PR #70 最终 CI run `50697683124` 验证；Ubuntu/Windows × Python 3.10/3.12 四格测试全部成功。
- [ ] 后续每完成一个开发/修复/测试事项，必须在同一轮提交中更新本文件：勾选已完成项、记录验证结果、明确剩余任务和下一步；不得只更新 README 或 PR 描述而遗漏 HANDOVER。
- [ ] 剩余工程验收：物理磁盘耗尽、生产分辨率/大批次性能、网络文件系统锁、多进程暂停/接管边界、Windows/Linux 实机验证及真实 OpenToonz 场景读写。FPS 执行器和帧资产生命周期关联已完成代码实现，当前版本 CI 待验证。


### 本轮执行记录（CI 矩阵调整后）
- [x] 已移除 macOS runner，CI 现在只运行 Ubuntu/Windows × Python 3.10/3.12。
- [x] 已同步更新 `docs/TEST-REPORT-V0.2.2-REV1.md`、`docs/ACCEPTANCE.md` 与 PR #2 描述。
- [x] 新配置已触发 GitHub Actions run `49415399434`。
- [ ] 新 run 当前排队中；待四个 Ubuntu/Windows job 全部完成并记录实际测试结果。


### 2026-12-15 — FrameOps 并发领取保护（待 CI 验证）
- [x] 发现 `run_job` 原先无原子领取门禁：两个进程可能同时把同一 READY 作业切为 RUNNING，并读取相同 PENDING 检查点。
- [x] `studio/frameops.py` 改为 SQLite 条件更新（仅 `status='READY' AND cancel_requested=0` 可领取）；更新行数不是 1 时拒绝启动，避免重复 runner 同时处理帧。
- [x] `tests/test_frameops.py` 新增重入 runner 回归测试，模拟第二个 runner 在首个 runner 执行帧时抢占同一作业。
- [ ] 新增回归测试尚待 GitHub Actions 验证；不能提前记为测试通过。
- [ ] 此保护属于作业级原子领取，不等于完整的多进程暂停/取消/人工接管竞态证明；仍需独立进程与故障注入测试。
- [ ] 后续继续验证 SQLite 锁等待、进程崩溃后 RUNNING 作业恢复策略、磁盘满和大批次内存。


### 2026-12-15 — 首轮并发保护 CI 失败修复
- [x] 首轮新 CI（run `49415629792`）在 Ubuntu/Python 3.10 暴露 2 项失败：取消请求在启动前应直接完成取消；新增重入测试错误解包 `setup_batch` 返回值。
- [x] 修正 `run_job`：发现持久化取消请求时，先将作业置为 `CANCELLED` 并写审计事件，再返回；不会尝试领取作业。
- [x] 修正重入测试 fixture，按四项返回值正确接收。
- [ ] 修复提交后的新 CI 结果待验证；旧 run 的失败仍保留为历史证据，不覆盖、不隐藏。

- [x] 修复提交已触发新 GitHub Actions run `49415743723`，矩阵为 Ubuntu/Windows × Python 3.10/3.12（4 jobs）；当前状态 `queued`，等待结果。


### 2026-12-15 — FrameOps 进程锁与崩溃恢复（CI 待验证）
- [x] 新增每个 FrameOps 作业独立的 OS 文件锁：POSIX 使用 `flock`，Windows 使用 `msvcrt.locking`；锁在 runner 进程退出/崩溃时由操作系统释放。
- [x] `run_job` 在整个批次执行期间持有作业锁；同一作业被其他进程重复启动时返回明确错误。
- [x] `resume_job` 必须先取得同一作业锁，再检查状态；仅锁可取得时才把遗留 `RUNNING` 改回 `READY`，活跃 runner 持锁时不允许恢复覆盖。
- [x] 崩溃时尚未提交的当前帧仍保持 `PENDING`，恢复后重新验证该帧；已经提交的帧检查点不会重复回滚。
- [x] 恢复时保留用户已提交的取消请求：检测到取消请求就落为 `CANCELLED`，不清除取消意图。
- [x] SQLite 连接显式配置 10 秒 busy timeout，减少短暂写锁竞争导致的瞬时失败。
- [x] 新增跨进程锁占用/进程终止后恢复测试，以及 SQLite 写锁等待测试。
- [ ] 新增跨进程与锁等待测试需等待 Ubuntu/Windows × Python 3.10/3.12 CI 通过后再标记验收。
- [ ] OS advisory lock 在本地工作区验证；网络文件系统/共享盘锁语义不在本轮实测范围。
- [ ] 仍需补磁盘满、超大批次性能/内存、暂停/取消多进程边界竞态测试。


### 2026-12-15 — 取消边界竞态补强（CI 待验证）
- [x] 批次最终状态现在使用单条 SQLite 条件更新决议取消请求，避免最后一帧处理完成与 `cancel_job` 同时发生时，`COMPLETED` 覆盖用户取消。
- [x] 新增“最后一帧验证期间到达取消请求”的回归测试，预期作业最终为 `CANCELLED`，已验证帧保留检查点，剩余帧保持 `PENDING`。
- [x] 新增遗留 `RUNNING + cancel_requested=1` 的恢复测试，恢复操作保留取消意图并终结为 `CANCELLED`。
- [x] 调整 Runner 状态测试，不依赖 Windows/POSIX 对同进程重复文件锁的不同实现细节；真正跨进程互斥由子进程测试覆盖。
- [ ] 上述更新后的全矩阵 CI 尚待通过；未通过前不标记验收完成。


### 2026-12-15 — Atomic runner claim regression CI result
- [x] 修复后的 run `49415743723` 四个 CI 单元全部成功：Ubuntu/Python 3.10、Ubuntu/Python 3.12、Windows/Python 3.10、Windows/Python 3.12。
- [x] Ubuntu/Python 3.10 日志确认全量测试 **44 passed**；其余三个矩阵单元结论均为 `success`。
- [x] 该结果验证原子领取、启动前取消处理及重入 Runner 回归测试；不代表本轮新增的 OS 文件锁、进程崩溃恢复、SQLite busy-timeout 已通过。
- [ ] 新增进程级锁/崩溃恢复/SQLite 写锁测试由后续 run `49416448066` 验证；该 run 当前排队中。


### 2026-12-15 — 恢复期间取消请求不丢失
- [x] `resume_job` 的状态变更加入 `cancel_requested=0` 条件，并移除无条件清零取消标记；取消请求若与恢复同时到达，将被原子检测并转为 `CANCELLED`。
- [x] `run_job` 在 Runner 状态校验前优先处理已存在的取消请求；取消请求可在项目暂停期间完成终结，不被暂停保护挡住。
- [x] 新增取消请求与恢复状态更新交错测试，以及项目暂停期间取消的测试。
- [ ] 这组最新竞态补丁尚待新 CI 矩阵验证；请以 run `49416448066` 及其后续提交触发的最新 run 为准。


### 2026-12-15 — 磁盘满故障注入与 500 帧基准测试（CI 待验证）
- [x] 新增磁盘满故障注入：模拟 SQLite 在逐帧检查点提交时抛出 `OperationalError: database or disk is full`。
- [x] 验证检查点事务回滚后当前帧仍为 `PENDING`、作业保留 `RUNNING`，恢复 DB 写入后可通过 `resume_job` 重新校验。
- [x] 新增 500 帧合成批次的分批恢复/内存基线测试：batch size 50，峰值内存门槛 128 MiB，执行时间门槛 30 秒（CI 环境回归阈值，不等同生产基准报告）。
- [ ] 上述测试待新 CI 通过；磁盘满目前属于 SQLite 异常注入，不是物理磁盘分区耗尽实测。
- [ ] 500 张 1×1 合成 PNG 仅用于基线回归；真实高分辨率图像、大批量图片和不同磁盘性能仍需独立性能测试。


### CI 状态更新 — 2026-12-15
- [x] run `49415743723` 与 `49415840242` 的 Ubuntu/Windows × Python 3.10/3.12 四个 CI job 均已全部成功；各自已核对的全量测试日志为 **44 passed**。
- [ ] 当前包含 OS 文件锁、崩溃恢复、取消竞态、SQLite busy timeout、磁盘满故障注入及 500 帧基线的新版本，最新 run 为 `49416927547`（四个 Ubuntu/Windows × Python 3.10/3.12 job），状态 `queued`，尚不能标记通过。
- [ ] 更早的中间 run `49416222448`、`49416448066`、`49416770831` 属于前序提交；验收以最新代码 run `49416927547` 及其后续必要重跑为准。


### 2026-12-15 — 失败帧重试并发安全
- [x] `retry_failed` 现在在修改检查点前获取与 Runner 相同的作业级 OS 锁，防止并发 Runner 执行时重置 FAILED 帧。
- [x] 已增加 CANCELLED/COMPLETED 作业不可通过重试入口复活/改写的状态门禁。
- [x] 新增跨进程测试：活跃进程持锁时重试被拒绝且 FAILED 状态不变；进程退出释放锁后允许重试并完成。
- [x] 新增取消终态不可通过 `retry_failed` 复活的回归测试。
- [ ] 当前扩展测试集待新 CI 矩阵验证。


### 2026-12-15 — 重试操作尊重取消意图
- [x] `retry_failed` 在修改 FAILED 检查点前检查持久化取消请求；若取消已提交，则将作业终结为 `CANCELLED` 并保留 FAILED 检查点，不再把帧重置为 PENDING。
- [x] 新增回归测试覆盖“FAILED 作业已有取消请求时执行 retry”场景。
- [ ] 最新代码提交触发的 Ubuntu/Windows × Python 3.10/3.12 CI 仍待完成。


### 2026-12-15 — 进程恢复与 SQLite 锁 CI 验证结果
- [x] run `49416448066` 的 Ubuntu/Windows × Python 3.10/3.12 四个 job 全部 `success`。
- [x] Ubuntu/Python 3.10 全量测试日志：**48 passed**。
- [x] 本轮 CI 覆盖 OS 级作业锁、活跃进程互斥、终止子进程后恢复 RUNNING 作业、SQLite 10 秒 busy timeout/短暂写锁等待，以及当时已纳入的帧级/最终阶段取消测试。
- [ ] 后续加入的“取消与 resume 状态更新竞态”“项目暂停时取消”“磁盘满异常注入”“500 帧基准”“retry_failed 作业锁与终态保护”不属于 run `49416448066` 的验证范围，必须等待更新后的 run。


### 最新代码验证任务（2026-12-15）
- [x] `retry_failed` 作业锁、取消意图优先级和 CANCELLED/COMPLETED 终态保护已提交；相关回归测试已加入 `tests/test_frameops.py`。
- [x] 最新代码测试提交 `51ebf4ddf79a8f9632e17ac7522d680bb341e348` 已触发 GitHub Actions run `49417335714`。
- [ ] run `49417335714` 当前四个 jobs 均为 `queued`：Ubuntu/Python 3.10、Ubuntu/Python 3.12、Windows/Python 3.10、Windows/Python 3.12；尚无最新代码的 CI 通过结论。
- [ ] run `49417335714` 完成后必须核对四个 job 及全量测试日志，并将结果追加到本文件。


### 2026-12-15 — 空闲作业即时取消与领取边界竞态
- [x] 修复 Runner 原子领取失败时的取消处理：在同一 SQLite 连接/事务中终结 `CANCELLED`，不再嵌套打开第二个写连接，避免 SQLite 自锁/写锁冲突。
- [x] 新增“作业读取后、原子领取前收到取消”的回归测试，确认不会处理任何帧且最终状态为 `CANCELLED`。
- [x] `cancel_job` 对非运行中作业（READY/PAUSED/FAILED）立即原子设置 `CANCELLED`；对 RUNNING 作业只记录取消请求，由 Runner 在安全帧边界/最终提交阶段处理。
- [x] 新增空闲 FAILED 作业取消立即终结测试，并调整项目暂停状态下取消的测试。
- [ ] 本轮新增测试尚待最新 Ubuntu/Windows × Python 3.10/3.12 CI 运行验证。


### 2026-12-15 — 帧批次导入数据库原子性修复
- [x] 修复 `import_frame_batch` 的分阶段提交缺陷：此前先写入 `frames` 并修改 `shots`，之后才创建 manifest/preview 与 `frame_batches` 记录；若后续步骤失败，会留下孤立帧记录并错误修改 Shot FPS/范围。
- [x] 现在先完成文件复制、哈希校验、manifest 与 preview，再在单个 SQLite 事务中写入全部 `frames`、更新 `shots`、写入 `frame_batches`。
- [x] 新增数据库注册阶段故障注入测试：模拟插入 `frame_batches` 失败，验证 frames/batches 均回滚、Shot FPS 不变、源文件保留、项目工作区不残留复制帧。
- [ ] 新导入事务回归测试尚待最新 CI 矩阵验证。


### 2026-12-15 — Windows 文件锁初始化字节修正
- [x] 修正 Windows `msvcrt.locking` 锁文件初始化字节，明确写入单个 NUL 字节后再锁定首字节，避免写入字面反斜杠字符序列。
- [ ] Windows/Python 3.10 与 3.12 CI 将验证本次修正；最新完整矩阵 run `49418640773` 仍处于排队状态，后续提交也会触发新的 run。


### 2026-12-15 — Windows 锁文件字节回归测试
- [x] 新增 Windows 专属测试：在真实 Windows CI 中获取并释放作业锁后，检查 `.frameops-locks/*.lock` 文件内容恰好为一个 NUL 字节；Ubuntu 上按平台跳过。
- [x] 测试已提交，确保 Windows 3.10/3.12 矩阵能直接验证 `msvcrt.locking` 的一字节锁文件初始化。
- [ ] 最新代码测试提交 `9fe7b5c29d01f19243c5892b1ff0c643a16b6ef9` 的四项 CI 结果待确认。


### 最新 CI 触发记录 — 2026-12-15
- [x] 包含 Windows 单字节锁文件回归测试的提交 `9fe7b5c29d01f19243c5892b1ff0c643a16b6ef9` 已触发 run `49418815273`。
- [ ] run `49418815273` 四个 Ubuntu/Windows × Python 3.10/3.12 jobs 在最近一次检查时均为 `queued`；等待执行并逐项核对测试日志。
- [ ] 早先 run `49418640773` 同样仍为 queued；最终验收以最新代码 run `49418815273` 或之后针对最新提交的 run 为准。
- [x] PR #2 描述已同步新增的原子导入、取消/重试安全、Windows 锁文件测试与当前 CI 证据；PR 继续保持 Open，未合并。


### 2026-12-15 — FrameOps 与帧资产版本生命周期整合（CI 待验证）
- [x] 帧批次导入现在为每张帧图创建独立的 assets 记录，类型为 FRAME，并关联 project_id、shot_id、文件路径、SHA-256 和初始版本号。
- [x] 同一事务内写入 frames.asset_id、assets 和 asset_versions，避免帧记录与资产版本记录部分成功。
- [x] 批次回滚时仅按该批次帧的 shot_id + frame_no + path 精确删除帧记录，不触碰其他路径/版本；关联资产保留为 ARCHIVED，资产与版本路径同步指向归档目录，哈希和版本历史保留。
- [x] 扩展测试覆盖帧资产关联、初始版本/哈希记录、归档回滚后资产版本仍可定位，以及导入事务失败时资产和版本记录一并回滚。
- [ ] 本次代码与测试提交后需通过最新 Ubuntu/Windows × Python 3.10/3.12 全量 CI；在完成前不标记验收通过。
- [x] 已补充资产历史版本恢复 API；新批次导入前的 Shot FPS/范围快照及 LIFO 回滚恢复策略已实现。旧批次无 previous_* 快照时仍不推断历史值。


### Latest CI after frame-asset lifecycle integration — 2026-12-15
- [x] Frame asset lifecycle code, regression tests, HANDOVER, TEST-REPORT and ACCEPTANCE have been committed to the feature branch.
- [x] Newest PR workflow run for current head ee8a3c282f56eb2d64acca5a2d30417e2ccdc187 is 49420482548.
- [ ] Run 49420482548 is queued; all four Ubuntu/Windows × Python 3.10/3.12 cells must complete before the new asset lifecycle is accepted.
- [ ] PR #2 remains open. User has authorized merging, but the merge is deferred until the latest required CI is green; no checks are bypassed.


### CI head synchronization correction — 2026-12-15
- [x] After the previous handover/PR metadata commit, GitHub created a new head commit: ebe1b033255230fa15f97f6fb2f55a05a2f7334e.
- [x] Current-head PR workflow run is 49420540371; push workflow run is 49420530028.
- [ ] Both runs were queued at last check; the four-cell Ubuntu/Windows × Python 3.10/3.12 matrix has not completed.
- [ ] Earlier run 49420482548 is superseded for final acceptance because the PR head advanced afterward.


### 2026-12-15 — 可逆帧批次与历史资产版本恢复（CI 待验证）
- [x] 数据库增加 frame_batches.previous_fps / previous_frame_start / previous_frame_end，并提供对既有 SQLite 数据库的增量迁移；旧数据库无需删除或重建。
- [x] 新导入批次在同一事务中记录导入前 Shot FPS/帧范围，供后续准确回滚。
- [x] 批次回滚采用 LIFO 顺序：若存在更晚导入且仍为 IMPORTED 的批次，则拒绝回滚较旧批次，提示先回滚更新的批次。
- [x] 回滚事务使用 SQLite BEGIN IMMEDIATE 再次检查批次顺序和 Shot 元数据，避免检查与提交之间被其他写入竞态覆盖。
- [x] 仅当 Shot 当前 FPS/帧范围仍等于本批次导入后的值时才允许回滚；若用户后来手动修改，则拒绝覆盖。
- [x] 合法回滚会恢复本批次导入前的 FPS/帧范围；逐层回滚多个批次可依次恢复每一层历史状态。
- [x] 若帧资产在导入后创建了新版本，批次归档只迁移原始批次文件的版本路径，保留当前修订版本的路径/哈希，不把资产当前指针错误改回旧文件。
- [x] 新增 Studio.restore_asset_version 与 CLI asset-restore：检查锁定状态、历史版本是否存在、文件是否存在及 SHA-256 是否匹配；恢复动作以递增版本号新增历史记录，不回退版本序号、不覆盖文件。
- [x] 新增回归测试：连续批次 LIFO 回滚及 Shot 元数据恢复、人工改动保护、修订资产的归档路径保护、历史版本哈希/锁定/缺失保护、旧数据库增量迁移、CLI 参数解析。
- [ ] 当前代码与测试提交后的 Ubuntu/Windows × Python 3.10/3.12 全量 CI 尚未完成；不得提前标记通过。
- [ ] 旧版批次在迁移前没有 previous_* 值，因此不能自动恢复当时的 Shot 前态；回滚旧批次时保留现有 Shot 元数据，不猜测恢复值。


### 2026-12-15 — 导入/回滚/资产恢复并发边界复核（CI 待验证）
- [x] 帧批次登记在写入帧/资产/版本数据前获取 SQLite BEGIN IMMEDIATE，并重新读取 Shot 快照、项目状态及现有帧号。
- [x] 若文件准备期间 Shot 元数据或项目控制状态改变，拒绝提交并清理临时批次目录，避免将过期快照写入新批次。
- [x] 若另一个并发操作已导入相同指纹批次，返回 ALREADY_IMPORTED 并清理重复准备目录。
- [x] 批次回滚在文件归档后、数据库修改前再次取得写事务锁，并重查项目状态、批次状态、最新批次顺序和 Shot 当前元数据；若期间状态变化则将目录移回原处。
- [x] 历史资产恢复在写事务中重新检查资产锁定状态、当前版本号和目标历史版本记录，避免并发修订被旧快照覆盖。
- [x] 新增测试覆盖文件准备期间 Shot 元数据发生变化时拒绝导入，并确认不会留下帧、资产、批次或工作区临时文件。
- [ ] 上述并发边界补丁尚待最新 Ubuntu/Windows × Python 3.10/3.12 CI 验证。


### CI 队列治理 — 2026-12-15
- [x] .github/workflows/tests.yml 增加 concurrency group，按 workflow/event/ref 分组，并启用 cancel-in-progress。
- [x] 同一分支同一事件的新提交会替代过期排队/运行的旧矩阵，减少多次逐文件提交导致的重复 CI 积压。
- [x] 测试矩阵仍严格为 Ubuntu + Windows × Python 3.10/3.12；没有加入 macOS。
- [ ] 本次 workflow 变更后必须核对当前 HEAD 的 push 与 PR Actions 状态；过期 run 的取消不等于最新 run 通过。


### CI 触发去重策略补充 — 2026-12-15
- [x] Feature 分支不再同时触发 push 和 pull_request 两套相同矩阵；feature 分支通过 PR 事件验证，main 分支在合并后的 push 事件验证。
- [x] Ubuntu/Windows × Python 3.10/3.12 矩阵保持不变；macOS 仍不参与 CI。
- [ ] 当前 PR run 49422033363 对应头提交 35eba526cabc858a1b57c726d0b19a054afe12da，仍为 queued；四项 job 未完成。


## PR #2 合并记录 — 2026-12-15
- [x] PR #2 已由仓库所有者授权并成功 Squash Merge 至 main。
- [x] 合并提交：f9356ad2727865863a1a52becbe3d1075707e2a5。
- [x] 主分支已核实指向该合并提交；PR 状态为 CLOSED / MERGED。
- [ ] 合并前最新 PR-head Actions run 49422130436 在合并时为 queued，不能记作通过。
- [ ] 合并后的 main push workflow 需完成 Ubuntu/Windows × Python 3.10/3.12 四个 job，并检查全量测试日志；其结果以 GitHub Actions 最新 main run 为准。
- [ ] 仍开放的工程验收：真实 FPS 转换执行器及备份/回滚、物理磁盘耗尽、生产分辨率/大批次性能、网络文件系统锁验证、Windows/Linux 手工实机 CLI 验收、真实 OpenToonz 场景读写。
- [ ] 旧版批次因迁移前没有 previous_* 快照，无法推断当时 Shot 前态；回滚旧批次时保留当前 Shot 元数据。


## V0.2.3 — FPS 转换执行器（代码完成，CI 待验证）
- [x] 将 FrameOps FPS 方案从“仅记录审批”升级为可执行流水线：规划、明确批准、显式执行三步分离。
- [x] 支持四种策略：keep-frame-numbers（仅改变 FPS，保留帧号/数量）、resample（按目标帧时间中点最近帧采样，近似保持时长）、drop-frames（仅允许降低 FPS）、duplicate-frames（仅允许提高 FPS）。
- [x] 所有策略均为 copy-on-write：转换结果生成独立 frame_batches 目录、manifest、FRAME assets、asset_versions 和 frames 记录；源批次文件不移动、不覆盖。
- [x] 新输出批次成为 Shot 当前活动帧；原批次标记 SUPERSEDED，源资产保留为 ARCHIVED，转换备份保存原批次行、Shot FPS/范围、帧行和资产状态。
- [x] 输出 manifest 记录源/目标 FPS、策略、采样方式、转换前后时长差和 generated_inbetweens=false；不声称生成插值原画。
- [x] 转换前后检查项目状态、Shot 元数据、批次状态、未完成 FrameOps 作业、图像 SHA-256、数据库帧登记、资产锁定/版本以及目标帧号冲突。
- [x] 采用 SQLite BEGIN IMMEDIATE 原子替换活动帧集合；失败时事务回滚并清理新输出目录，保留原批次和资产。
- [x] 专用 frame-fps-rollback 验证备份 SHA-256、源/输出图像哈希、源资产/输出资产状态和并发帧号冲突；恢复原始帧行/资产状态/Shot FPS/范围，并将转换输出批次归档。
- [x] 普通 frame-batch-rollback 检测 FPS 转换输出批次，强制要求使用专用回滚命令，防止误操作破坏恢复关系。
- [x] 扩展 frame_ops_fps_plans 的增量 SQLite schema migration；旧版 approved=1 的计划迁移为 APPROVED 状态。
- [x] 新增 CLI：frame-fps-execute PLAN_ID、frame-fps-rollback PLAN_ID；保留 frame-fps-plan 和 frame-fps-approve。
- [x] 自动化回归测试新增：方向/策略校验、确定性采样索引、执行并创建新批次、恢复 source batch、保留 Shot 元数据和资产关系、普通回滚阻断、DB 注册失败原子性、活跃作业保护、源/输出文件损坏拒绝回滚、keep-frame-numbers 语义。
- [x] PR #3 最新 HEAD `dd97ec6119f5ec97b9b433dc9286320b81316e08` 的 run `49425536946` 四个 Ubuntu/Windows × Python 3.10/3.12 job 全部成功；Ubuntu 3.10/3.12 各 72 passed、1 skipped，Windows 3.10/3.12 各 73 passed。
- [ ] 真实高分辨率/长序列转码基准、OpenToonz 播放帧率验证和 Windows/Linux 手工端到端操作仍需实机验收。
- [ ] 当前“resample”是最近帧时间采样；不会生成 AI 插值中间帧。真正的 AI in-between 仍属于后续动画生产阶段。


### FPS 转换首轮 CI 发现的旧归档断言修正 — 2026-12-15
- [x] 首轮 PR run 49424646643 的 Ubuntu/Python 3.10 与 Ubuntu/Python 3.12 均在既有测试 test_rollback_preserves_current_revised_frame_asset_version 失败；测试断言归档路径父目录直接名为 archive。
- [x] 实际归档结构为 frame_batches/archive/<batch_id>/<frame>，实现路径正确，原测试断言少算一层目录。
- [x] 已将断言修正为检查 parent.parent.name == archive，不改变归档实现和文件布局。
- [x] 修正提交后的最新 PR HEAD 已由 run `49425536946` 完成完整四格矩阵；旧 run 的失败保留为历史。


### FPS 转换 CI 第二轮结果与 Windows 性能门槛校准 — 2026-12-15
- [x] PR run 49424936129：Ubuntu/Python 3.10、Ubuntu/Python 3.12、Windows/Python 3.12 三个矩阵单元成功。
- [x] Windows/Python 3.10 的全量功能断言均通过；唯一失败为已有 500 帧 synthetic baseline 的 30 秒耗时门槛，Windows 实测 36.4 秒，峰值内存/帧数/作业完成状态均通过。
- [x] 将 500 帧 CI 性能回归上限区分平台：Ubuntu 30 秒，Windows 60 秒；两者仍保留 128 MiB 峰值内存门槛和 500 帧完整验证断言。
- [x] 测试注释明确该阈值是 tracemalloc + CI runner 条件下的回归上限，不是生产分辨率吞吐承诺。
- [x] 平台化门槛调整后，最新 run `49425536946` 的 Ubuntu/Windows × Python 3.10/3.12 四格全部成功；此前 `49424936129` 的 Windows 3.10 timing-only failure 保留为历史证据。


## V0.2.3 PR #3 合并与 CI 验收记录 — 2026-12-15
- [x] PR #3 已 Squash Merge 到 main：https://github.com/heardof/ai-animation-studio/pull/3
- [x] 合并提交：91641cf186213ea1852849423574f1c4a0bc22bb；合并前 PR head：dd97ec6119f5ec97b9b433dc9286320b81316e08。
- [x] 最新合并前 CI run：49425536946；四格全部 success。
- [x] Ubuntu / Python 3.10：72 passed、1 skipped。
- [x] Ubuntu / Python 3.12：72 passed、1 skipped。
- [x] Windows / Python 3.10：73 passed。
- [x] Windows / Python 3.12：73 passed。
- [x] 修正测试中归档路径层级断言；Windows 500 帧 synthetic baseline 采用 Ubuntu 30 秒、Windows 60 秒 CI 回归门槛，128 MiB 内存门槛及 500 帧完成断言保持。
- [ ] 真实高分辨率/长序列 FPS 转换基准、物理磁盘耗尽测试、网络文件系统锁语义、Windows/Linux 手工 CLI 验收、OpenToonz 实际播放/场景读写仍需真实环境验收。
- [ ] resample 仅从现有绘图中做最近帧采样，不会自动生成 AI 中间帧；该能力仍未实现。


## V0.2.3 PR #3 合并与 CI 验收记录 — 2026-12-15
- [x] PR #3 已 Squash Merge 到 main：https://github.com/heardof/ai-animation-studio/pull/3
- [x] 合并提交：91641cf186213ea1852849423574f1c4a0bc22bb；合并前 PR head：dd97ec6119f5ec97b9b433dc9286320b81316e08。
- [x] 最新合并前 CI run：49425536946；四格全部 success。
- [x] Ubuntu / Python 3.10：72 passed、1 skipped。
- [x] Ubuntu / Python 3.12：72 passed、1 skipped。
- [x] Windows / Python 3.10：73 passed。
- [x] Windows / Python 3.12：73 passed。
- [x] 修正测试中归档路径层级断言；Windows 500 帧 synthetic baseline 采用 Ubuntu 30 秒、Windows 60 秒 CI 回归门槛，128 MiB 内存门槛及 500 帧完成断言保持。
- [ ] 真实高分辨率/长序列 FPS 转换基准、物理磁盘耗尽测试、网络文件系统锁语义、Windows/Linux 手工 CLI 验收、OpenToonz 实际播放/场景读写仍需真实环境验收。
- [ ] resample 仅从现有绘图中做最近帧采样，不会自动生成 AI 中间帧；该能力仍未实现。


## V0.2.4 OpenToonz raster import package — implementation on feature branch (CI pending)
- [x] New additive SQLite table opentoonz_import_packages tracks batch/Shot/scene/project/package path, scene/manifest/mapping hashes, level/column/start row/FPS/frame count and READY/IMPORTED/DETACHED/ARCHIVED states.
- [x] New studio/opentoonz_package.py stages a complete contiguous batch into the existing OpenToonz project's +extras directory as a numbered raster sequence (e.g. MainCharacter.0001.png).
- [x] Source batch manifest, source frame hashes/dimensions, Studio storage boundary, DB frame rows and linked asset version/lock/path/hash states are checked before copy.
- [x] Each copied image is rechecked by SHA-256 and decoded dimensions; mixed file formats or canvas sizes are rejected.
- [x] Generate package manifest, README-OpenToonz-Import.md and Xsheet mapping plan; exact intended column, starting row and level name are recorded. Mapping JSON has its own SHA-256 and each exposure is checked against the actual package frame/row/column.
- [x] The selected .tnz scene must reside inside the selected OpenToonz project root and is only read/hashed; no scene mutation or undocumented CLI is used.
- [x] Package verification checks package path containment, manifest hash, mapping-plan hash, frame hashes/dimensions and exposure references.
- [x] Lifecycle confirmation commands record that the user manually loaded/saved the level (IMPORTED) or removed it and saved the scene (DETACHED).
- [x] Archive is allowed only for READY or DETACHED packages and requires explicit --confirm-unused; files are moved under +extras/AIAnimationStudio_Archive rather than deleted.
- [x] Generic frame-batch rollback refuses to rollback a source batch while it is referenced by a READY or IMPORTED OpenToonz package.
- [x] Failure during file copy/mapping/DB registration cleans staging/final package directory; DB state is committed only after project/Shot/batch/scene/frame/asset snapshot rechecks under BEGIN IMMEDIATE.
- [x] CLI commands added: opentoonz-package-frames, opentoonz-package-verify, opentoonz-package-mark-imported, opentoonz-package-mark-detached, opentoonz-package-rollback, opentoonz-package-list.
- [x] Project/package capability report and pyproject/runtime/CLI version updated to 0.2.4.
- [x] Automated tests added for package staging/manifest/mapping, manual lifecycle confirmations, safe archive, tampering, missing +extras, non-.tnz scene, invalid level names, DB registration fault cleanup, batch rollback protection, project pause and CLI parsing.
- [x] PR #4 latest head `18b1129aa7a35e9b0a36332b9b22cb1b605efd39` 的 run `49429463825` 四格全通过：Ubuntu 3.10 87 passed/1 skipped，Ubuntu 3.12 87 passed/1 skipped，Windows 3.10 88 passed，Windows 3.12 88 passed。
- [ ] Real OpenToonz GUI import, scene save/reopen, exposure table playback and version compatibility still require user-machine acceptance. This code creates a verified load package; it does not write .tnz.
- [ ] Multi-format behavior is limited to common raster sequences; each sequence must use one consistent extension and one consistent canvas size.

### V0.2.4 OpenToonz package hardening — CI pending
- [x] Existing SQLite databases created during package prototype development are upgraded additively if mapping_plan_sha256 is missing; no database deletion/recreation is required.
- [x] Package creation rechecks the complete linked asset snapshot (path, version, SHA-256, locked and status) under BEGIN IMMEDIATE before registering the package.
- [x] Mapping-plan verification checks target FPS/level/column and every exposure frame number, file path, column and 1-based Xsheet row against package metadata.
- [x] Selected .tnz scene must be inside the chosen OpenToonz project root; +extras and package paths are checked against symlink/path traversal escapes.
- [x] Level names reject unsafe path characters and reserved Windows device filename stems (CON/PRN/AUX/NUL/COM1-9/LPT1-9).
- [x] Package archive preflights project state and cleans up an empty newly created archive folder if transactional rechecks fail.
- [x] Generic frame-batch rollback is blocked for source batches referenced by READY or IMPORTED OpenToonz packages; after detach and archive the source batch can be rolled back normally.
- [x] Automated package suite now covers schema migration, stage/verify, manual import/detach, archive, package tamper, mapping tamper, frame batch rollback guard, foreign scene root, paused project, concurrent asset revision, DB failure cleanup, CLI parsing and reserved filenames (15 tests).
- [x] PR #4 run `49429463825` 的四格 CI 全部通过；具体测试数记于下方合并记录。

### V0.2.4 first CI failure and correction — 2026-12-15
- [x] PR run 49428972425 failed in Ubuntu/Python 3.10 and 3.12. Eight package-staging tests shared one root cause: after os.replace moved the staging directory to its final package path, package_manifest_path still referenced the old hidden .staging path.
- [x] Rebound package_manifest_path to the final package directory immediately after the atomic rename, before generating the mapping plan and hashing/inserting the package manifest.
- [x] One missing +extras test supplied a scene outside the selected OpenToonz project root and correctly hit the earlier project-boundary guard; the fixture now places the .tnz scene inside the selected project root so it tests the intended missing +extras condition.
- [x] The source scene/project containment guard remains unchanged; only the test fixture and post-rename manifest path handling were corrected.
- [ ] Latest PR head after these fixes must pass all Ubuntu/Windows × Python 3.10/3.12 jobs; run 49428972425 remains historical failure evidence.


## V0.2.4 PR #4 merge and CI record — 2026-12-15
- [x] PR #4 squash-merged into main: https://github.com/heardof/ai-animation-studio/pull/4
- [x] Merge commit: cab2f783b7115965f9f8769535c3e65bd1b5752c; main branch independently verified at this exact commit after merge.
- [x] Tested PR head: 18b1129aa7a35e9b0a36332b9b22cb1b605efd39; GitHub Actions run 49429463825, all four matrix jobs success.
- [x] Ubuntu / Python 3.10: 87 passed, 1 skipped.
- [x] Ubuntu / Python 3.12: 87 passed, 1 skipped.
- [x] Windows / Python 3.10: 88 passed.
- [x] Windows / Python 3.12: 88 passed.
- [ ] Post-merge main push run 49430022643 is running at the time of this record; verify all four jobs and full logs before marking post-merge CI complete.
- [ ] Manual OpenToonz acceptance remains open: open the scene, Level → Load Level, place/expose the numbered level in Xsheet, inspect exposure timing, save, close/reopen, and play back. This software GUI work is not automated by this bridge.
- [ ] .tnz write/scene save automation remains unimplemented; current feature only stages verified raster frames in +extras and records explicit user confirmations.

### V0.2.4 post-merge main CI confirmation — 2026-12-15
- [x] Post-merge main HEAD `2d2376f127ac197aae1204fd58064186849fdc2b` Actions run `49430154846` completed successfully.
- [x] Ubuntu/Python 3.10, Ubuntu/Python 3.12, Windows/Python 3.10 and Windows/Python 3.12 jobs all concluded `success`.
- [x] PR-head CI and post-merge main CI are now independently green. Real OpenToonz GUI load/save/reopen/playback acceptance remains open.


## V0.2.5 OpenToonz scene parser safety — implementation on feature branch (CI pending)
- [x] Hardened .tnz DTD/entity detection to scan the complete bounded scene input (maximum 64 MiB), rather than only the first 1 MiB. Leading whitespace/comments can no longer move a DTD past the inspection window.
- [x] create_mapping_plan now resolves and protects all source inputs: scene file, source manifest and every frame image. A mapping output path that aliases any protected input is rejected before writing.
- [x] Added regression tests for a DTD placed after >1 MiB leading whitespace and output-path collision against scene, manifest and frame source.
- [ ] Current branch CI must pass Ubuntu/Windows × Python 3.10/3.12 before PR acceptance.
- [ ] This is parser/output safety hardening only; it does not implement .tnz mutation or replace real OpenToonz GUI acceptance.


## V0.2.5 PR #5 merge record — 2026-12-15
- [x] PR #5 `fix: harden OpenToonz scene inspection and mapping output` squash-merged into `main`: https://github.com/heardof/ai-animation-studio/pull/5
- [x] Merge commit: `7a897fcea511368cadd71cf1bd53e0996c99fa40`.
- [x] PR-head Actions run `49436498094` passed all four jobs: Ubuntu/Windows × Python 3.10/3.12. Ubuntu jobs each reported 91 passed, 1 skipped; Windows jobs completed successfully.
- [x] No macOS jobs were added.
- [ ] Post-merge main push run `49437003960`: Ubuntu/Python 3.10 and 3.12 passed; Windows/Python 3.10 and 3.12 were still running at the time of this update. Recheck before claiming post-merge CI complete.
- [ ] Real OpenToonz GUI load, Level import, Xsheet exposure, save/reopen and playback acceptance remains open. This parser hardening does not implement `.tnz` mutation or native level creation.


## V0.2.6 AI 中间帧 Provider 与审核工作流 — feature branch

### 本轮实现
- [x] 新增 `ImageGenerationProvider` 协议与 `OpenAICompatibleImageProvider`，通过 multipart `/images/edits` 发送两张端点关键帧与逐帧时序提示。
- [x] Provider 支持 `b64_json`；URL 下载仅允许 Provider endpoint host 或显式 `allowed_download_hosts`，并限制输出大小、校验图像 MIME/签名。
- [x] 新增 `image_generation` 独立配置，不与文本 LLM Provider/API Key 混用；增加只读 `image-provider-check`。
- [x] 新增 `inbetween_jobs` / `inbetween_job_frames` SQLite 表：持久化源帧路径与哈希、帧号、提示词、逐帧状态、尝试次数、输出位置/哈希、元数据、错误与人工审核结论。
- [x] 创建任务时要求同一 Shot 的两个已登记端点关键帧、有效递增帧范围、相同画布尺寸；每个任务最多生成 120 个中间帧。
- [x] 逐帧请求 Provider；输出通过临时文件原子替换，要求 Pillow 完整解码且画布尺寸与端点一致，再提交 SHA-256 检查点及 JSON 元数据。
- [x] 每个 job 使用 POSIX flock / Windows msvcrt OS 锁；锁释放后可恢复崩溃遗留的 RUNNING checkpoint；运行中取消在安全帧边界生效。
- [x] 支持失败帧单独重试、作业状态查看、逐帧批准/拒绝；已批准帧经 SQLite transaction 登记为 AI_DRAFT FRAME asset 与 frames row，并创建 version 1 哈希记录。拒绝帧不会进入帧表。
- [x] 支持项目 PAUSED / USER_OVERRIDE / CANCELLED / BLOCKED / FAILED 状态保护；源端点图像哈希变化会阻止任务继续。
- [x] 新增 CLI：`image-provider-check`、`inbetween-create`、`inbetween-run`、`inbetween-retry`、`inbetween-status`、`inbetween-cancel`、`inbetween-approve`、`inbetween-reject`。
- [x] 新增 Provider adapter 测试和中间帧作业/审核/恢复/篡改防护测试。
- [x] README、测试报告、验收清单和版本号同步更新。

### 尚未完成与验收边界
- [x] PR #6 head `af0d0c751bd0f5f9a109039a5e4a25d8ffa254da` 的 run `49440656217` 四格 CI 全部 success；Ubuntu 3.10/3.12 各 105 passed、1 skipped，Windows 3.10/3.12 各 106 passed；无 macOS。
- [ ] 当前 CI 使用 fake Provider 验证协议、状态机和文件生命周期；没有真实 API Key/服务端，未执行真实远端或本地模型调用，也不声称模型画质验收通过。
- [ ] 实际模型必须验证是否正确理解双关键帧、动作方向、构图与风格一致性；OpenAI-compatible 只保证协议适配，不保证每个服务实现都支持双图编辑。
- [ ] 原生 ComfyUI、A1111、Diffusers 等非 OpenAI-compatible 服务仍需各自 Provider adapter 与真实机器验收。
- [ ] 当前输出是单张栅格图；尚未生成可编辑 Krita 图层、线稿/上色分层或 OpenToonz 原生 level。
- [ ] 逐帧审核目前通过 CLI；尚无 GUI 审核面板、批量批准、拒绝帧重绘/替换和审核截图。
- [ ] 已批准帧进入 Shot frames/assets 的 AI_DRAFT 状态；尚未自动形成可回滚 FrameBatch 或 OpenToonz +extras 导入包。
- [ ] 尚未实现 Provider 费用/Token 计量、主动限流、断路器、并发/GPU 调度、配额预算与速率控制；HTTP 瞬时错误重试已支持显式配置。
- [ ] 生产分辨率大图上传/下载、长序列成本、断网、磁盘耗尽、Windows/Linux 实机 Provider 和共享文件系统锁语义仍需专项验收。
- [ ] 两端点输入原图不会被覆盖；生成图每次使用独立 attempt 文件名，孤立临时/未登记文件的清理工具仍待实现。

### 建议验收步骤
1. 配置 `config.json.image_generation`，把 API Key 放入系统环境变量；执行 `aianim image-provider-check` 检查配置。
2. 将两张已登记关键帧放在同一 Shot 的首尾帧，中间帧号留空；创建一个小范围测试任务。
3. 先用 `inbetween-run --max-frames 1` 生成一帧，核查文件、JSON metadata、SHA-256 和画布尺寸。
4. 通过 `inbetween-status` 逐帧检查，再批准其中一帧，确认只登记为 AI_DRAFT；拒绝另一帧并确认不会进入 frames。
5. 在真实模型服务与真实 OpenToonz/Krita 环境分别记录模型版本、软件版本、画质和导入结果。自动化测试不能替代以上人工验收。


## V0.2.6 PR #6 合并记录 — 2026-12-15
- [x] PR #6 `feat(animation): add provider-backed AI in-between workflow` 已 Squash Merge 至 main：https://github.com/heardof/ai-animation-studio/pull/6
- [x] PR head：`af0d0c751bd0f5f9a109039a5e4a25d8ffa254da`；merge commit：`9b9c4db2b0474178cbfb7f8c6c5a6f3e0a5d0983`；已核实 PR merged 且 main 指向该提交。
- [x] PR Actions run `49440656217` 四格通过：Ubuntu/Python 3.10 105 passed、1 skipped；Ubuntu/Python 3.12 105 passed、1 skipped；Windows/Python 3.10 106 passed；Windows/Python 3.12 106 passed。
- [ ] 合并后 main push CI 尚未取得成功结果；PR-head 四格通过不替代 post-merge CI。
- [ ] 真实 Provider 端到端调用、生成画质/动作连续性验收、费用/限流/断路器、GPU 并发调度和 Windows/Linux 实机锁行为仍待外部验收。
- [ ] 原生 OpenToonz `.tnz` 写入、GUI 导入与可编辑图层输出仍未实现。

## V0.2.6 PR #7 合并记录 — 2026-12-15
- [x] PR #7 `fix(provider): reject redirects on authenticated image requests` 已 squash 合并：https://github.com/heardof/ai-animation-studio/pull/7
- [x] PR head：`5889892c9a1dfd573cb2ca504e5aa20fddc4b37f`；merge commit：`8904ea263ec1540ec73dcc21b898015936631bab`。
- [x] PR Actions run `49441362909` 四格全部成功：Ubuntu/Python 3.10 **106 passed, 1 skipped**；Ubuntu/Python 3.12 **106 passed, 1 skipped**；Windows/Python 3.10 **107 passed**；Windows/Python 3.12 **107 passed**。
- [x] 图像 Provider 认证 multipart API 请求拒绝 HTTP 重定向；调用方必须配置最终端点 URL，避免把 Authorization 与关键帧上传体转发到非预期地址。
- [x] 图片下载 URL 的独立 allow-list 重定向策略保持不变；不向单独允许的资产主机转发 Provider API Key。
- [ ] 合并后 main push CI 正在独立运行，不能用 PR-head 四格测试代替；待核实运行结果。

## V0.2.7 下一优先级（代码缺口复核）
- [x] 文本 `OpenAICompatibleProvider.generate()` 已改用 `_open_llm_provider_request()`，复用 fail-closed handler；认证 `/chat/completions` 遇到 3xx 不跟随，必须配置最终 endpoint。
- [x] 文本 Provider 响应大小限制、超时配置校验、HTTP 错误体脱敏和 JSON 结构校验已实现；响应上限 4 MiB，timeout_seconds 必须大于 0 且不超过 600 秒。
- [x] PR #11 已在 Ubuntu/Windows × Python 3.10/3.12 四格 CI 通过后 squash 合并；不添加 macOS CI。


## V0.2.6 Provider redirect hardening — PR #7 merged (2026-12-15)
- [x] PR #7 `fix(provider): reject redirects on authenticated image requests` squash-merged into `main`: https://github.com/heardof/ai-animation-studio/pull/7
- [x] Merge commit: `8904ea263ec1540ec73dcc21b898015936631bab`.
- [x] PR-head Actions run `49441362909` passed all four jobs: Ubuntu/Windows × Python 3.10/3.12. No macOS jobs.
- [x] Authenticated multipart `/images/edits` requests now fail closed on HTTP redirects. Configure the final Provider endpoint directly; do not forward Authorization headers or keyframe uploads to a redirect target.
- [x] Generated-image URL downloads retain their separate explicit host allow-list behavior.
- [ ] Post-merge main CI must be checked independently.
- [ ] Real provider calls, model visual quality/continuity, production-size uploads and external workstation acceptance remain outstanding.


## V0.2.6 image-download redirect credential isolation — in progress
- [x] Review found that the allow-listed generated-image download redirect handler relied on urllib's default redirect request, which may retain custom headers across origins.
- [x] Cross-origin redirects now strip Authorization, Proxy-Authorization and Cookie headers; same-origin redirects retain normal behavior.
- [x] Redirect URLs containing embedded username/password credentials are rejected.
- [x] Added regression tests for cross-origin credential stripping and credential-bearing redirect rejection.
- [x] First CI run `49442133563` exposed a test-order issue on Ubuntu/Python 3.12: a credential-bearing redirect URL was rejected by the allow-list before the dedicated URL-credential validation. The redirect handler now validates URL structure before allow-list matching; a fresh full matrix is required.
- [ ] Real HTTP redirect integration and live Provider/CDN behavior remain external acceptance work.


## V0.2.6 PR #8 image download redirect credential isolation — merged
- [x] PR #8 `fix(provider): strip credentials on cross-origin image redirects` 已 squash 合并：https://github.com/heardof/ai-animation-studio/pull/8
- [x] Merge commit：`55efc0f1e11f53fe8450014f7d99986cf65127ee`。
- [x] PR-head run `49442267944` 四格成功：Ubuntu/Python 3.10、3.12 各 **108 passed, 1 skipped**；Windows/Python 3.10、3.12 各 **109 passed**。
- [x] 跨 Origin 的 allow-listed 图片下载重定向会移除 Authorization、Proxy-Authorization、Cookie；含 userinfo 凭据或非法端口的 redirect URL 被拒绝。
- [ ] PR #8 合并后的 main push CI 仍需单独验证；真实 CDN/HTTP 重定向集成仍待外部验证。

## V0.2.7 LLM Provider redirect hardening — PR #11 merged
- [x] 代码已改为通过 `_open_llm_provider_request()` 发送认证 `/chat/completions` 请求；拒绝所有 API 重定向，防止 Bearer Token 随 3xx 转发。
- [x] 新增 LLM request helper 集成测试，校验 endpoint、timeout、Authorization 和返回内容；新增 redirect handler fail-closed 测试。
- [x] PR #11 已在 Ubuntu/Windows × Python 3.10/3.12 四格 CI 全部成功后合并。
- [ ] 真实 LLM endpoint 及受控 HTTP redirect integration 仍未执行；CI 使用 fake response。


## V0.2.7 已批准 AI 中间帧接入 FrameOps / OpenToonz — feature branch

### 本轮实现
- [x] 新增 studio/inbetween_bridge.py：只允许 in-between job 覆盖 Shot 当前完整帧范围，且 job 状态为 APPROVED、每个中间帧 checkpoint 均为 APPROVED 后创建导出批次。
- [x] 从现有 Shot frames 表建立只读 FrameBatch 快照，包含两端关键帧和全部已批准中间帧；不复制、移动、覆盖或重复登记原始帧/资产。
- [x] 快照 manifest 记录 AI job、prompt、Provider/model、请求 ID、源关键帧 SHA-256、每帧输出 SHA-256、metadata sidecar SHA-256 和 asset provenance。
- [x] 自动为快照创建 FrameOps verification job；FrameOps 对 manifest 内全部源图做项目路径约束、SHA-256 和尺寸核验。
- [x] OpenToonz package 创建与 verify 均要求 FrameOps COMPLETED 且每个 checkpoint VERIFIED；Package manifest 保留 batch origin、FrameOps job ID 和逐帧 AI provenance。
- [x] AI 快照指纹绑定 in-between job ID，防止不同生成任务因帧像素哈希相同而混用 provenance。
- [x] AI 快照的 frame-batch-rollback 只归档 manifest/contact sheet/preview，不删除 Shot frames、FRAME assets、asset_versions 或原始图像。
- [x] CLI 新增 inbetween-batch-create；复用既有 frame-ops-run、opentoonz-package-frames 和 opentoonz-package-verify。
- [x] OpenToonz 输出格式限制提前检查；拒绝 WebP 快照，避免创建一个稍后不能 staging 的批次。
- [x] 新增端到端回归测试：AI frame approve → snapshot → FrameOps verify → OpenToonz package + provenance verify → safe snapshot archive。
- [x] 重复导出同一 job 时复用既有 FrameBatch 和 FrameOps job，不创建重复 verification tasks。
- [x] Package commit transaction 内再次读取 job/checkpoint 状态，并重新校验 AI 输出文件、sidecar、Shot frame、FRAME asset notes 和版本 1 hash/path。

### 尚未完成与验收边界
- [ ] 本分支 CI 必须通过 Ubuntu/Windows × Python 3.10/3.12；不添加 macOS CI。
- [ ] 目前导出要求 AI job 覆盖当前整个 Shot 帧范围；局部片段导出和 Shot range 独立版本化后续再做。
- [ ] OpenToonz GUI 的 Level Load、Xsheet 曝光、保存/重开/播放仍需用户实机验收；代码只生成 +extras 包和 mapping plan，不写 .tnz。
- [ ] 真实图像模型调用与画质/动作连续性验收仍未完成；本轮 FrameOps/Package 测试使用 Fake Provider 输出合成图像。
- [ ] 当前 provenance 是 job、prompt、Provider、model、request id 和 hash；通用提示词版本管理、费用追踪、种子记录和模型服务的签名证据仍未实现。
- [ ] GUI 逐帧审核、批量批准、拒绝帧重绘、可编辑图层与 Krita 原生文件集成仍待开发。

- [x] 修复 CI 暴露的 FrameOps schema 惰性初始化问题：在读取已有 verification job 前确保 FrameOps 表结构已建立。
- [x] 修复 OpenToonz 包装时逐帧 provenance 误用循环残留变量的问题，确保每个输出帧继承对应源帧的 provenance。
- [x] 快照回滚在 FrameOps verification job 仍为 READY/RUNNING/PAUSED 时拒绝执行；终态后才允许归档元数据。
- [ ] 导出要求 Shot 所有端点帧和 AI 中间帧均在 Studio 项目存储目录内；外部端点文件须先复制入项目再登记。


## V0.2.7 AI in-between → FrameOps/OpenToonz bridge — PR #14 merged
- [x] PR #14 feat(animation): export approved AI in-betweens through FrameOps squash-merged into main: https://github.com/heardof/ai-animation-studio/pull/14
- [x] Merge commit: 85d9d9fb082d9192c88877cd32274469b5c95b05.
- [x] PR-head Actions run 49446263160 passed all four Ubuntu/Windows × Python 3.10/3.12 jobs.
- [x] Ubuntu/Python 3.10: 116 passed, 1 skipped; Ubuntu/Python 3.12: 116 passed, 1 skipped.
- [x] Windows/Python 3.10: 117 passed; Windows/Python 3.12: 117 passed.
- [x] No macOS CI jobs were added.
- [ ] Post-merge main push CI must be checked independently.
- [ ] Manual OpenToonz Level Load, Xsheet exposure, save/reopen/playback and real Provider visual-quality acceptance remain open.
- [ ] Export currently requires the complete Shot range and all endpoint/generated frame files to be inside Studio project storage; external endpoint files must be copied into the project and registered before export.


## V0.2.7 Provider redirect hardening — PR #8 and PR #11 merged (2026-12-15)
- [x] PR #8 `fix(provider): strip credentials on cross-origin image redirects` 已 squash 合并：https://github.com/heardof/ai-animation-studio/pull/8
- [x] PR #8 merge commit：`55efc0f1e11f53fe8450014f7d99986cf65127ee`；PR-head run `49442267944`：Ubuntu 3.10/3.12 各 **108 passed, 1 skipped**，Windows 3.10/3.12 各 **109 passed**。
- [x] PR #11 `fix(provider): reject redirects for authenticated LLM requests` 已 squash 合并：https://github.com/heardof/ai-animation-studio/pull/11
- [x] PR #11 merge commit：`631caa94c236eae90a5fa362f91c624521f29556`；PR-head run `49443798549`：Ubuntu 3.10/3.12 各 **110 passed, 1 skipped**，Windows 3.10/3.12 各 **111 passed**。
- [x] PR #11 合并后 main push run `49444290592` 四格全部成功：Ubuntu 3.10/3.12 各 **110 passed, 1 skipped**，Windows 3.10/3.12 各 **111 passed**。
- [x] 图片下载跨 Origin 重定向会移除 Authorization、Proxy-Authorization、Cookie；userinfo/非法端口目标拒绝。
- [x] 文本 LLM `/chat/completions` 认证请求拒绝 HTTP 3xx，不会把 Bearer Token 自动转发到重定向目标；必须配置最终 endpoint。
- [ ] 受控真实 HTTP/CDN 重定向与真实 LLM Provider endpoint 验收仍未执行；CI 使用模拟 transport，不证明真实服务互操作或模型质量。



## V0.2.7 LLM Provider response guardrails — PR #16 merged (2026-12-15)
- [x] 限制 Chat Completions JSON 响应最多读取 4 MiB + 1 字节；超限立即拒绝，不会无限读取响应体。
- [x] 校验 `llm.timeout_seconds` 为有限正数且不超过 600 秒；非法值（包括 bool、字符串、NaN/Infinity 和超大整数）以 `ProviderError` 拒绝。
- [x] HTTP 错误不再读取或回显远端错误 body；只返回 HTTP 状态码及经字符白名单和长度限制的 request ID。
- [x] 网络异常不再回显 urllib reason/URL，超时单独报告为 timeout。
- [x] JSON 响应严格检查 object → non-empty choices array → choice object → message object → string/text content；结构异常使用固定错误消息。
- [x] 新增响应超限、非法 timeout、HTTP body 脱敏、结构异常和连接异常脱敏测试。
- [x] PR #16 最终 head 的 Ubuntu/Windows × Python 3.10/3.12 CI 全部成功并已 squash 合并；不添加 macOS CI。
- [ ] 真实 LLM 服务的超时/响应体兼容性与 4 MiB 限制仍需使用用户授权的测试服务验收；CI 不使用真实 API Key。


## V0.2.7 LLM Provider response guardrails — PR #16 merged (2026-12-15)
- [x] PR #16 `fix(provider): bound and sanitize LLM responses` squash-merged: https://github.com/heardof/ai-animation-studio/pull/16
- [x] Merge commit / main HEAD at merge: `850d62d7072d464fabf4648415a91a21ec6a9a9e`.
- [x] PR-head workflow run `49448589902` passed all four jobs: Ubuntu Python 3.10 and 3.12 each **129 passed, 1 skipped**; Windows Python 3.10 and 3.12 each **130 passed**.
- [x] Response read is bounded to 4 MiB + 1 byte; timeout config is finite, positive and <= 600 seconds; HTTP error bodies and low-level URLs/reasons are not exposed; JSON response structure is validated.
- [x] PR #16 合并后 main push run `49449072279` 四格全部成功：Ubuntu 3.10/3.12 各 **129 passed, 1 skipped**；Windows 3.10/3.12 各 **130 passed**。
- [ ] Live provider compatibility, real timeout behavior and large response behavior require a user-authorized service endpoint; CI uses fake responses and no production API key.


## V0.2.7 LLM Provider retry policy — PR #18 merged (2026-12-15)
- [x] 支持可配置 `llm.max_retries`（0–3，默认 0；默认不自动重发 POST，避免未授权的重复调用/计费）。
- [x] 仅对 HTTP 429、500、502、503、504 执行重试；400/401/403/404 等永久错误不重试。
- [x] 指数退避按 `retry_backoff_seconds` 递增，支持数值型 `Retry-After`，单次等待最多 30 秒；基础 backoff 限制 0–10 秒。
- [x] 网络连接错误与超时不自动重试，因为请求可能已被远端处理，避免不确定的重复生成/计费。
- [x] 新增 429 Retry-After、503 指数退避、永久错误不重试、连接错误不重试和非法策略配置测试。
- [x] PR #18 最终 head 的 Ubuntu/Windows × Python 3.10/3.12 CI 全部成功并已 squash 合并；不添加 macOS CI。
- [ ] 主动限流、断路器、取消运行中的同步 HTTP 请求仍未实现；真实服务的 Retry-After 行为需外部验收。


## V0.2.7 LLM Provider retry policy — PR #18 merge record
- [x] PR #18 `feat(provider): add opt-in retry backoff for transient LLM errors` squash-merged: https://github.com/heardof/ai-animation-studio/pull/18
- [x] Merge commit / main HEAD at merge: `95332434f997669ada46e418b1306a731fb7abf6`.
- [x] PR-head run `49450096685` passed all four jobs: Ubuntu 3.10/3.12 each **142 passed, 1 skipped**; Windows 3.10/3.12 each **143 passed**.
- [x] Retry is opt-in (`max_retries=0` by default), limited to 429/500/502/503/504, uses bounded exponential backoff and numeric Retry-After (max 30 seconds per wait).
- [x] PR #18 合并后 main push run `49450766899` 四格全部成功：Ubuntu 3.10/3.12 各 **142 passed, 1 skipped**；Windows 3.10/3.12 各 **143 passed**。
- [ ] Active rate limiting, circuit breaker and cancellation during a synchronous HTTP request remain unimplemented; real provider Retry-After behavior needs external acceptance.


## V0.2.7 approved AI in-between → FrameOps → OpenToonz — PR #14 merged

- [x] PR #14 merged to main at `85d9d9fb082d9192c88877cd32274469b5c95b05`; the complete approved-frame snapshot, provenance, FrameOps verification and OpenToonz +extras bridge is already on main.
- [x] PR-head workflow `49446263160` passed all four jobs: Ubuntu 3.10/3.12 each **116 passed, 1 skipped**; Windows 3.10/3.12 each **117 passed**.
- [x] Later main push run `49450766899` also passed all four jobs after PR #18, exercising the merged bridge together with the retry-policy changes.
- [x] Duplicate stale PR #15 closed; it was not merged because its branch duplicated PR #14 and later diffs removed safeguards already present on main. Temporary audit PR #19 also closed without merging.
- [ ] Real Provider visual quality, production Shot behavior and OpenToonz GUI Level Load/Xsheet/save/reopen/playback remain manual acceptance items; CI uses synthetic images and does not modify .tnz.


## V0.2.8 Reference Asset Library — implementation branch

- [x] 独立参考资产模型：character / scene / prop / style，含名称、描述、标签、JSON metadata、来源路径、项目内存储路径、大小、SHA-256、状态与版本号。
- [x] SQLite additive schema：`reference_assets`、`reference_asset_versions`，含外键、状态/类别约束和项目/哈希索引。
- [x] 导入时复制到项目专属参考资产目录，不移动源文件；临时文件写入、SHA-256 复核、原子替换，失败时清理新副本。
- [x] 同项目/类别/内容哈希重复导入幂等返回 DUPLICATE。
- [x] DRAFT / APPROVED / ARCHIVED 状态流程；归档不删除资产文件或版本历史。
- [x] 新版本追加历史记录，保留旧文件与哈希；修订后回到 DRAFT，锁定或归档资产不能修订。
- [x] 标签/类别/状态筛选、metadata 和 tag 输入校验、单文件 250 MiB 与 metadata 64 KiB 限制。
- [x] CLI：reference-asset-add/list/approve/archive/revise/lock。
- [x] 新增独立测试覆盖导入、哈希、去重、检索、审批、锁定、归档、版本历史、参数校验和 CLI 参数。
- [x] PR #20 的 Ubuntu / Windows × Python 3.10 / 3.12 四格 CI 全部成功（run `49456215558`）；已 squash 合并至 main。
- [ ] GUI 资产浏览器、图片语义检索、跨镜头/FrameOps 直接关联、版权/来源授权字段与真实素材生产验收仍待后续版本。
- [ ] 真实图像文件内容/色彩空间验证不属于本版本；当前验证字节完整性与 SHA-256。


## V0.2.8 Reference Asset Library — PR #20 merged (2026-12-15)

- [x] PR #20 squash-merged: https://github.com/heardof/ai-animation-studio/pull/20
- [x] Merge commit: `d31e0efd3f9b63cbf15f0908cea19f28e76c0558`; main branch verified at this commit immediately after merge.
- [x] PR-head Actions run `49456215558` passed all four matrix cells:
  - Ubuntu / Python 3.10: 150 passed, 1 skipped.
  - Ubuntu / Python 3.12: 150 passed, 1 skipped.
  - Windows / Python 3.10: 151 passed.
  - Windows / Python 3.12: 151 passed.
- [x] SQLite schema now creates reference asset tables before append-only history triggers; active-hash uniqueness is enforced by a partial unique index. Version files are retained on failed concurrent revision cleanup when referenced by the database.
- [ ] Post-merge main push CI is not yet recorded; PR-head four-cell validation is complete and must not be confused with post-merge validation.
- [ ] GUI asset browser, semantic image search, cross-shot/FrameOps associations, licensing/source-rights fields and real art-team acceptance remain future work.


## V0.2.9 Image specification validation — implementation branch

- [x] 新增独立图像检查模块，覆盖 PNG/JPEG/TIFF/WebP/BMP 的画布尺寸、像素数、格式、Pillow 色彩模式/色彩空间、位深、通道、透明能力、帧数和 ICC 资料。
- [x] PNG 位深从 IHDR 读取；TIFF 优先读取 BitsPerSample；其余格式按已知格式/模式报告可确认位深，不猜测未知 ICC 为 sRGB。
- [x] ICC 嵌入状态、配置文件 SHA-256、大小、可解析描述和异常警告。
- [x] 批次 profile 差异归纳与一致性门禁；可通过显式参数允许混用。
- [x] 预期宽高、色彩空间、位深、透明通道策略和 ICC 必须存在等规则校验。
- [x] 校验失败返回非零 CLI 退出码；只读报告，不自动转换/覆盖图像。
- [x] 100 MP 解码像素上限，拒绝符号链接图像路径。
- [x] 新增测试覆盖 RGB/RGBA/16-bit PNG/ICC/混合 profile/画布和透明规格/无效图像/CLI 退出码。
- [ ] Ubuntu / Windows × Python 3.10 / 3.12 PR CI 全绿后才可合并。
- [ ] CMYK/TIFF 真实美术文件、各类 ICC 工作流、OpenToonz/Krita 色彩管理往返和高分辨率内存基准需真实素材验收。
- [ ] 当前验证是元数据与规格检查，不会证明画面美术质量、动画连贯性，也不会自动进行色彩空间转换。


## V0.2.9 Image specification validation — PR #21 merged (2026-12-15)

- [x] PR #21 squash-merged: https://github.com/heardof/ai-animation-studio/pull/21
- [x] Merge commit: 5a5b405b1c09008a1e1cde8f200ce1ee6b4e026b.
- [x] PR-head Actions run 49457837254 passed all four Ubuntu/Windows × Python 3.10/3.12 jobs:
  - Ubuntu / Python 3.10: 161 passed, 1 skipped.
  - Ubuntu / Python 3.12: 161 passed, 1 skipped.
  - Windows / Python 3.10: 162 passed.
  - Windows / Python 3.12: 162 passed.
- [x] The read-only metadata inspector, strict canvas/profile validation, ICC fingerprint reporting, alpha/depth gates and non-zero CLI failure code are merged.
- [ ] Post-merge main push matrix is tracked separately; PR-head CI is the completed four-cell merge gate.
- [ ] Real CMYK/TIFF artwork, production ICC profiles, high-resolution resource benchmarks and Krita/OpenToonz color-management round trips remain manual acceptance.


## V0.3.0 Shot-level reference asset bindings — implementation

- [x] 新增 shot_reference_assets 关联表，记录 project/shot/reference/category/usage/primary/weight/notes 和审计时间。
- [x] SQLite INSERT/UPDATE triggers 强制同项目、资产类别与 usage 对应、仅 APPROVED 资产可绑定；唯一索引保证每个 Shot + usage 最多一个主参考。
- [x] 支持角色 identity、场景 environment、道具 prop、风格 visual_style 四类绑定。
- [x] 绑定/解绑/设置主参考/列出关联/构建确定性 manifest 的 service API 与 CLI。
- [x] manifest 只包含 APPROVED 活动资产，包含版本、哈希、标签、metadata、项目内存储路径并生成 SHA-256 fingerprint；metadata 仅作为结构化数据，不解释为 prompt 指令。
- [x] 归档资产从活动 manifest 排除并自动释放 primary slot；解绑不删除参考资产或历史版本。
- [x] 新增同项目约束、审批门禁、usage 匹配、重复绑定、primary 切换、归档、解绑、manifest 稳定性和数据库 trigger 测试。
- [ ] Ubuntu / Windows × Python 3.10 / 3.12 PR CI 全绿后合并。
- [ ] 真实 Provider reference-image conditioning、图像上传、镜头连续性自动评估、GUI 资产浏览器仍为后续版本/手工验收。


## V0.3.0 Shot 级参考资产绑定 — PR #24 merged (2026-12-15)

- [x] PR #24 squash-merged：23fb0f14ae699edc14cc798570591a7cf3e98ddd。
- [x] PR-head CI run 49460990274：Ubuntu / Windows × Python 3.10 / 3.12 四项全部成功。
- [x] SQLite 强制同项目、已审批、类别/用途映射和每个 Shot/usage 一个主参考。
- [x] 参考清单确定性 fingerprint、归档排除、主参考槽释放和解绑保留资产历史。
- [x] PR #22/#23 为过时或重复候选，已关闭，未合并其旧分支。
- [ ] Post-merge main push CI 独立运行需另行记录。
- [ ] Reference GUI、真实 Provider conditioning 与画面一致性人工评估仍未完成。

## V0.3.1 Shot reference image conditioning — implementation

- [x] 新增 inbetween_job_references 作业级不可变参考输入快照，记录资产类别/用途、优先级、权重、版本、存储路径、SHA-256、大小、名称、标签、结构化 metadata。
- [x] 作业创建时只采集当前 Shot 已绑定且 APPROVED 的参考；归档资产排除，非 APPROVED 绑定、超出配置数量或文件异常均拒绝创建。
- [x] 每次实际 Provider 请求前复核当前资产状态/版本/路径/大小/哈希与作业快照一致；已归档、已修订、文件被改写、符号链接、项目外路径或不支持图像格式会阻断任务。
- [x] 默认最多 4 张 Shot 参考图，与两个端点关键帧合计最多 6 张输入；配置 image_generation.max_shot_references 范围 0–4。
- [x] OpenAI-compatible /images/edits 使用重复 multipart 图片字段提交参考图；基于文件内容签名识别 PNG/JPEG/WebP，而非相信扩展名。
- [x] 每帧 sidecar 与审计事件记录 reference manifest SHA-256 和参考资产来源信息；metadata 不被注入 prompt。
- [x] 新增作业快照、Provider 注入、篡改阻断、版本变化阻断、数量上限和 MIME 签名测试。
- [x] PR #27 最终 head 的 Ubuntu / Windows × Python 3.10 / 3.12 CI 全绿。
- [ ] 真实端点对多张 image[] / image_field_name 的兼容性、Provider 如何利用参考图及真实角色/场景一致性仍需实机验收；CI 使用 fake Provider，不发送真实请求。


## V0.3.1 Shot reference image conditioning — PR #27 merged (2026-12-15)

- [x] PR #27 squash-merged: https://github.com/heardof/ai-animation-studio/pull/27
- [x] Merge commit: `e9a6d013f0e3b2ea1804fbe11d1d5010ec196842`.
- [x] PR-head workflow run `49463863419` passed all four jobs:
  - Ubuntu / Python 3.10: **180 passed, 1 skipped**.
  - Ubuntu / Python 3.12: **180 passed, 1 skipped**.
  - Windows / Python 3.10: **181 passed**.
  - Windows / Python 3.12: **181 passed**.
- [x] Per-job snapshots, strict file integrity revalidation, six-image request limit, multipart image conditioning and frame provenance passed automated tests.
- [ ] Post-merge main push CI run `49464591847` is running; record its result separately.
- [ ] Real image endpoint support for repeated multipart image fields, reference ordering/semantics, billing and actual visual consistency remain manual acceptance items; CI uses fake providers and no production API key.


## V0.3.2 Shot continuity audit — implementation

- [x] 新增只读 Shot 逐帧审计：按帧号比较相邻已登记帧的 64-bit pHash Hamming distance 和 32×32 灰度像素 MAE。
- [x] 报告缺失帧、登记尺寸与实际尺寸不一致、疑似重复帧和疑似突变；包含每一帧对的原始指标。
- [x] 阈值显式可配置并验证范围；无自动删帧、覆盖源图、重排帧或阻断导出。
- [x] 限制解码像素上限并拒绝符号链接帧文件；读取失败会清晰报错。
- [x] 新增合成图像测试覆盖重复、突变、缺帧、尺寸不一致、非法阈值和无效图像。
- [ ] Ubuntu / Windows × Python 3.10 / 3.12 PR CI 全绿后合并。
- [ ] 启发式指标不具备语义理解；真实动画师对不同风格、故意切镜、快速动作、闪白和背景相似素材的阈值校准仍需人工验收。


## V0.3.2 Shot frame continuity audit — PR #28 merged (2026-12-15)

- [x] PR #28 squash-merged: https://github.com/heardof/ai-animation-studio/pull/28
- [x] Merge commit: `10eb152ceae3fbe215a61f631fd253fef2277b08`.
- [x] PR-head workflow run `49465178935` passed all four Ubuntu/Windows × Python 3.10/3.12 jobs:
  - Ubuntu / Python 3.10: **196 passed, 1 skipped**.
  - Ubuntu / Python 3.12: **196 passed, 1 skipped**.
  - Windows / Python 3.10: **197 passed**.
  - Windows / Python 3.12: **197 passed**.
- [x] Read-only adjacent-frame DCT perceptual-hash and normalized pixel-MAE audit, missing/out-of-range frame reporting, dimension mismatch reporting, duplicate/abrupt-change candidates, CLI and synthetic tests.
- [x] Threshold validation, symlink rejection, image byte/decode bounds; audit does not mutate frames or block exports.
- [ ] Post-merge main push workflow run `49465758748` is queued; record its result separately.
- [ ] Heuristic thresholds need calibration on real animation sequences. Intentional cuts/flashes/fast motion/static backgrounds may create false positives/negatives; this is not semantic character/action continuity understanding.
- [ ] Real Provider multi-reference behavior and visual quality, reference GUI, OpenToonz/Krita GUI round trips, and real production artwork acceptance remain manual/future tasks.


## V0.3.7 — 可选 HTTP 语义视觉 Embedding Provider（2026-12-15）

### 已实现（等待本分支 CI）
- [x] 新增 HTTPVisualEmbeddingProvider，采用自定义 JSON 图像输入协议；支持 PNG/JPEG/WebP/GIF/BMP/TIFF。
- [x] 默认网络关闭；CLI 只有在明确指定 --provider http-embedding 且传入 --allow-network-upload 时才构造远端 Provider。
- [x] 要求非 loopback HTTP 服务使用 HTTPS；loopback HTTP 仅用于本机服务；拒绝 URL 凭据、查询参数、重定向和不支持的 MIME。
- [x] 校验超时 1–120 秒、单图 8 MiB、JSON 响应 4 MiB、向量维度/数值/非零范数；响应只允许一个 embedding。
- [x] HTTP 错误不读取/回显响应体，不记录密钥或完整 URL；保留清洗后的 request ID。
- [x] Embedding 使用归一化余弦距离；候选保留 provider/model、请求 ID、帧 SHA-256 和参考资产版本/hash。
- [x] 新增模拟请求测试；CI 不连接真实 Provider，不会产生网络上传或计费。
- [ ] 真实服务端须实现图像输入请求和 data[0].embedding 响应契约；文本-only Embeddings API 不视为兼容。
- [ ] 用真实动画素材验证角色身份/服装/道具语义质量；embedding 阈值必须针对具体模型校准。
- [ ] 审查服务商的数据保留、训练使用、区域/传输和隐私条款；启用前取得素材上传授权。

## V0.3.7 — PR #33 合并与 CI 证据（2026-12-15）

- PR #33 已于 2026-12-15 squash 合并，merge commit：d21c26bc3e839a31c9be45090a3481f08e5e8786。
- PR-head workflow run 49475425120 四项全部成功：Ubuntu Python 3.10：263 passed / 1 skipped；Ubuntu Python 3.12：263 passed / 1 skipped；Windows Python 3.10：264 passed；Windows Python 3.12：264 passed。
- 真实 Provider 请求、真实模型语义质量、模型阈值、素材上传授权与服务商隐私条款不在 CI 范围内，继续保留为手工验收。
- 合并后 main push run 49476181279 在随后文档同步提交前处于 in_progress；若该 run 被取消或被替代，必须核对 main 最新提交的 push workflow，不可将旧 run 误记为通过。

## V0.3.8 — 场景/环境参考连续性候选（2026-12-15）

### 实现内容（等待 PR CI）
- [x] 将 shot reference usage=environment 纳入已批准参考选择；场景资产类别映射保持由绑定层校验。
- [x] 新增 finding 类别 POSSIBLE_SCENE_ENVIRONMENT_DRIFT，并保留 reference_usage、参考资产 ID/version/SHA-256、provider/model 与距离等证据。
- [x] 环境用途沿用 primary-first 策略；无主参考时使用排序靠前（权重优先）的一张，不把多张支持参考逐一与同一帧重复告警。
- [x] 归档或非 APPROVED 参考不参与比较；候选仅入人工审核队列。
- [ ] Ubuntu/Windows × Python 3.10/3.12 PR 与 main push CI 四项全绿。
- [ ] 使用真实镜头验证背景变化、摄像机移动、景深、光照和天气造成的误报/漏报；阈值需按素材校准。
- [x] Windows Python 3.10 首轮 run 49476495690 中 266 项通过，既有 500 帧性能基准因 runner 耗时 66.22s 超过 60s 门槛而失败；将 Windows CI 回归上限放宽至 90s（Ubuntu 保持 30s），不改变生产代码行为。


## V0.3.9 — PR #39 姿势/关键点连续性审核（2026-12-15）

- PR #39 已 squash 合并至 main；merge commit：`b0711e3a3e6732362bc821a8c2228f2efa7d14fd`。
- PR-head CI run `49482906787` 四项全部成功：Ubuntu Python 3.10：285 passed / 1 skipped；Ubuntu Python 3.12：285 passed / 1 skipped；Windows Python 3.10：286 passed；Windows Python 3.12：286 passed。
- 实现为外部关键点 sidecar 的只读审核：逐帧 sidecar 绑定帧 SHA-256，校验 schema/provider/model、归一化坐标与置信度、输入大小及关键点数量；识别相邻帧位移突变和三帧中点偏差，写入去重的人审队列。
- 不含内置姿势推理，不声称图像语义识别；真实姿态模型/标注导出兼容性、真实动画素材阈值校准、快速运动/遮挡/镜头变化误报评估仍需手工验收。
- 合并后 main push CI run `49483722296` 在文档同步前已创建，初始状态 queued；需以文档同步提交对应的最新 main push workflow 为准确认。


## V0.4.0 — 跨镜头连续性参考配置（PR #40 已合并）

- [x] 新增项目级 continuity profile，可从已配置 Shot 捕获已批准参考，也可手动添加/移除参考条目。
- [x] 配置条目沿用 reference asset ID，不复制素材；记录类别、usage、主参考、权重和备注。
- [x] 数据库约束项目归属、APPROVED 状态、类别/usage 映射；每个 profile 的每种 usage 最多一个主参考。
- [x] 支持 profile 列表/详情/删除；删除配置不会删除参考资产。
- [x] 支持将 profile 应用到同项目其他 Shot；重复应用幂等，目标 Shot 已有绑定保留。
- [x] 默认不覆盖目标 Shot 的主参考；仅显式 `--replace-primary` 才替换或提升配置主参考。
- [x] 被归档参考在 profile 中保留历史可见性，但应用时作为 unavailable 跳过。
- [x] 新增 CLI 与测试覆盖跨项目拒绝、草稿/归档门禁、主参考冲突、显式替换、幂等、删除资产保护和数据库 trigger。
- [x] PR #40 最终 head 的 Ubuntu / Windows × Python 3.10 / 3.12 CI 四项全绿并已 squash 合并。
- [ ] 使用真实项目验证角色/场景参考配置的跨镜头复用流程与团队权限/命名约定。
- [x] 本功能边界已明确：仅复用参考配置，不提供视觉身份识别、动作迁移或镜头语义连续性判定。


## V0.4.1 — 连续性参考配置应用预览（PR #41 已合并）

- [x] 新增只读 preview service，显示 to_add / to_promote / already_bound / unavailable / primary_conflicts。
- [x] 预览与 apply 使用一致的同项目、审批状态和主参考冲突规则；支持 replace-primary 预览。
- [x] 预览不写入 Shot 绑定、不更改主参考、不写审计事件。
- [x] 新增 CLI `continuity-profile-preview`，正式 apply 仍需单独执行。
- [x] 显式替换模式下列出将被降级的目标主参考（primary_replacements），不会隐藏替换影响。
- [x] 新增测试验证只读行为、审计事件不变、跨项目拒绝、参数校验、主参考冲突、归档不可用和显式提升/降级计划。
- [x] PR #41 已 squash 合并；PR-head 四项 CI 全绿。
- [ ] 手工验证预览结果与真实团队参考配置审批流程。

### V0.4.1 — PR #41 合并记录

- [x] PR #41：https://github.com/heardof/ai-animation-studio/pull/41
- [x] Squash merge commit：`c7cfab86ec8db63b76b5b1b9ee0df3d6bd9562a6`。
- [x] 最终 PR head：`13379236f810107b7d3d59d95429dca1bb673737`；workflow run `49487776432` 四项全部成功。
- [x] PR-head CI：Ubuntu Python 3.10/3.12 各 299 passed、1 skipped；Windows Python 3.10/3.12 各 300 passed。
- [x] V0.4.0 合并后 main push run `49486280581` 四项全部成功：Ubuntu Python 3.10/3.12 各 296 passed、1 skipped；Windows Python 3.10/3.12 各 297 passed。
- [ ] 手工验证真实团队参考配置审批流程；CI 不替代真实项目工作流验收。


## V0.4.3 — 连续性参考配置历史差异（PR #43 已合并）

- [x] 新增只读 revision diff API，先分别验证两个版本快照的 SHA-256，再比较配置字段和参考资产条目。
- [x] 差异按 reference asset ID 稳定匹配，分别输出 added / removed / changed；changed 逐字段列出 from/to，覆盖资产版本、哈希、状态、主参考、权重和备注等快照字段。
- [x] 新增 CLI `continuity-profile-diff PROFILE_ID FROM_REVISION TO_REVISION`。
- [x] 新增测试覆盖新增/移除参考、资产修订引起的字段变化、无效/不存在版本和 CLI 参数。
- [x] PR #43 squash 合并：`3ef7eddd0aced61054567ad7ee674f2e9cff2682`。
- [x] PR-head workflow run `49494796968`：Ubuntu / Windows × Python 3.10 / 3.12 四项全部成功。
- [ ] 在代表性真实项目中核对 diff 输出可读性；CI 不替代真实项目手工验收。该功能只比较已保存快照，不恢复配置、不修改资产或 Shot。


## V0.4.3 — PR #43 合并与主线验证（2026-12-15）

- [x] PR #43 已 squash 合并；merge commit：`3ef7eddd0aced61054567ad7ee674f2e9cff2682`。
- [x] PR-head CI run `49494796968`：Ubuntu/Windows × Python 3.10/3.12 四项全部成功。
- [x] 合并前 main 文档提交 `5edbfb0a232d77cd2998fe589ff38a0432fb587f` 的 push CI run `49493832950` 四项全部成功。
- [ ] 确认本次合并后的最新 main push workflow 四项全绿；真实项目 diff 可读性仍需手工验收。


## V0.4.4 — 连续性参考配置历史版本恢复（实现中）

- [x] 新增 restore_continuity_profile_revision：仅接受通过 SHA-256 校验的历史快照。
- [x] 恢复采用单一 SQLite 写事务：检查项目归属、资产仍为 APPROVED、资产版本与 SHA-256 与历史快照完全一致，再替换 profile 名称/描述和参考集合。
- [x] 恢复不会覆盖或删除历史 revision；成功后追加 restored_from_revision:N 新 revision，并写审计事件。
- [x] 失败时整体回滚；缺失资产、跨项目资产、已归档/未审批资产、资产版本或哈希变化、重复主参考均拒绝恢复。
- [x] CLI：continuity-profile-restore PROFILE_ID REVISION。
- [x] 新增测试覆盖成功恢复、追加历史记录、旧 revision 保持可读、资产版本/审批失效时原子拒绝，以及 CLI 参数。
- [ ] Ubuntu / Windows × Python 3.10 / 3.12 PR CI 四项全绿后合并。
- [ ] 真实项目手工验证历史配置回放与审批流程；该功能不恢复历史资产文件本身，也不回滚 Shot 绑定。



## V0.6.0 — 跨平台桌面工作台（实现中）

- [x] 新增基于 Python 标准库 Tkinter 的桌面工作台，支持浏览项目、镜头和帧批次。
- [x] 新增项目暂停、人工接管、恢复生产控制入口，沿用项目状态服务与审计事件。
- [x] 新增 `aianim-workbench --root WORKSPACE` 启动命令，核心依赖不增加 GUI 第三方包。
- [x] 新增工作台数据与人工接管状态测试。
- [x] 版本号更新为 0.6.0。
- [ ] Ubuntu/Windows × Python 3.10/3.12 PR CI 全绿并合并。
- [ ] 桌面交互、DPI/主题差异、无图形环境启动等真实平台验收。

## V0.6.0 — 跨平台桌面工作台（开发完成）

- [x] Tkinter 桌面界面展示项目、镜头、批次和 OPEN 审核项。
- [x] 支持项目暂停、人工接管和恢复生产。
- [x] 支持审核人接受、驳回或解决质量候选；驳回需要原因并持久化审计历史。
- [x] 项目仪表盘展示项目任务状态与优先级，提供跨项目筛选。
- [x] 项目资产浏览面板显示类别、版本、审批/锁定状态与备注。
- [ ] 帧序列缩略图/播放、AI Director 专家工作流和跨平台打包/实机验收仍在推进。

## V0.7.0 — 图像质量与可靠性审查（开发中）

- [x] 新增只读静态图像质量候选：低灰度变化标记可能空白帧，低边缘强度标记可能模糊。
- [x] 限制单图 100 MiB / 100 MP、拒绝符号链接；结果只供人工审核，不改图、不自动放行。
- [x] 新增 `image-quality-audit` CLI、阈值校验和合成图像测试。
- [ ] 完成 Ubuntu/Windows × Python 3.10/3.12 PR CI 并合并。
- [ ] 后续质量路线：噪点/透明边缘/损坏文件报告、音视频质量检查、缺陷复测闭环及任务资源调度/崩溃恢复。
- [ ] 启发式阈值需以真实动画素材校准；结果不得单独作为质量门禁。

## V1.0.0 — 端到端发布准备（开发中）

- [x] 新增只读 `project-preflight`，检查 SQLite 完整性/外键、阻塞项目状态、失败任务、资产缺失或哈希不符、镜头缺帧/帧文件缺失及 OPEN 审核候选。
- [x] 新增 CLI 与测试；报告区分 ERROR/WARNING，门禁失败不修改项目数据。
- [x] 增加安全项目 ZIP 导出：只打包项目目录、拒绝符号链接/越界路径、限制文件数和总大小、生成 SHA-256 清单并写出后逐项校验，再原子替换目标文件。
- [x] 新增 `project-export` CLI、测试和使用说明。
- [ ] 继续完成可恢复的队列/崩溃恢复、渲染交付、备份/升级路径。
- [ ] Windows/Linux 安装和完整样例项目仍需真实机器验收。
- [x] macOS 安装和完整样例项目验收 N/A（用户明确排除 macOS 支持）。

## V0.5.0 — 连续性配置乐观并发控制（实现中）

### 目标
避免两个操作者基于同一旧版 profile 同时编辑时，后提交者静默覆盖或基于过期状态执行历史恢复。采用现有 append-only revision 作为并发令牌，不增加数据库表或迁移。

### 已实现
- [x] 新增 expected_revision 校验：在 SQLite `BEGIN IMMEDIATE` 写事务内读取当前最大 revision，并与调用方提交的期望版本比较。
- [x] profile 添加参考、移除参考、历史版本恢复均支持 expected_revision；版本不匹配时在任何业务写入前抛出明确冲突错误。
- [x] CLI 为 add/remove/restore 提供 `--expected-revision`；省略时保留旧版 CLI/API 兼容行为。
- [x] 新增自动化测试覆盖成功的带版本写入、过期版本 add/remove/restore 拒绝、拒绝后 profile 引用集合不变，以及 bool/非整数/非正数版本参数拒绝。
- [ ] 完成代码审查并通过 Ubuntu/Windows × Python 3.10/3.12 PR CI。
- [ ] 补充真实多操作者并发验收；SQLite 锁与版本冲突行为在代表性共享工作区验证。
- [ ] V0.5.0 完成后更新本文件、TEST-REPORT、ACCEPTANCE、README 和包版本；四格 CI 全绿后 squash merge。

### 使用约定
先运行 `continuity-profile-history PROFILE_ID` 读取最新 revision，再在写操作中传入 `--expected-revision N`。若返回 Stale continuity profile revision，先重新读取历史和当前 profile，再由操作者决定如何重试；程序不会自动重放用户编辑。

# 当前开发状态 — V1.0.0 备份恢复与安装包（已合并）

- [x] PR #59 的 FFmpeg Shot 渲染与报告已合并（merge SHA `28da17b0d2e42b23b3c47fb57f10aeec6f05d8cb`）。
- [x] 实现 SQLite 在线快照、项目文件 SHA-256 清单、CRC 检查、归档路径限制、数据库完整性/外键检查及恢复到空目录；提供 `backup-create`、`backup-restore` CLI。
- [x] 增加 Ubuntu/Windows/macOS × Python 3.10/3.12 wheel/sdist 构建、Twine 元数据和 CLI smoke workflow。
- [x] 本分支 CI 全绿后已合并（PR #61，`1121457dd2144c548e862393f1b0074aedc6a5d5`）。
- [ ] Blender/FFmpeg 完整音视频交付规格、Clean install 和 Krita/OpenToonz/Blender 多平台实机验收仍待完成；托管 CI 不等同于真实动画制作流程验收。

# 当前开发状态 — V1.0.0 Skill 完善与 Windows 实机验收（2026-12-17）

- [x] 整合 PR #62 的核心渲染修正（`-frames:v` 精确帧数限制与 `tests/test_rendering_integration.py`），并新增 `render-shot --audio`（项目内音轨合成与防越界/符号链接校验）及 `--crf` 参数支持。
- [x] 将 `SKILL.md` 更新为 `1.0.0`（完整仓库结构、基础验收清单核对、60+ CLI 命令实战手册），同步更新 `pyproject.toml`、`studio/cli.py`（`--version`）与 `studio/core.py` 初始化能力清单。
- [x] 本地 Windows Python 3.12.16（`uv` 环境）执行 `python -m compileall -q studio tests` 与 `python -m pytest -q`：**328 passed, 1 skipped**（含真实 Windows FFmpeg/ffprobe 音视频集成测试）。
- [x] GitHub Actions `Python tests`（run `50044825313`：Ubuntu/Windows × Python 3.10/3.12 四格全绿）与 `Build installable packages`（run `50044825315`：Ubuntu/Windows/macOS × Python 3.10/3.12 六格全绿）全部通过。
- [x] Windows 干净虚拟环境构建并安装 `ai_animation_studio-1.0.0-py3-none-any.whl`（Twine 检查通过）：验证 `aianim --version`（`aianim 1.0.0`）、`aianim --help`、`aianim-workbench --help`、`init`、24 帧 1280×720 真实 FFmpeg 9.1 H.264+AAC 渲染（1.0s，SHA-256 `a768bf0eba7156814393e67748a7568ecb1e2f3f7c65ad85b9a540411a6ef912`）、`project-preflight`、`project-export`（28 文件）、`backup-create`（30 文件）及 `backup-restore` 到空目录后全部 28 个项目文件 SHA-256 一致。
- [ ] 待用户本机/目标环境完成：安装 Krita / OpenToonz / Blender 后的真实 GUI 往返验收与真实美术素材视觉阈值校准。


# V2.0.0 规划补充 — 跨媒介参考资产中心与 2D 动画主线（2026-12-19）

- [x] 在 `docs/V2.0.0-DEVELOPMENT.md` 新增第二十三章：Universal Visual Reference & 2D Animation Production。
- [x] 明确素材库不是 Blender 专属：统一管理角色、场景、动作、镜头构图、画风、特效、色彩与声音参考；支持本地素材、用户上传和可插拔公开来源 Provider。
- [x] 增加 AI 主动检索、视觉理解、去重/排序、来源与授权追踪、Moodboard/角色板/场景板/动作板，以及参考图转化为 StyleSpec/角色/场景约束的流程。
- [x] 将 2D 设为与 3D 并列的一等生产路线：手绘逐帧、2D 骨骼/切片、混合 2D；覆盖关键帧、中间帧、清稿、上色、Exposure Sheet、Timing/Spacing、合成、摄影机运动和音画导出。
- [x] 增加 2D 帧级一致性/动作连续性检查、问题帧定位、局部返工与已批准帧锁定要求。
- [x] 新增 ReferenceAsset、ReferencePack、AnimationPlan2D、FrameReview 数据契约及 V2-1470 至 V2-1522 开发/验收任务。
- [ ] 尚未实现上述代码功能；当前提交是 V2.0.0 技术规划文档更新，不代表参考检索或 2D 自动生产已可运行。
- [ ] 后续开发优先从 ReferenceAsset/Provider/本地素材索引与 2D 镜头/时间轴数据模型切入，再完成最小端到端 2D 样片。
- [ ] 端到端验收目标：10 秒、24FPS 2D 样片，包含角色连续动作、镜头运动、多层背景、声音、参考来源/授权清单和局部返工验证。

文档分支：`docs/v2.0.0-complete-development-plan`  
V2.0.0 开发计划：`docs/V2.0.0-DEVELOPMENT.md`


# V2.0.0 规划补充 — 动画技法图谱与动态风格情报库（2026-12-19）

- [x] 在 `docs/V2.0.0-DEVELOPMENT.md` 新增第二十四章：Animation Technique Atlas & Living Style Intelligence。
- [x] 明确拆分 Visual Style、Animation Technique、Rendering Method 三个维度，支持跨维度组合，不再把风格名称当作完整制作方案。
- [x] 增加 2D、3D、2.5D、Stop Motion、Motion Graphics 等制作技法目录。
- [x] 增加 PBR/真实感渲染、NPR、Toon/Cel、Freestyle、Grease Pencil Line Art、反向外壳描边、手绘/水彩/网点等渲染配方方向。
- [x] 增加 Blender 三渲二专项技术配方要求，包括模型轮廓、着色、描边、光影、纹理、合成和连续帧稳定性。
- [x] 增加开放式风格分类、Style Pack、同内容多风格样片、网络风格发现、AI 策展和人工审核。
- [x] 增加 TechniqueDefinition、RenderRecipe、StylePack、StyleDiscovery 数据契约及 V2-1523 至 V2-1580 任务。
- [ ] 上述内容目前是开发规划，尚未实现技法执行引擎、网络发现服务或自动风格配方生产。
- [ ] 后续实现必须验证真实软件版本和样片；教程摘要不能作为功能完成证据。
- [ ] 外部图片/视频仅可按许可用于参考或生产，必须保存来源与授权状态；不得将网络可访问等同于可复制、可训练或可商用。

开发计划：`docs/V2.0.0-DEVELOPMENT.md`（第二十四章）


# V2.0.0 规划补充 — 电影化多镜头导演与剪辑系统（2026-12-19）

- [x] 在 `docs/V2.0.0-DEVELOPMENT.md` 新增第二十五章：Cinematic Multi-Shot Direction & Editing。
- [x] 明确叙事类动画默认采用多镜头规划；仅在用户明确要求或导演论证合理时使用单镜头/长镜头。
- [x] 增加景别、摄影机角度、构图、运镜、剪辑方式、节奏和镜头叙事目的的结构化镜头语言库。
- [x] 增加剧本到 Shot Breakdown、Storyboard、Animatic、正式逐镜头生产、Sequence 剪辑的流程。
- [x] 增加 Coverage 检查、180 度轴线、视线/动作/空间连续性、镜头重复和节奏问题检测。
- [x] 增加 ShotSpec、StoryboardPanel、SequenceEdit、ContinuityFinding 数据契约及 V2-1581 至 V2-1638 开发/验收任务。
- [ ] 当前仅完成技术规划文档，尚未实现自动拆镜头、分镜 Animatic、多镜头剪辑时间轴或跨镜头连续性检测。
- [ ] 后续实现应优先完成剧本→Shot Breakdown→Storyboard→Animatic 的最小闭环，再接入逐镜头渲染和最终剪辑。
- [ ] 端到端验收目标：30 秒、至少三个场景的多镜头宣传片；必须有镜头目的、不同景别/角度、剪辑节奏、声音和连续性检查，不能仅通过堆镜头数验收。

开发计划：`docs/V2.0.0-DEVELOPMENT.md`（第二十五章）


## 2026-12-20 — Scene Composition Intelligence 规划补充
- 更新 `SKILL.md` 至 1.2.0，增加强制场景逻辑分析、人口规划、背景人物差异、环境空间完整性、多机位连续性和场景质量审查规范。
- 在 `docs/V2.0.0-DEVELOPMENT.md` 新增第二十八章与 V2-1742 至 V2-1781，共 40 项开发/验收任务。
- 在总体能力和最终发布门槛中加入人口计划、环境空间完整性及真实样片要求。
- 本轮未修改产品代码，未生成样片，未运行自动化测试/CI；所有新能力保持 PLANNED。


## 2026-12-20 — Professional software ecosystem and deep creative direction
- Updated `SKILL.md` to 1.3.0 with a V2 software ecosystem matrix, per-application advanced Skill Pack requirements, L0–L4 evidence levels, interoperability standards and default DEEP_CREATIVE policy.
- Added Chapter 29 and tasks V2-1782 through V2-1831 for Web 3D, real-time engines, DCC, 2D animation, compositing, editing, audio and cross-app pipeline.
- Added Chapter 30 and tasks V2-1832 through V2-1851 for deep concept exploration, design bibles, anti-shortcut controls, independent review and quality gates.
- No additional software was installed or connected. No product code, sample animation or automated test was produced in this documentation-only update.


## 2026-12-20 — Online Asset Intelligence documentation update
- Updated `SKILL.md` to 1.4.0 with mandatory multi-source asset search, per-asset license verification, download approval, quarantine/security checks, software-specific import and provenance.
- Added Chapter 31 and tasks V2-1852 through V2-1891 (40 tasks).
- Recorded candidate providers and their authentication/license constraints; revalidate terms at implementation time.
- No product code, downloads, imports or CI tests were performed.


## 2026-12-20 — Environment Bootstrap 与安装计划 dry-run 进展（PR #64）

- PR：`https://github.com/heardof/ai-animation-studio/pull/64`；分支：`v2/environment-bootstrap-p0`。
- Environment Bootstrap 已新增版本化统一报告、只读 CLI、OS/Shell/包管理器探测、Python/Git/磁盘/可选网络探测、硬件与创意工具清单、依赖分级；旧字段保持兼容。
- 新增 `studio/install_plan.py` 与 `aianim install-plan`：只生成 dry-run 计划，不执行安装、不联网、不修改系统；未知包 ID/来源/许可/费用/权限均显式标记待核验，不猜测安装命令。
- 安全约束：Windows/Linux 为支持平台；macOS 不支持；AI 视频生成模型/服务始终 PROHIBITED。
- Windows Python 3.12 的先前 CI 暴露测试夹具问题（Windows 上没有 `os.sysconf`），已改为允许缺失属性的 monkeypatch；随后 CI 被新提交 supersede，必须以最新 HEAD 的完整矩阵为准。
- 本次 dry-run 规划新增测试覆盖 Windows 包管理器候选、缺失依赖分级、未知元数据阻断、macOS unsupported、optional selection 和 CLI parser。
- 尚未声明完成：V2-1719/1720/1721/1722/1723/1724/1725 仍需最新 CI 与/或真实环境验证；真实 DNS/TCP、真实 GPU/驱动、Krita/OpenToonz/Blender/FFmpeg 环境仍是 NEEDS_REAL_WORLD_TEST。
- 下一步：确认最新 PR HEAD 的 Windows/Linux × Python 3.10/3.12 CI；修复失败；之后继续 V2-1726 Windows 安装适配（仅在包来源/许可/权限核验完成后），并同步本文件。


## 2026-12-21 — Environment Bootstrap PR #64 merged

- PR #64 merged to `main` (squash merge commit: `674c3191856121408130b9f7201be0cc9af3b28b`).
- PR head: `76ecc75e86b9df7d95892eddae4e3b2a8dca0d5c`; Python tests run `50637562145`: Windows/Linux × Python 3.10/3.12 all succeeded; package build run `50637562217`: Windows/Linux × Python 3.10/3.12 all succeeded.
- V2-1719, V2-1720, V2-1724 and V2-1725 are marked complete with code/test evidence in the development checklist.
- V2-1721 remains PARTIAL pending a real bounded DNS/TCP probe. V2-1722 remains PARTIAL / NEEDS_REAL_WORLD_TEST pending real GPU/driver/backend validation. V2-1723 remains PARTIAL / NEEDS_REAL_WORLD_TEST pending real Krita/OpenToonz/Blender/FFmpeg execution and export checks.
- Install-plan is dry-run only: no software was installed and no host configuration was changed. Unknown package metadata remains blocked; AI video generation remains prohibited; Windows/Linux only.
- Next implementation task: V2-1726, Windows official package-manager metadata/adaptation. Installation must remain opt-in and must not run against a user machine without explicit authorization.


## 2026-12-21 — Package manager adapters in progress

- PR #65 merged: `8a4f7bad0d8afc3f31c7a98684caabe117818767`. PR-head Python tests and package builds passed all four Windows/Linux × Python 3.10/3.12 jobs.
- Windows WinGet catalog now provides review-only candidates for FFmpeg/ffprobe, Krita and Blender. No install command is emitted; V2-1726 remains PARTIAL pending target-machine metadata/license/scope verification and actual approved install + smoke test.
- PR #66: Linux distro and Debian/Ubuntu apt dry-run candidate adaptation. It safely parses os-release without shell execution; Debian-family package candidates are review-only. Fedora/other distro package IDs and OpenToonz remain blocked pending source verification.
- PR #66 CI and real distro/package installation checks are not yet complete. No installation or host mutation has been performed.
- Next: finish PR #66 test matrix, then implement V2-1729 project-local Python dependency isolation without running installs on the user's host; follow with V2-1730 provenance/hash checks and V2-1731 explicit approval gates.


## 2026-12-21 — PR #66 merged; V2-1729 implementation branch

- PR #66 squash-merged to `main`: `a3f4be4cd334029c31f25670cd6b28c5b5d4eefc`.
- PR #66 head `9ce6c6ee96cb86daf39be6a7ac42ce25e4b5cace`: Python tests and package build matrices passed on Windows/Linux × Python 3.10/3.12 (all eight checks successful).
- Linux adapter safely parses `/etc/os-release`; Debian/Ubuntu apt package IDs are review-only dry-run candidates. No package manager was executed and no software was installed.
- V2-1728 remains PARTIAL pending real distro metadata/license review and approved installation/post-install smoke test.
- V2-1729 implementation is being carried on `v2/python-venv-isolation-main` based on current main to avoid reintroducing already-squash-merged PR #66 commits.
- Added `studio/venv_manager.py`, CLI `venv-setup`, and `tests/test_venv_manager.py`. Default operation is read-only; `--apply` is required to create/reuse project-local `.venv`; `--with-images` only selects the declared optional extra. Uses no shell, system package manager or global pip; rejects symlinked/unrelated/incomplete venv paths; reports failed setup without silently rolling back or deleting files.
- Additional negative coverage ensures pip is not run if venv creation did not produce an interpreter. AI video generation remains explicitly prohibited.
- V2-1729 remains unchecked pending Windows/Linux × Python 3.10/3.12 CI, package build, and real clean-directory venv/install/CLI smoke tests.
- Next: open PR for V2-1729 after reviewing branch diff, wait for complete CI, fix failures, merge only on green checks; then implement V2-1730 source/hash/signature verification.


## 2026-12-21 — V2-1730 supply-chain verification implementation (pending CI)

- PR #67 merged to main with merge commit `a9a9a7120e1dc5942199d03a8239444909d03897`; project-local Python venv isolation code and CLI are now in main.
- Added `studio/supply_chain.py`, `tests/test_supply_chain.py` and `aianim verify-artifact`.
- Verifier is offline-only: it never downloads, installs or executes an artifact. The manifest's HTTPS source hostname must match a caller-supplied exact allowlist; SHA-256 is mandatory and compared against the local artifact.
- Optional Ed25519 signature covers canonical JSON provenance metadata (name, version, source URL and SHA-256), using a separately trusted public key not supplied by the manifest.
- Unsigned hash matches are explicitly not reported as authenticated publisher provenance; source URL query tokens are redacted in output.
- No external artifact was downloaded or installed. V2-1730 remains unchecked pending Windows/Linux × Python 3.10/3.12 CI, package builds and signature runtime validation.


- Added optional `signatures` dependency extra (`cryptography>=41`) for Ed25519 verification; it is not part of the default install.
- Extended project-local `venv-setup --with-signatures` so users can explicitly install signature verification support into the project `.venv` without modifying global Python.
- CI test matrix now installs the optional signature extra so real Ed25519 verification and metadata-tampering tests execute instead of being skipped.


## 2026-12-21 — V2-1729 / V2-1730 merged; V2-1731 implementation in review

- PR #67 merged: `a9a9a7120e1dc5942199d03a8239444909d03897`.
- PR #70 merged: `7e991c9a00e1e47753d042acb51106cf0f38379b`.
- PR #70 final CI: workflow run `50697683124` passed Ubuntu/Windows × Python 3.10/3.12; package workflow run `50697683118` passed all four build jobs.
- Test summaries: Ubuntu Python 3.10/3.12 each 375 passed, 3 skipped; Windows Python 3.10/3.12 each 376 passed, 2 skipped.
- All four runners performed a real project-local `.venv` creation/install with `--with-signatures`, invoked the installed `aianim --help` entry point and imported cryptography 51.0.1. This was performed only on disposable GitHub runners.
- V2-1729 and V2-1730 are complete at the code/CI acceptance level. V2-1726/V2-1728 still require target-machine metadata/license and real-world checks.
- V2-1731 is now on clean main-based branch `v2/install-approval-gates-main`; its local review records deliberately do not authenticate approvers or authorize installation. CI and trusted external identity/policy integration remain open.


## 2026-12-21 — PR #71 merged; V2-1732 install execution lifecycle started

- PR #71 merged to main: V2-1731 per-item approval review gates and validation CLI.
- PR #71 final test workflow run `50700701960`: Ubuntu Python 3.10/3.12 each 391 passed, 3 skipped; Windows Python 3.10/3.12 each 392 passed, 2 skipped. Package build run `50700701994`: all four builds passed.
- V2-1731 remains PARTIAL by design: local review records cannot authenticate approvers or grant install permission; trusted external identity/policy integration is not configured.
- Started `v2/install-execution-lifecycle` for V2-1732. Added `studio/install_execution.py` with a guarded API, execution-fingerprint binding, idempotency ledger, lock, bounded retries, failure isolation, redacted logs and explicit rollback authorization. Added `install-execution-plan` CLI, which is dry-run only.
- The executor blocks apply unless an application-owned trusted verifier confirms both identity and authorization for the exact command/policy. No package manager or installer has been executed.
- V2-1732 remains unchecked pending Windows/Linux CI and code review; actual execution remains blocked until trusted approval integration exists.


- 2026-12-21 — V2-1732 timeout requirement update
  - User requirement: installation task execution must support a 30-minute runtime.
  - Raised the bounded per-command install/rollback timeout ceiling from 600 to 1,800 seconds (30 minutes); default is 1,800 seconds (30 minutes). Callers may explicitly select a shorter timeout.
  - Added boundary tests accepting 1,800 seconds and rejecting 1,801 seconds. No timeout is silently extended; the configured value is passed to subprocess.run.

  - The default timeout is also 1,800 seconds, not merely the configurable ceiling, so callers get the requested 30-minute execution window unless they explicitly choose a shorter limit.


## 2026-12-21 — PR #72 merged; V2-1732 code/CI accepted, external authorization remains blocked

- PR #72 `feat(v2): add guarded idempotent install execution lifecycle` merged to main as `a086953756dba69415eadfdcd58b92da177d185a`.
- Final Python test run `50710371874`: Ubuntu Python 3.10/3.12 each 430 passed, 3 skipped; Windows Python 3.10/3.12 each 431 passed, 2 skipped.
- Final package build run `50710371860`: Windows/Linux × Python 3.10/3.12 all four jobs passed.
- Install and rollback subprocess timeout defaults to 1,800 seconds (30 minutes); callers may explicitly choose a shorter timeout. Boundary tests accept 1,800 and reject 1,801 seconds.
- No installer, package manager, host configuration or rollback command was executed. V2-1732 remains PARTIAL until an application-owned trusted external identity/policy verifier is integrated.
- Started `v2/post-install-verification` for V2-1733: version checks and deterministic smoke tests for FFmpeg, ffprobe and Blender; Krita/OpenToonz are honestly reported as version-only until documented headless smoke contracts are available.

- V2-1733 probes isolate HOME/USERPROFILE/APPDATA/XDG and Blender user config/scripts/data/extensions into per-probe temporary directories; these directories are removed after each check.


## 2026-12-21 — PR #73 merged; V2-1733 code/CI accepted, workstation smoke acceptance remains

- PR #73 `feat(v2): add post-install version and smoke verification` merged to main as `0da8997851a64d17a886105f5955091f84595f3b`.
- Python test run `50712588137`: Ubuntu Python 3.10/3.12 each 453 passed, 3 skipped; Windows Python 3.10/3.12 each 454 passed, 2 skipped.
- Package build run `50712588200`: Windows/Linux × Python 3.10/3.12 all four jobs passed.
- FFmpeg deterministic null-render, ffprobe temporary-WAV probe, Blender headless factory startup, executable/version matching, timeout/error handling, credential redaction, dependency-bound install-result gate and temporary user-profile isolation are covered by tests.
- Krita/OpenToonz intentionally remain version-only; no undocumented GUI automation is claimed. Real workstation smoke tests for actual installed binaries remain a PARTIAL/NEEDS_REAL_WORLD_TEST acceptance item.
- No installer or package manager was run. No network or AI video-generation service was invoked.
- Started `v2/alternative-production-routes` for V2-1734: deterministic alternatives and production-route decision support when required tools are unavailable.


## 2026-12-21 — V2-1734 alternative production routes started

- Started branch `v2/alternative-production-routes` after PR #73 merged.
- Added a deterministic route catalog for missing Python, FFmpeg, ffprobe, Krita, OpenToonz, Blender and Pillow dependencies.
- Routes report supported/excluded capabilities, quality impact, limitations, missing capabilities and approval requirements. Default quality floor does not permit silent capability reduction.
- Added FFmpeg deferred-delivery route that preserves frame sequences/audio assets and explicitly prohibits AI video-generation substitution.
- Added `alternative-routes` CLI. It uses existing read-only tool probes when no explicit inventory override is supplied. It does not install, download or switch tools; automatic inventory detection runs bounded read-only version probes only and never opens a production GUI/project or writes output. No safe route returns a nonzero status.
- CI pending; next step is full Windows/Linux × Python 3.10/3.12 validation and code review.


## 2026-12-22 — 原生命令输出解码修复（中文 Windows + Python UTF-8 模式）

- 分支：`fix/native-command-output-decoding`（基于 main）。
- 本机实测：Windows 11（OEM/ANSI 代码页 936 即 GBK）、Python 3.12.10、UTF-8 模式（`PYTHONUTF8=1`）下，main 的 `studio.initialize()` 与基线测试产生 138 个 warning。原因是 13 处 `subprocess.run(..., text=True)` 按 UTF-8 解码原生命令输出，而 `cmd /c ver` 输出 GBK 字节；解码在 subprocess 读取线程里抛 `UnicodeDecodeError`，输出被静默丢弃，shell 探测返回 `version: None`。
- 影响面：Python 3.15 起 UTF-8 模式默认开启（PEP 686），届时所有非 UTF-8 代码页的 Windows 都会受影响；CI 运行在英文系统上，无法复现。
- 修复：`studio/util.py` 新增 `decode_output()`、`decoded()`、`run_text()`：以字节捕获输出，先按 UTF-8 解码，失败时回退到 Windows 的 OEM 代码页（`oem`）或 latin-1，并替换无法解码的字节。替换了 bootstrap、environment、tools、rendering、krita、opentoonz、install_verification、install_execution、venv_manager 中的全部 `text=True` 调用；注入式 `runner` 改为按字节捕获后由调用方解码，现有测试桩（返回 str）保持兼容。
- 新增 `tests/test_native_output_decoding.py`（9 项）：UTF-8/ASCII/文本直通、非 UTF-8 字节不抛异常、真实子进程写入非 UTF-8 字节、注入 runner 结果解码、`cmd /c ver` 探测；其中 2 项仅在 OEM 代码页为 936 的 Windows 上运行。
- 证据（本机，UTF-8 模式）：修复前 `cmd ver probe -> {'status': 'AVAILABLE', 'version': None}`；修复后 `'version': 'Microsoft Windows [版本 10.0.26200.9457]'`。分支最终 head 全量测试 497 passed, 4 skipped, 0 warning（main 基线 487 passed, 4 skipped, 138 warning）。
- 另：`.gitignore` 加入 `*.egg-info/`（`pip install -e .` 会在仓库根目录生成未跟踪目录）。
- 未涉及安装器、包管理器、网络服务或 AI 视频生成。
- 同分支另修复（真机环境探测发现）：`studio/tools.py` 的通用探针对 FFmpeg/ffprobe 使用 `--version`，而 FFmpeg 9.x 已拒绝 GNU 风格长选项（"Option not found"，退出码异常），导致真实机器上 ffmpeg/ffprobe 被判为 `LAUNCHABLE`、编码器能力 `NOT_PROBED`。改为按工具使用其文档写法：FFmpeg/ffprobe 用 `-version`，Blender 保留 `--version`。修复后本机 `environment-check` 报告 ffmpeg/ffprobe `TEST_PASSED`，8 个编码器（libx264、libx265、libvpx-vp9、libaom-av1、prores_ks、gif、png、ffv1）全部可用。
- 同一次真机 `environment-check` 的证据（V2-1721/1722/1723，Windows 11 26200）：真实 DNS/TCP 探测 `api.github.com:443`、`pypi.org:443` REACHABLE，探测时 `github.com:443` UNREACHABLE 并被如实报告；GPU 为 NVIDIA GeForce RTX 2050（4 GiB 显存，驱动 621.24，来源 nvidia-smi），后端 cuda=true、vulkan=true、rocm=false、directml=false；winget v1.30.320、PowerShell 5.1.26100.9444、cmd 版本均正确识别；Krita/OpenToonz/Blender 尚未安装（NOT_FOUND）。

## 2026-12-21 — V2-1735 Production Task Engine（实现候选，PR #76 尚未合并）

- 新增 `studio/task_engine.py`：统一任务表、状态机、优先级队列、最大尝试次数、worker lease/heartbeat、JSON 检查点、取消请求/worker 确认、过期 lease 恢复、父子任务和 append-only 事件。
- 旧 `tasks` 表继续保留；`Studio.create_task/update_task` 通过兼容适配器同步到统一任务记录，旧 task ID、状态字段、deliverable 行为保持兼容。
- 新增外部作业链接与状态同步 API；FrameOps `get_job` 和 Inbetween `_snapshot` 已自动登记/同步对应统一任务，旧作业在首次读取时惰性映射，领域逐帧检查点仍由原模块负责。
- 新增 `production-task-create/list/show/claim/claim-next/checkpoint/heartbeat/finish/ack-cancel/retry/cancel/resume-expired` CLI；默认 worker lease 为 1,800 秒（30 分钟），可用 heartbeat 延长。
- 新增 `tests/test_task_engine.py`，覆盖旧任务迁移/兼容、状态机、worker lease、检查点、重试、取消、崩溃恢复、外部任务同步、审计不可变和 CLI。
- 该轮提交的 CI：run `50756473643`（Windows/Linux × Python 3.10/3.12；Windows 每个环境 532 passed, 2 skipped，Ubuntu 每个环境 531 passed, 3 skipped）；package run `50756473674` 四矩阵全部成功。
- 更正：本节此前写有“PR #76 已合并到 main”，与事实不符；PR #76 当时仍是 OPEN。最新状态以下方 2026-12-22 记录为准。


## 2026-12-22 — V2-1735 真机验收与缺陷修复（Windows 11 + WSL2 Ubuntu 24.04）

- 分支：`v2/production-task-engine`；PR #76 待 CI 通过后合并。
- 新增 `tests/manual/acceptance_task_engine.py`：pytest 不收集，必须在真机显式运行。覆盖真实多进程优先级抢占、非持有者进程攻击、真实时钟 lease 过期/旧 worker 围栏/并发恢复、升级时旧 `tasks` 批量迁移；写出 `report.json`，任一项失败即非零退出。
- 真机验收发现并修复了三个问题（单测任务数很少，CI 无法暴露）：
  1. `ProductionTaskEngine.list()` 默认 `limit=200` 静默截断：8 进程 × 240 任务的运行里只有 200 个任务被完成。新增 `offset` 分页与 `lease_owner` 过滤（CLI `--offset`、`--lease-owner`），README/SKILL 明确“一页不等于全部”。
  2. 旧任务一次性迁移每行一个事务：5,000 行耗时 39.3 秒（约 127 行/秒），数万任务的工作室升级后首次打开会无提示阻塞数分钟。改为每 500 行提交一次且全程复用一个连接；迁移中断后重入不会重复导入。同一机器 20,000 行 1.09 秒。
  3. 网络文件系统上的 lease 语义无法通过验收：SQLite 文件锁在网络共享和虚拟机共享文件夹上不可靠。新增 `storage_advisory()`：Windows 检测 `DRIVE_REMOTE`（UNC、映射网络盘、虚拟机共享文件夹），Linux 解析 `/proc/mounts` 中的 nfs/cifs/9p/virtiofs 等类型；报告 `multi_process_leases_guaranteed: false` 并只记录一次 `network_storage_warning` 事件，不阻断使用。
- Windows 11 10.0.26200（NTFS、Python 3.12.10、SQLite 3.49.1、16 逻辑核）：`python tests/manual/acceptance_task_engine.py --workers 12 --tasks 1200 --legacy-tasks 20000` → 37 项全部通过。12 进程抢占 1,200 任务 10.2 秒，0 次锁等待、0 次抢占竞争，优先级顺序零违反；非持有者进程 9,600 次尝试 0 次成功、数据零改动；并发恢复每个任务恰好一次，检查点零丢失。
- Linux（WSL2 Ubuntu 24.04.5、kernel 6.18、ext4、Python 3.12.3、SQLite 3.45.1）：同一命令 37 项全部通过；抢占 8.9 秒、0 次锁等待；20,000 行迁移 0.99 秒。
- 共享文件夹检测实测：WSL 的 `/mnt/c`、`/mnt/d` 为 9p，`storage_advisory` 报告 `network_filesystem: true`；Windows 的 UNC 路径 `\\localhost\D$\...` 判为远程卷，本地盘为 `local`。把数据库放在 WSL 回环 9p 上的观察运行（4 进程 × 100 任务）功能项通过但存储项按设计判为失败，整体 FAILED；吞吐约为 ext4 的四分之一，重新打开慢约 87 倍。真实跨机器 SMB/NAS 未测试，不声明支持。
- 分支全量测试（本机 Python 3.12.10）：537 passed, 4 skipped（main 基线 487 passed, 4 skipped）。
- 本机另发现、不在本 PR 范围：Python UTF-8 模式下 `subprocess.run(text=True)` 解码 `cmd /c ver` 的 GBK 输出失败，shell 探测丢失版本号并在读取线程抛 `UnicodeDecodeError`。在独立分支 `fix/native-command-output-decoding` 修复。
- V2-1735 结论：代码、CI、Windows 与 Linux 真机多进程、大批量升级迁移均已验收；多进程 lease 仅在本地卷上受支持，网络共享/虚拟机共享文件夹会被检测并告警，不支持并发 worker。
- 下一步：V2-1736 Asset Library 基础元数据/版本/许可/锁定接口。

## 2026-12-24 — PR #76/#77 合并、D:\360 真机软件验收（Krita 5.3.5 + Blender 5.3.1 + FFmpeg 9.1）与 V2 核心模块落地

- [x] 已将 PR #77（Windows 非 UTF-8 解码与 FFmpeg `-version` 修复）与 PR #76（V2-1735 统一生产任务引擎）合并并推送至 `main`（commit `1332e19`）；合并后本机 `PYTHONUTF8=1` 全量测试 **545 passed, 6 skipped, 0 warnings**。
- [x] 实机探测 `D:\360\`：发现并验收 **Krita 5.3.5**（`D:\360\Krita\bin\krita.exe`）、**Blender 5.3.1**（`D:\360\Blender\blender.exe`）与 **FFmpeg 9.1 / ffprobe 9.1**（`TEST_PASSED`，8 编码器可用）；未发现 OpenToonz（`NOT_FOUND`）。
- [x] 修复真实 Krita 5.3.5 暴露的 OpenRaster 图层顺序 bug：`studio/krita.py` `create_ora_template` 改为自顶向下写入 `Sketch → Ink → Color`，实测黄色 Ink 描边正确显示在不透明蓝色 Color 图层上方。
- [x] 新增 `studio/blender.py`（`blender-check` / `blender-inspect` 只读 `--disable-autoexec` / `blender-render` 工作副本无头渲染）并接入 `studio/cli.py`；真实 Blender 5.3.1 验收通过。
- [x] 落地 AI 视频禁用硬策略（V2-1648/1649）：`studio/video_policy.py` 接入 `config.py`、`providers.py` 与 `task_engine.py`，显式阻断 `text_to_video`/`image_to_video`/`sora`/`runway`/`kling`/`veo` 等。
- [x] 落地 V2 核心模块：`studio/asset_library.py`（V2-1736）、`studio/quality_pipeline.py`（V2-1737）、`studio/visual_style.py`（V2-1738）、`studio/review_model.py`（V2-1739）、`studio/voice_production.py`（V2-1740），均接入 CLI 并保留旧表兼容。
- [x] 完成 `V2-1741` 真实 **10.0s 混合动画样片端到端验收**：真实 Krita 5.3.5（Shot 1，120 帧）+ 真实 Blender 5.3.1（Shot 2，120 帧，第 1 帧与第 60 帧哈希不同）+ 10.0s 离线 WAV 登记 + 真实 FFmpeg 9.1 / ffprobe 9.1 输出 `640×360` 24fps H.264/AAC MP4（`duration=10.0s`、`nb_frames=240`、321,144 字节、SHA-256 `20e45b8b56f8a2a0085a7aff58e4154b0249da6636bde419fbb6fe951ebf41f9`）+ `project-preflight` + 导出 379 文件 + 备份 381 文件与空目录恢复 379/379 SHA-256 一致。
- [ ] 仍待用户环境完成：OpenToonz 安装与真实 `.tnz`/GUI 验收、真实人声/商业 TTS 与在线素材 Provider 接入、真实美术项目阈值校准；GitHub 网页端可手动关闭已合入的 PR #62/#76/#77。

### 合并与分支核查更新（2026-12-24）

- [x] 已将 eat/v2-krita-blender-video-policy（commit 8efe6a）快进合并并推送至 main（1332e19..b8efe6a）。合并前两项 GitHub Actions CI 均已通过：Python tests（run 51574128266）与 Build installable packages（run 51574128448）。
- [x] 全分支与 PR 核查完成：
  - 唯一 OPEN PR #62（eat/v1.0-ffmpeg-platform-acceptance）当前为 CONFLICTING / DIRTY，落后 main 92 个提交；其中 macOS 验收不在支持范围且任务已取消，核心代码改进（-frames:v 与 	ests/test_rendering_integration.py）此前已合入 main，建议直接关闭而非强制合并。
  - 其余历史分支（2/*、eat/*、eature/*、ix/*、docs/*）均落后 main 66–239 个提交，无可快进合并分支。
- [ ] 待办：在 GitHub 网页端手动关闭 PR #62（若已合入可一并确认关闭旧 PR/分支）；如后续需要 OpenToonz 真实 .tnz/GUI 验收，请安装至 D:\360\OpenToonz 后再执行测试；建议及时轮换本次对话中提供过的 GitHub Token。

### 第二十八章 Scene Composition Intelligence 核心切片落地（2026-12-24，分支 eat/v2-scene-composition-intelligence）

- [x] 新增 studio/scene_composition.py：实现 SceneContextSpec、PopulationPlan、EnvironmentLayout、CompositionOverride、SceneCompositionReport 数据契约与 SQLite 持久化。
- [x] 实现场景语义分析（EMPTY/QUIET/SPARSE/NORMAL/BUSY/CROWDED 密度等级与景别可见人数区间）、独处/深夜负向保护、传统 2D/2.5D/3D 群体策略（严禁 AI 视频生成）、角色克隆检测（含主角复制检测）、室内外环境模板（office/lobby/corridor/street/solo_office）、左右延展与跨机位锚点冲突检查，并接入 QualityPipeline.create_finding。
- [x] 新增 CLI 命令：scene-context-create、population-plan-create、environment-layout-create、composition-override-record、composition-audit，并在 Studio.initialize() 能力报告中登记 scene_composition_intelligence。
- [x] 新增 	ests/test_scene_composition.py（7 项测试，覆盖早高峰防简单化、独处负向测试、Override 例外、克隆检测、缺失层级/左右延展、锚点冲突与非法输入拒绝）；本机 py_compile 与无 pytest 冒烟断言通过，已推送分支触发 GitHub Actions 全矩阵 CI。
- [ ] V2-1776 至 V2-1781 多场景真实样片与美术人工验收仍待完成。

### 第二十七章 §27.5 #8 与第二十九–三十一章核心模块落地（2026-12-24，分支 eat/v2-ch29-31-storyboard-ecosystem）

- [x] 新增 studio/storyboard_animatic.py 与 	ests/test_storyboard_animatic.py（Storyboard/Animatic 最小多镜头闭环：面板排序、精确帧/秒时间码累加、缺图检测与 eady_for_ffmpeg_animatic 状态）。
- [x] 新增 studio/tool_skills.py 与 	ests/test_tool_skills.py（ToolCapabilityCatalog / ToolSkillManifest：12 款工具基线幂等播种并封顶 L2、L3/L4 基准工程与集成测试证据门禁、禁止降级、AI 视频禁用）。
- [x] 新增 studio/creative_direction.py 与 	ests/test_creative_direction.py（DEEP_CREATIVE 默认模式、3–5 差异化方向防重复、七大 Bible、反仓促交付门禁）。
- [x] 新增 studio/online_assets.py 与 	ests/test_online_assets.py（离线安全治理账本：发现 → 许可核验 → 付费/额度审批 → 隔离扫描 → 临时工程重开验证；强制 https:// 与禁用 AI 视频令牌）。
- [x] 已接入 studio/cli.py（storyboard-create、storyboard-panel-add、nimatic-cut-plan、	ool-catalog-seed、	ool-catalog-list、creative-brief-create、creative-gate-check、online-asset-register）与 studio/core.py 能力报告。
- [x] 本机 py_compile（10 文件）与真实 Studio 集成冒烟测试通过；已推送触发 GitHub Actions 全矩阵 CI。
- [ ] 仍待完成：真实外部软件（OpenToonz/Three.js/商业 TTS/在线素材 Provider）接入及长片/多场景人工美术验收。

### V2.0 真机端到端验收通过（2026-12-24，	ests/manual/acceptance_v2_pipeline.py）

- [x] Ch 30 Deep Creative Direction：3 差异化方向 + 七大 Bible + 反仓促门禁通过。
- [x] Ch 28 Scene Composition Intelligence：早高峰大堂缩减为 2 人被阻断并写入 QualityPipeline（1 条 finding），13 人差异化阵容通过，深夜独处 solo_office 负向对照通过。
- [x] Ch 27.5 #8 Storyboard/Animatic + 真实 D:\360\Krita\bin\ffmpeg.exe（自动探测 libopenh264 编码器）：渲染 5.0 秒多镜头动态分镜 nimatic_5s.mp4（3,535 bytes，SHA-256 3c50866603ad529a0a33f244f3f3eee9897a98b67c4e600b1d11a619bfa38b38）。
- [x] Ch 29 ToolCapabilityCatalog：12 款工具基线幂等播种，并使用上述真实渲染 SHA-256 证据将 fmpeg 晋升至 L3。
- [x] Ch 31 Online Asset Intelligence：完整治理流转至 TEMP_IMPORT_VERIFIED。
