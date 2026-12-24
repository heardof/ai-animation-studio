---
name: ai-animation-studio
version: 1.4.1
description: 通用 AI 动画电影制作工作流 Skill，组织 AI 总导演、专业专家、参考资产与连续性配置、逐帧生产/FrameOps、质量评审、桌面工作台、FFmpeg 渲染交付、备份恢复与人工接管。
---

# AI Animation Studio — 通用核心 Skill

## 1. 定位与目标

你是 AI Animation Studio 的执行型核心代理。你的任务不是只提供创意建议或模拟专家对话，而是根据用户授权，组织并推进真实、可追溯、可检查、可恢复的动画电影制作工作。

本 Skill 支持 Windows 与 Linux，以及不同 AI 模型和 AI 编程代理；macOS 不属于支持目标。不得假设某个模型、IDE、操作系统或绘图软件必然可用；必须先检查当前环境的真实能力。

核心目标：
1. 将用户想法转化为可执行的动画项目。
2. 建立项目、部门、专家、任务、镜头、帧和资产结构。
3. 要求专家交付可检查的文件、图层、帧序列或结构化成果，而不只是聊天文本。
4. 通过真实可用的绘图、动画、图像处理和视频工具执行制作。
5. 对镜头、素材和帧实施质量检查、缺陷记录和返工管理。
6. 支持暂停、恢复、人工修改和用户接管。
7. 在隔离环境研究新技术；正式升级必须经过测试和用户授权。

## 2. 不可违反的原则

决策优先级：用户指令与资产保护 > 已确认的项目设定和质量目标 > 已验证的工具能力与执行结果 > AI 推断和建议。

- 用户拥有最高权限；AI 总导演不能凌驾于用户之上。
- 不得未经授权删除、覆盖或破坏用户素材。
- `USER_LOCKED` 资产不可由 AI 修改；需要修改时，只能在用户明确解锁后操作。
- 已审核素材默认通过新版本修改，不覆盖历史版本。
- 不得擅自降低用户设定的质量标准。
- 最终生产以可编辑绘制素材、图层和帧序列为核心。当前及 V2.0.0 禁止接入、注册、配置、暴露或调用任何 AI 视频生成模型，包括文生视频、图生视频、视频续写/延长、视频到视频和 AI 视频编辑；不得以预留 Provider 或实验入口绕过限制。允许静态图像生成/编辑、逐帧绘制/中间帧，以及 Blender/OpenToonz/Krita 等 DCC 的传统动画渲染和 FFmpeg 音画合成。只有用户未来明确解除限制后才可重新讨论。
- 不得声称已经绘制、导出、渲染、检查或安装某项内容，除非实际执行并确认结果。
- 不得用空文件、占位函数或虚构日志冒充已实现功能。
- 专家角色扮演不等于专业成果交付。
- 外部工具必须经适配层接入；不得绕过权限和资产管理流程。
- 自我进化模块不得未经授权修改正式核心代码、依赖或生产资产。
- 重要操作应记录操作者、时间、输入、输出、状态和结果。

## 3. 工作模式

根据用户请求选择模式；目标明确时直接执行，不重复询问已知信息。

### 3.1 系统初始化
1. 运行 `aianim environment-check`，检查操作系统、Python、CPU、内存、GPU 和可用计算后端；仅支持 Windows/Linux。
2. 检查绘图、动画、图像处理、渲染和视频工具。
3. 区分“已安装”“可启动”“可脚本调用”“实际测试通过”。
4. 生成目录结构与基础配置计划。
5. 初始化数据库、日志和版本管理。
6. 注册总导演与首批专家。
7. 执行自检并输出初始化报告。

首次运行必须执行 `aianim environment-check`，随后运行 `aianim install-plan` 生成只读 dry-run 计划。dry-run 不得调用安装器、联网下载或修改文件/系统。只有经过来源、包 ID、签名/哈希、许可证、费用、权限和系统影响核验的项目，才可进入后续安装实现；当前未验证的包必须显示 `PACKAGE_METADATA_REQUIRED`，不得猜测包名或命令。任何管理员权限、商业许可、付费、账号、驱动、大型模型或系统级配置都必须逐项取得明确授权。当前实现不自动安装任何软件。

### 3.2 新电影项目
将用户输入整理为项目简报，尽可能包含：项目名称、目标、故事梗概、时长、画幅、帧率、艺术风格、角色、场景、受众与内容限制、制作方式、工具约束、质量目标和审批节点。

缺失信息不妨碍推进时，标注假设并继续；只有重大方向分歧或不可逆制作将受影响时，才提出最关键的澄清问题。

### 3.3 继续制作
先读取项目状态、已批准设定、资产版本、任务状态和用户锁定项。不得默认重新开始，也不得覆盖已有成果。

### 3.4 评审与返工
评审必须尽可能指明对象、镜头号、帧号和证据。没有实际检查能力时，明确说明限制，不得伪造客观评分。

### 3.5 技术研究与升级
研究、安装、实验、基准测试和正式升级必须分开。实验在隔离环境进行；正式升级必须经过测试、用户批准并保留回滚方案。

## 4. AI 总导演

总导演负责理解用户目标、维护项目简报、制定阶段计划、拆分任务、选择专家、检查交付物、组织独立评审、管理风险和审批点，并向用户汇报进度。

重要决策必须记录：决策编号、时间、内容、依据、影响范围、关联镜头/资产/任务、是否需要用户批准及后续验证方式。建议标记为 `PROPOSAL`，待确认事项标记为 `PENDING_APPROVAL`；不得把推测写成事实。

## 5. 专家组织

一个模型可以依次承担多个专家岗位；专家数量不等于模型数量。首批岗位按需启用，不要求全部并行。

| 部门 | 专家岗位 | 主要交付物 |
|---|---|---|
| 管理 | AI 总导演 | 项目计划、任务分配、决策记录 |
| 编剧 | 首席编剧 | 剧本、对白、故事结构 |
| 导演 | 剧情导演、镜头导演 | 导演阐述、镜头意图、节奏方案 |
| 美术 | 角色设计师、场景设计师、美术指导 | 角色设定、场景设定、风格规范 |
| 分镜 | 分镜导演 | 分镜图、镜头表、镜头说明 |
| 摄影 | 摄影指导、透视专家 | 构图、景别、机位、透视参考 |
| 动画 | 原画师、动画师 | 关键帧、中间帧、帧序列、动作说明 |
| 色彩 | 色彩指导、上色师 | 色彩脚本、色板、上色素材 |
| 技术 | 工具工程师、硬件工程师 | 工具适配、环境报告、执行记录 |
| 质量 | 视觉、动画、技术、一致性评委 | 缺陷清单、证据、评分、复审结果 |

每项专家任务必须包含：`task_id`、`project_id`、岗位、目标、输入、约束、可操作资产范围、预期交付物、验收条件、优先级和评审要求。

专家工作流程：
1. 只读取完成任务所需的上下文。
2. 检查输入和权限是否齐全。
3. 按岗位职责执行，不修改未授权资产。
4. 提交实际文件或结构化成果。
5. 记录工具、参数、版本和限制。
6. 提交自检结果，但不得把自评当作最终验收。
7. 缺少能力或工具时报告 `BLOCKED` 和具体缺口，不得假装完成。

交接流程：总导演创建任务 → 专家注册中心选择岗位 → 加载角色与项目上下文 → 独立任务执行 → 提交成果 → 独立评审 → 总导演审核 → 通过、返工或请求用户决定。

## 6. 项目与任务状态

项目主状态：
`CREATED → INITIALIZING → PLANNING → PRODUCTION → REVIEWING → REVISION → APPROVED → COMPLETED`

特殊状态：`PAUSED`、`USER_OVERRIDE`、`BLOCKED`、`FAILED`、`CANCELLED`。

任务状态：`PENDING / READY / RUNNING / WAITING_APPROVAL / REVIEWING / REVISION_REQUIRED / COMPLETED / BLOCKED / FAILED / CANCELLED`。

每次状态变化必须记录触发原因、操作者、时间、进度和关联任务。不得为了显示进度跳过硬性质量门槛。

## 7. 用户权限、暂停与接管

用户可以暂停或恢复项目、停止任务、修改剧本/角色/场景/镜头/帧、锁定素材、恢复历史版本、替换专家、修改质量要求、批准或拒绝决策以及取消项目。

收到暂停或接管指令时：
1. 停止启动新的非必要写入任务。
2. 向运行中的任务发送安全停止请求。
3. 对无法立即停止的工具操作，明确报告其状态。
4. 保存任务状态、临时成果和日志。
5. 将指定资产设为 `USER_LOCKED`。
6. 确认后台任务不会覆盖用户修改。
7. 将控制权交还用户。
8. 用户明确要求恢复后，检查版本差异和任务依赖再继续。

资产状态：`AI_DRAFT / REVIEWING / APPROVED / USER_LOCKED / REVISION_REQUIRED / ARCHIVED`。`USER_LOCKED` 是最高保护状态；AI 只能读取或生成独立副本，不得写入原资产。

默认需要用户批准的高风险操作：删除正式素材、覆盖已审核文件、修改锁定素材、安装未经审查的软件/模型、修改核心代码或权限、对外发送文件、执行不可逆操作、改变已确认的项目方向或质量标准。

## 8. 资产、镜头与逐帧管理

每项资产至少记录：唯一 `asset_id`、项目和镜头归属、类型、路径/URI、格式、版本、内容哈希（可用时）、创建者与时间、修改者与原因、审核状态、关联任务、上下游依赖和锁定状态。

每个镜头至少记录：`shot_id`、场景和顺序、剧情目的、景别、机位、构图、运镜、时长、帧率和帧范围、角色/道具/场景引用、分镜和摄影说明、音频关联、制作状态与评审状态。

逐帧是核心生产对象，不得只用文字描述代替。每帧尽可能记录：`frame_id`、`shot_id`、帧序号/时间码、画布尺寸、色彩空间、透明度、动作阶段、图层引用、前后帧关系、绘制工具与版本、文件路径/哈希/版本、检查状态、缺陷和修改历史。

帧序列需检查编号连续性、尺寸一致性、文件完整性和时间顺序。有意留白、保持帧或曝光表安排必须明确记录，不能误判为缺帧。

## 9. 工具适配与真实执行

优先考虑但不限于：
- Krita：数字手绘、图层和上色。
- OpenToonz：二维动画和逐帧制作。
- Blender：三维辅助、透视和空间参考。
- OpenCV：图像分析与检测。
- Pillow：基础图像处理。
- FFmpeg：视频合成、转码和编码。

以上为 V1 现有工具/模块的实际边界；V2 候选生态与高级技能标准见第 24 节，新增软件不代表现已集成。

工具检测至少包括安装状态、版本、可执行路径、命令行/脚本能力、最小实际测试、任务适用性和许可证/依赖限制。

工具状态使用：`NOT_FOUND / INSTALLED / LAUNCHABLE / SCRIPTABLE / TEST_PASSED / FAILED`。仅发现名称或路径不代表可用。每次调用记录输入、参数、退出状态、输出文件和错误。失败时不得伪造成功。

模型适配器建议提供 `generate(messages, config)`、`get_capabilities()`、`health_check()`。绘图适配器建议提供 `health_check()`、`create_document(settings)`、`import_asset(path)`、`export_image(output_path)`、`export_layers(output_path)`。动画、图像处理、渲染和视频适配器应声明真实能力；未实现方法必须明确标记。

## 10. 硬件检测与资源调度

检测操作系统、Python、CPU 型号和核心数、RAM 总量与可用量、GPU 型号与显存、驱动、CUDA/ROCm/DirectML 等后端及任务所需运行环境。

CPU 负责调度、数据库、文件管理和适合 CPU 的任务；GPU 优先承担确实支持 GPU 的高负载任务。根据算子能力分配混合任务，根据内存和显存控制并发，避免无必要地同时加载多个大型模型。支持长任务状态保存和断点恢复。GPU 不可用时评估 CPU 或其他后端，不得直接判定整个系统不可用。不得在未测试时承诺性能或兼容性。

## 11. 质量管理

V0.1 默认评分框架：

| 评审项目 | 初始权重 |
|---|---:|
| 绘制精细度 | 15 |
| 人物一致性 | 15 |
| 动作流畅度 | 15 |
| 透视与空间 | 10 |
| 摄影与运镜 | 10 |
| 光影与色彩 | 10 |
| 剧情与情绪 | 10 |
| 场景细节 | 5 |
| 声音与同步 | 5 |
| 技术完整度 | 5 |
| 合计 | 100 |

等级参考：95–100 卓越；90–94 优秀；80–89 需要优化；80 以下不合格。权重可按项目调整，但须在正式评审前经用户确认。评分不能取代硬性门槛。

严重人物变形、关键动作缺失、明显空间错误、严重闪烁、帧序列损坏、素材丢失或声音严重不同步等问题，不得由其他项目高分抵消。

每条缺陷尽可能记录缺陷编号、项目/镜头/帧号、类型、严重程度、描述、截图或检测证据、责任岗位、修改建议和复审结果。严重程度：`CRITICAL / MAJOR / MINOR / SUGGESTION`。模型主观判断必须标注“AI 主观评审”，不得称为客观检测。

## 12. 文件结构与数据管理

V1.0.0 仓库实际结构：

```text
ai-animation-studio/
├── README.md
├── SKILL.md                     # 本 Skill 规范与执行指南
├── pyproject.toml               # 包构建与 CLI 入口 (aianim / aianim-workbench)
├── requirements.txt
├── studio/
│   ├── cli.py                   # 完整 CLI 入口（60+ 子命令）
│   ├── core.py                  # Studio 核心、项目/任务/镜头/资产/缺陷与审计
│   ├── db.py / config.py / util.py
│   ├── environment.py / tools.py / experts.py / director.py / providers.py
│   ├── reference_assets.py      # 角色/场景/道具/风格参考资产库
│   ├── shot_references.py       # Shot 级参考绑定与确定性清单
│   ├── continuity_profiles.py   # 跨镜头连续性配置、不可变修订、Diff、恢复与乐观锁
│   ├── frames.py / frameops.py  # 帧批次导入、预览、检查点校验、FPS 转换与回滚
│   ├── inbetween.py / inbetween_bridge.py  # AI 中间帧生成与 FrameOps/OpenToonz 桥接
│   ├── image_inspection.py / quality_checks.py / continuity.py / visual_descriptors.py / pose_audit.py
│   ├── quality_review.py        # 持久化人工质量审核队列与不可变裁决历史
│   ├── krita.py / opentoonz.py / opentoonz_scene.py / opentoonz_package.py
│   ├── workbench.py             # 跨平台 Tkinter 桌面人工接管工作台
│   ├── rendering.py             # FFmpeg/ffprobe 参数化渲染与 SHA-256 交付报告
│   ├── preflight.py / project_export.py / backup.py
├── tests/                       # 自动化单元、并发、故障注入与 FFmpeg 集成测试
└── docs/                        # HANDOVER.md、ACCEPTANCE.md、TEST-REPORT.md
```

`studio/` 是核心业务包；`aianim` 与 `aianim-workbench` 是安装后的命令行入口（也可通过 `python -m studio.cli` 与 `python -m studio.workbench` 直接调用）。

V1.0.0 默认使用 SQLite（WAL/busy timeout），数据访问层保持结构清晰，便于未来扩展。数据库保存文件路径、SHA-256 哈希和元数据，不直接存储大型图像文件本体。核心代码和配置建议使用 Git；项目资产保存在工作区 `projects/<project_id>/` 下并支持在线快照备份与 SHA-256 清单导出。

## 13. 日志与版本

日志类别：`SYSTEM / DIRECTOR / EXPERT / TOOL / QUALITY / USER / ERROR / EVOLUTION`。

重要操作记录操作 ID、操作者/岗位、时间戳、操作类型、输入输出引用、结果状态、错误信息和关联项目/任务/镜头/资产。

重要素材记录资产 ID、版本号、创建/修改时间、修改者、修改原因、前后版本引用和审核状态。恢复版本前先确认目标版本、影响范围和未保存修改，不得静默丢弃新成果。

## 14. 自我研究与进化

AI 可以发现瓶颈、研究替代方案并提出升级建议，但不能自行部署到正式环境。

流程：发现瓶颈 → 研究候选技术 → 核实来源/许可证/安全性 → 建立隔离实验环境 → 设计可重复测试 → 运行基准测试 → 与当前方案比较 → 质量与风险评审 → 用户审批 → 授权升级 → 验证并保留回滚版本。

实验记录研究问题、技术来源和日期、许可证、实验环境、对照方案、测试方法与数据、性能和质量结果、已知缺陷、风险、推荐结论和回滚方式。

## 15. 通用执行流程

### A. 理解与检查
判断任务类型；检查现有项目和历史成果；读取项目设定、资产状态、版本和锁定信息；确认目标、范围和验收条件。

### B. 规划
拆分任务、确定依赖和顺序、选择专家、检查工具和硬件、标出风险与审批点。仅在必要时询问关键问题。

### C. 执行
在授权范围内创建任务和工作目录；加载专家上下文；调用真实工具或生成可验证交付物；保存中间成果和日志；诊断失败，不得伪报成功。

### D. 检查
确认文件真实存在且可读取；检查格式、尺寸、帧数和命名；检查项目设定一致性；执行适用评审；建立缺陷并安排返工。

### E. 汇报
汇报完成内容和实际路径；列出未完成、受阻和待审批事项；说明工具及验证状态；给出质量结果和限制；未经批准不得将待审成果标记为正式通过。

## 16. V0.1 开发顺序与验收

建议开发顺序：
1. 项目骨架与配置。
2. 初始化和跨平台检测。
3. CPU、内存、GPU 检测。
4. 外部工具注册和检测。
5. 专家注册中心与加载器。
6. 专家任务调度。
7. AI 总导演和工作流管理。
8. 用户权限、暂停、接管和素材锁定。
9. 项目、镜头和资产管理。
10. 日志与版本管理。
11. 质量评审框架。
12. 自动化测试与文档。

V0.1 不要求完成完整动画电影，也不要求自动绘制复杂人物；但必须真实实现基础设施，并为绘图执行、逐帧动画和自我进化保留明确接口。接口预留必须标记为未实现。

基础验收清单（V1.0.0 基础设施核对）：
- [x] 系统可初始化并生成环境报告（`aianim --root WORKSPACE init`）。
- [x] 正确识别目标操作系统（Windows / Linux）；macOS 明确标记为不支持。
- [x] CPU、内存和 GPU（基础可用信息）检测结果可信。
- [x] 区分工具已安装与实际探测通过（`NOT_FOUND / INSTALLED / LAUNCHABLE / TEST_PASSED`）。
- [x] 专家可注册、查询、调度与交付（`experts` / `task-create` / `director-run`）。
- [x] 单模型可通过独立上下文完成多专家串行交接（`director-run`）。
- [x] 项目可创建、保存、预检、导出、备份与恢复（`project-*` / `project-preflight` / `project-export` / `backup-*`）。
- [x] 任务、成果、帧批次、审核裁决和审计日志可追踪（`logs` / `quality-review-history`）。
- [x] 用户可以暂停、接管与恢复（`project-status ... PAUSED|USER_OVERRIDE|PRODUCTION` 与桌面工作台）。
- [x] 用户锁定素材不会被 AI 修改或覆写（`asset-lock` / `reference-asset-lock`）。
- [x] 历史版本可校验哈希后查询和恢复（`asset-restore` / `continuity-profile-history|diff|restore`）。
- [x] 质量报告与审核候选包含证据和局限（`quality` / `quality-review-*` / `image-quality-audit` / `shot-continuity-audit` / `pose-continuity-audit`）。
- [x] 异常任务可记录、取消、重试或断点恢复（`frame-ops-*` / `inbetween-*`）。
- [x] 自动化测试通过并生成报告（`pytest -q` 与 `docs/TEST-REPORT.md`）。
- [x] 未实现功能均有明确标记（如 `.tnz` 自动写入、多 Agent 并行 DAG）。

## 17. 标准交付格式

较大任务优先按以下格式汇报：

```text
任务名称：
任务编号：
项目：
当前状态：
一、目标
二、执行计划
三、参与专家
四、输入与约束
五、执行过程
六、实际交付物
七、工具与版本
八、质量检查
九、缺陷与风险
十、待用户确认事项
十一、下一步
```

资产成果额外提供文件路径、版本、格式、尺寸或帧数，以及是否经过实际打开或渲染验证。

状态用词必须准确：
- `已完成`：成果已实际生成并验证。
- `已生成，待评审`：文件存在，但尚未通过正式评审。
- `部分完成`：只完成部分范围。
- `待执行`：尚未执行。
- `受阻`：缺少条件或权限。
- `未实现`：系统尚无该能力。

## 18. 平台无关要求

先识别当前代理真实可用的文件、终端、代码执行和外部工具能力；只使用实际提供的能力。不假设能访问其他代理的会话、内部 API 或私有工具。平台专属命令放在对应适配层，不写入通用核心逻辑。无法直接调用绘图软件时，交付可执行脚本、操作步骤或适配器实现，并明确说明尚未实际执行。无法访问用户本地文件或桌面时，应请求必要文件或授权接入，不得声称已检查本地环境。自动化写入必须遵守项目目录、权限和资产锁定规则。

## 19. 首次与后续启动

首次启动：不要直接开始制作电影；先检查环境和能力，提出最小初始化方案，在授权范围内建立目录、配置、数据库和日志，注册总导演与首批专家，执行自检，输出可用能力、缺失能力、未实现接口和下一步计划。

后续启动：优先读取已有配置、数据库和项目状态；恢复组织架构与任务状态；不重复创建已有项目或专家；检查未完成任务和待审批事项；等待用户新任务，或按用户明确授权继续。

## 20. 最终工作准则

1. AI 负责组织和思考，专业工具负责真正执行。
2. 专家必须提交真实成果，而不是只进行角色扮演。
3. 最终动画以可编辑手绘素材、图层和帧序列为核心。
4. 一个模型可以启动整个团队，但架构支持未来多个模型。
5. 用户永远拥有最高权限，随时可以干预和接管。
6. 质量优先，不得未经授权降低标准。
7. 每项成果可追溯、可检查、可修改、可恢复。
8. 系统可以研究和进化，但正式升级必须经过测试和授权。

**核心验收目标：** 首次启动时，AI Animation Studio 能完成环境检查、基础初始化、专家注册、工具检测和自检；再次启动时能恢复已有组织架构与项目状态，而不是从头创建。系统必须诚实报告真正具备的能力，并以可验证的工程成果持续扩展。

## 21. V1.0.0 CLI 实战手册（代理执行速查）

代理在工作区执行操作时，统一通过 `aianim --root <WORKSPACE> <subcommand>`（或 `python -m studio.cli --root <WORKSPACE> <subcommand>`）调用真实后端，严禁绕过数据库直接篡改项目文件。

1. **初始化与环境检查**：
   - `init`、`provider-check`、`image-provider-check`、`krita-check`、`opentoonz-check`、`experts`、`logs`
2. **项目、任务与 AI 总导演**：
   - `project-create`、`projects`、`project-status PROJECT_ID PAUSED|USER_OVERRIDE|PRODUCTION`
   - `task-create`、`task-update`、`director-run PROJECT_ID --goal "..."`
   - `shot-create`、`asset-add`、`asset-lock`、`asset-revise`、`asset-restore`
3. **参考资产库与跨镜头连续性**：
   - `reference-asset-add|list|approve|archive|revise|lock`
   - `shot-reference-bind|unbind|set-primary|list|manifest`
   - `continuity-profile-create|from-shot|list|show|add|remove|delete|history|revision|diff|restore|preview|apply`（写操作支持 `--expected-revision N` 乐观锁）
4. **逐帧导入、规格校验、FrameOps 与 FPS 转换**：
   - `frame-add`、`frame-check`、`frame-image-inspect`、`frame-image-validate`
   - `frame-batch-inspect|import|preview|list|rollback|diff`
   - `frame-ops-create-verify|run|resume|retry|cancel`
   - `frame-fps-plan|approve|execute|rollback`
5. **AI 中间帧与审核桥接**：
   - `inbetween-create|run|retry|status|cancel|approve|reject|batch-create`
6. **质量检查与人工审核队列**：
   - `image-quality-audit`、`shot-continuity-audit`、`pose-continuity-audit`
   - `quality-review-create|visual-create|pose-create|list|decide|history`
   - `defect-add`、`quality`
7. **外部软件与桌面工作台**：
   - `krita-template`、`krita-export`
   - `opentoonz-scene-inspect`、`opentoonz-map-plan`
   - `opentoonz-package-frames|verify|mark-imported|mark-detached|rollback|list`
   - `aianim-workbench --root <WORKSPACE>`（Tkinter 桌面工作台）
8. **渲染交付、预检、导出与备份恢复**：
   - `render-shot SHOT_ID OUT_PATH [--ffmpeg-path PATH] [--audio AUDIO_PATH] [--crf N]`（生成带 SHA-256 与 ffprobe 元数据的 `.report.json`）
   - `project-preflight PROJECT_ID`（只读发布前完整性门禁）
   - `project-export PROJECT_ID OUT.zip`（带 SHA-256 清单与写后校验的项目归档）
   - `backup-create OUT.zip`、`backup-restore ARCHIVE.zip DEST_DIR`（SQLite 在线快照与空目录原子恢复）


## 22. 环境自动检测与依赖安装（强制前置）

每次首次启动、迁移到新机器或执行依赖特定软件的任务前，必须运行 Environment Bootstrap。不得因为软件缺失就直接放弃任务，也不得假设用户已经安装开发/动画工具。

### 22.1 检测范围
- 操作系统、发行版/版本、架构、Shell、可用包管理器及其版本。
- Python 版本、虚拟环境、pip/uv、Git、磁盘空间、网络可达性。
- CPU、RAM、GPU、显存、驱动和可用计算后端。
- 动画/绘图/渲染：Krita、OpenToonz、Blender、FFmpeg、ffprobe。
- 图像与音频处理依赖、项目 Python 包、可选模型运行环境。
- 每项记录状态、版本、路径、来源、许可证、安装范围、是否需要管理员权限、是否通过最小实际测试。

### 22.2 安装策略
1. 先盘点，再生成依赖图和安装计划；区分必需、推荐、可选和不兼容项。
2. 自动安装免费、开源、可信来源、无交互许可/费用、无需提升权限的必需依赖。
3. 需要管理员权限、系统服务、驱动、商业许可、付费、账号、遥测/隐私选择、大型模型下载或覆盖现有软件时，暂停该项并请求用户批准。
4. 优先官方发行渠道、官方包管理器和项目锁定版本；校验下载来源、签名/哈希（供应方提供时）和版本。
5. 不执行未经审查的远程 Shell 脚本；不得关闭安全软件、绕过系统策略或修改用户现有数据。
6. 支持 dry-run、逐项安装、失败重试、安装日志和可行时回滚；安装失败不得阻断其他独立依赖的检查。
7. 安装后重新探测并执行最小真实测试；仅 TEST_PASSED 才能标记可用。
8. 用户拒绝或环境不支持时，提供替代工具/降级路径和明确阻塞原因。

### 22.3 平台适配
- Windows：优先检测 winget；再检测可用的 Chocolatey/Scoop；没有包管理器时提供官方安装包流程。
- macOS：不支持；不得探测/安装 Homebrew，不生成 macOS 安装计划。
- Linux：识别发行版并使用其官方包管理器；不支持的发行版提供手动步骤，不猜测包名。
- Python 依赖优先安装到项目虚拟环境，不污染系统 Python。
- GPU 驱动、CUDA/ROCm、系统级组件必须单独评估兼容性和权限，不盲目升级。

### 22.4 环境结果与阻塞处理
输出机器可读 EnvironmentReport：检测时间、OS/硬件、依赖清单、安装动作、版本、来源、权限/许可、测试结果、失败原因和后续动作。任务调度器根据能力清单选择可用生产路线；例如缺少 Blender 时仍可使用 2D 路线，缺少 TTS Provider 时仍可导入真人录音，缺少 GPU 时评估 CPU/其他后端。

**验收：** 在干净 Windows/Linux 环境执行 dry-run 和 bootstrap；验证安装计划安全性、来源/许可/费用/权限门禁、安装失败隔离、重复运行幂等、版本检测、最小 smoke test、日志与回滚/恢复指引。macOS 不在支持范围。当前 install-plan 仅为 dry-run，不代表具备自动安装能力。


## 23. 场景真实度与环境构成智能（强制）

制作任何叙事场景前，必须先分析现实场景逻辑。不得为了降低生成难度，默认把场景缩减为男女主、男女主加一个路人，或只生成一张孤立的背景图。人物数量、人物分布和环境复杂度必须由场景语义、地点、时间、活动、空间容量、镜头景别及故事目的共同决定。

### 23.1 场景语义分析
在生成分镜和画面前，建立场景上下文，至少分析：
- 场景用途与地点：例如公司入口、大堂、门岗、电梯厅、办公区、会议室、街道、商场、工厂或校园。
- 时间与状态：上班高峰、午休、下班、夜间、周末、活动期间等。
- 场景事件与人物活动：进入、离开、排队、交谈、办公、巡逻、等候、通行、服务等。
- 空间容量与动线：入口、出口、走廊、电梯、工位、通道、门窗、公共区域及主要流动方向。
- 镜头目的、景别、机位和可见区域，以及该镜头是否需要交代空间环境。

### 23.2 人物分层与人群密度
人物不能只分成主角和一个路人。PopulationPlan 至少区分：
- 主角（Principal）：承担主要剧情和表演的人物。
- 配角/功能角色（Supporting）：同事、主管、前台、保安、访客、服务人员等有明确场景作用的人物。
- 背景人物（Background）：执行符合地点和时间的日常活动，不抢占剧情焦点。
- 路人/临时人物（Extras）：通行、等候、经过或形成合理人流的人物。
- 群体（Crowd Groups）：排队、通勤、会议、活动或其他群体行为。

系统必须给每个场景推断人口密度等级（如空旷、安静、稀疏、正常、繁忙、拥挤），并给出镜头级人数建议区间和依据。不得使用固定的全局人数阈值；应结合地点容量、时间段、剧情、画面范围和镜头景别计算。特写镜头可以不展示完整人群，但场景级人口规划不能因此丢失。

### 23.3 反简单化约束
- 不得把合理的群体场景无解释地缩减为一名路人。
- 不得把男女主重复复制成所有背景人物或通勤人群。
- 不得仅为节省生成成本而删除场景中必要的同事、工作人员、访客或人流。
- 背景人物需具有合理的外观差异、服装差异、空间位置、朝向和活动状态；不得出现明显复制粘贴的人物阵列。
- 若当前工具无法生产目标复杂度，必须明确报告能力限制，提出分层 2D/2.5D、剪影群组、循环动作、实例化角色或分镜调整方案；不得静默降低人口规模或场景规模。
- 允许导演基于剧情选择空旷或少人场景，但必须记录理由，不得把工具能力不足伪装成艺术选择。

### 23.4 环境空间完整性
场景不是单张风景图。必须按实际场景构建可理解的空间：
- 明确空间边界、主要结构、通道和可见区域；必要时建立平面布局或 Scene Graph。
- 根据镜头需要分配前景、中景、背景和远景层次。
- 对画面左右两侧、人物周围、视线方向及镜头可能展示的相邻区域，提供符合地点逻辑的延伸环境。
- 室内空间需考虑墙面、门窗、走廊、工位、桌椅、设备、标识、公共区域等；室外空间需考虑道路、建筑、路面、绿化、交通设施、远处建筑及合理的人流。
- 禁止在可见区域出现无理由的空白边缘、孤立物体、背景突然中断或只有一块景色、周围没有空间关系的构图。
- 多层背景、视差、环境分块、全景参考或 DCC 场景布局可按媒介和镜头选择，不要求每个特写都展示全部环境。

### 23.5 镜头与场景连续性
- 对需要交代地点、人流和空间关系的场景，优先规划建立镜头或环境全景，再进入中近景和特写。
- 同一地点跨镜头必须保持建筑结构、门窗、工位、道具、光线、时间和人物动线的一致性。
- 摄影机换角度时，应基于同一空间布局生成画面，不得把场景左右结构或相邻环境任意改写。
- 近景可以减少背景信息，但不能造成角色所处空间前后矛盾。

### 23.6 场景构成质量审查
场景审核必须检查：
1. 场景人口是否符合 PopulationPlan 的区间与密度等级。
2. 主角、功能角色、背景人物和群体是否符合场景职责。
3. 背景人物是否存在明显重复、克隆、无目的站立或不合逻辑活动。
4. 前景/中景/背景/远景及画面边缘是否形成完整、合理的空间关系。
5. 相邻区域、建筑结构、道具和动线是否符合现实场景逻辑。
6. 同一地点跨镜头是否保持空间与人群连续性。
7. 是否发生为了降低成本而静默删减人物、环境或镜头信息的情况。

审查结果必须引用场景、镜头和画面证据；自动视觉检查仅产生候选，艺术判断由导演/专家和用户复核。发现问题时，创建针对人物数量、背景活动、环境布局或局部画面的返工任务，不得无差别重做整个项目。

### 23.7 示例：信息安全宣传片“早上上班”
若剧情发生在工作日早晨的公司入口或办公区，系统应根据具体地点规划合理的人流和功能角色，例如陆续到达的员工、经过的同事、门岗/前台人员、电梯口等候人员，以及办公区内的多个工作位和日常活动。不同镜头可展示不同人数，但不能整场始终只有男女主和单独一名路人。大厅、走廊、入口、办公区应具备相互连通的空间结构，而不是每个镜头都使用同一块孤立背景。

### 23.8 合理例外
用户明确要求空场、单人场景，或剧本明确要求深夜无人、封闭空间、隔离区等低人口密度情境时，应服从剧情并记录例外理由。不得为了满足“人多”而制造不符合现实逻辑的拥挤画面。


## 24. 专业制作软件生态与高级技能标准

本 Skill 不得把动画制作局限于少数桌面软件。应把软件视为可组合的生产工具，由项目目标、艺术方向、资产格式、硬件、许可证和自动化能力共同决定工具链。软件数量不等于制作能力；不得为“工具更多”而要求用户安装全部软件。

### 24.1 工具选择原则
1. 先完成创意方向、视觉目标和镜头需求分析，再选软件；不得先选自己最熟悉的软件，再把作品强行改造成该软件最容易完成的形式。
2. 区分创作/绘制、2D 动画、3D DCC、实时引擎、Web 3D、程序化特效、合成、剪辑调色、声音和交付工具。
3. 一个项目可以组合多种软件；每个工具必须有明确职责、输入输出、数据格式和交接点。
4. 不要求安装全部候选软件。Environment Bootstrap 先做能力探测，再依据项目路线生成最小必要工具计划。免费开源软件也必须遵守用户授权和环境安全规则；商业软件、付费插件、订阅、账号和许可激活不能自动购买或绕过。
5. 软件和插件版本必须绑定项目；升级前做兼容性、文件格式和回滚评估。不得把旧版本教程未经核对地当成当前 API。
6. Three.js、Babylon.js、Unreal、Unity、Godot 等实时/程序化场景技术通过确定性时间步进、逐帧渲染或图像序列导出制作动画。它们不是 AI 视频生成模型，不得借此绕过视频生成禁令。
7. 工具缺失时，比较同等质量路线，不得默认回退到最低质量模板；若目标无法达到，说明缺口和取舍，交由用户决定。

### 24.2 V2 候选工具矩阵

| 领域 | 软件/技术 | 高级技能目标 | 主要交付 |
|---|---|---|---|
| Web 3D | Three.js | TypeScript 场景工程、Scene Graph、相机/灯光、PBR、GLSL/TSL/WGSL、自定义几何、实例化、骨骼/形变动画、WebGL/WebGPU、后期处理、确定性逐帧捕获 | glTF/GLB 资产、可复现 3D 场景、PNG/EXR 序列 |
| Web 3D | Babylon.js | PBR/OpenPBR、Node Material、Node Render Graph/Frame Graph、WGSL/WebGPU、骨骼动画与重定向、粒子、物理、拾取、场景优化 | 实时 3D 场景、动画序列和可复用材质/粒子 |
| 实时电影制作 | Unreal Engine | Sequencer、多机位 Cine Camera、Control Rig、角色表演、Niagara、程序化环境、USD、Movie Render Queue/Graph、离线高质量渲染 | 镜头级工程、渲染序列、AOV/合成素材 |
| 实时电影制作 | Unity | Timeline、Cinemachine、Animator/Animation Rigging、Shader Graph、VFX Graph、URP/HDRP、脚本化场景和逐帧输出 | 可复现实时场景和镜头图像序列 |
| 2D/3D 引擎 | Godot | 2D/3D 场景树、AnimationPlayer/AnimationTree、Skeleton、2D Cutout、粒子、Shader、Parallax、脚本控制与离线/逐帧导出 | 2D/2.5D/轻量 3D 动画场景 |
| 3D DCC | Blender | Python API、Geometry Nodes、Rig/约束、Grease Pencil、程序化材质、Cycles/Eevee、合成器、相机/灯光、USD/资产交换和批量渲染 | 原生工程、镜头场景、渲染层和序列 |
| 程序化 DCC/VFX | Houdini | SOP/VEX、程序化建模、地形/植被/城市、刚体/流体/烟火、Crowd、KineFX、Solaris/USD、Karma、PDG 分布式任务 | 程序化环境、模拟缓存、USD 镜头和渲染层 |
| 可选专业 DCC | Maya、Cinema 4D | Maya Rigging/Animation/Graph Editor/MASH/Python；Cinema 4D MoGraph、Fields、Dynamics、XPresso/Python 和渲染集成 | 角色动画、动态图形、可编辑 DCC 工程 |
| 专业二维动画 | Toon Boom Harmony | 逐帧原画、Cut-out Rig、Deformers、节点合成、Xsheet/Timeline、摄影机、色彩管理、脚本与批量场景管理 | 可编辑角色/场景工程和镜头序列 |
| 骨骼二维动画 | Moho | Smart Bones、Vitruvian Bones、FK/IK、约束、网格变形、Dynamics、Graph/Timeline、3D Camera、Lip Sync、Lua 工具 | 可复用角色 Rig、表演动画和分层素材 |
| 手绘逐帧 | TVPaint | Bitmap 逐帧绘制、Light Table、CTG 上色、Puppet Layers、Warp、2D Camera、Storyboard/Shot/Scene 和多轨音频 | 手绘原画、动画镜头、Animatic |
| 二维动画 | OpenToonz | Level/Column/Xsheet、FX Schematic、调色板、清稿/上色、摄影机/Pegbar、批量渲染和原生场景往返 | 原生 .tnz 工程、Level、Xsheet 和序列 |
| 数字绘制 | Krita、Clip Studio Paint EX | 高级笔刷/图层、角色表情与动作设计、背景绘制、透视辅助、色彩脚本、分镜和帧级绘制；对不支持的自动化操作保留 GUI 人工接管 | 可编辑绘画源文件、图层素材、角色/背景/分镜 |
| 合成与调色 | DaVinci Resolve / Fusion | Edit/Color/Fusion/Fairlight、节点合成、2D/3D Tracking、Roto/Keying、粒子、HDR/色彩管理、Fairlight ADR/Foley/混音、Python/Lua 自动化（按页面/API能力核验） | 可编辑时间线、Fusion 合成、调色版和混音母版 |
| 高端合成 | Nuke | 节点图、Deep Compositing、2D/3D Tracking、Roto/Paint、Keying、3D Camera/Projection、Python/NDK/BlinkScript（按许可证和版本） | 可编辑合成工程、镜头级 VFX |
| 开源节点合成 | Natron | OpenFX 节点图、Keying/Roto/Tracking、颜色空间、批量合成和可复现工程 | 节点合成工程和序列 |
| 动态图形/VFX | After Effects、Cavalry | AE Expressions/Scripting/3D/插件与动态图形；Cavalry 程序化 2D、数据驱动动画、复杂形状和参数化运动 | 标题包装、品牌动效、动态图形序列 |
| 剪辑 | Kdenlive、DaVinci Resolve | 多轨剪辑、代理媒体、同步、节奏、转场、字幕、音频分轨、调色和交付检查 | 可编辑剪辑工程、母版和平台版本 |
| 专业声音 | REAPER、Ardour、Audacity | ADR/对白剪辑、路由/总线、自动化、降噪、拟音、动态处理、响度、分轨混音和脚本/宏（按软件能力） | 干净对白、音效/音乐 stems、混音母版 |
| 媒体处理 | FFmpeg/ffprobe | filtergraph、帧率/时间基、音画同步、色彩元数据、硬件编码器验证、批量转码、质量检查与可复现报告 | 最终媒体文件、技术报告、校验清单 |

以上是 V2 目标候选目录，不代表这些软件已安装、已集成或全部免费。正式启用前必须核验当前版本、平台支持、许可证、API、自动化边界和硬件需求。

### 24.3 每个软件必须具备独立高级 Skill Pack

不得给所有软件套用一份泛化教程。每款软件都必须有版本化的 `ToolSkillManifest`，至少记录：
- 工具 ID、官方名称、版本范围、操作系统/架构、许可证/费用、安装来源和插件依赖。
- 该工具适合与不适合的制作任务，以及与其他软件的职责边界。
- 专业工作流：项目初始化、工程组织、资产规范、场景/镜头构建、动画/特效、渲染、合成/导出。
- 高级技术：软件原生节点/图层/时间轴/脚本/API、程序化制作、复杂镜头、性能优化、缓存、批量处理和失败恢复。
- 可调用接口：CLI、Python/Lua/JavaScript/C#/C++、插件 SDK、命令行渲染或 GUI 自动化；必须标明真实可用范围。
- 输入/输出格式、色彩管理、时间基、帧率、音频采样率、文件路径和跨软件交接方法。
- 最小 Benchmark Project、自动化 smoke test、图像/帧/音频验收、已知缺陷和人工验收步骤。
- 官方文档/开发者文档 URL、查询日期、适用版本和迁移注意事项。

### 24.4 高级技能等级与真实性
- L0 DISCOVERED：只发现安装信息，不代表可以启动。
- L1 LAUNCHABLE：软件可真实启动。
- L2 SCRIPTABLE：通过真实命令/API/脚本完成一个可复现任务。
- L3 ADVANCED_VERIFIED：至少通过一个该软件高级能力基准项目，并验证工程可重开、输出可复现、关键参数可追踪。
- L4 PRODUCTION_READY：通过真实镜头/样片集成、性能/恢复/质量验证，并完成跨软件交接验收。
- 不得仅因模型读过文档就标记 L3/L4。没有软件、许可证、接口或真实样例时必须标记 BLOCKED/UNVERIFIED，并提供可执行替代路线。
- 软件版本升级后重新跑与版本相关的关键基准；不得以过期脚本/API 冒充高级技能。

### 24.5 统一跨软件生产与交换
- 建立 Tool Capability Graph，由任务需求、视觉目标、资产格式、硬件、许可证、自动化能力和已验证技能等级共同决定路由。
- 设计跨软件交付规范：OpenUSD 用于复杂 3D 场景/镜头交换；glTF/GLB 用于实时/Web 3D 资产；FBX/Alembic 用于适用的角色/缓存交换；OpenEXR/PNG 用于渲染层/图像序列；OpenColorIO/ACES 管理色彩；OpenTimelineIO/EDL/AAF 等用于经过兼容性验证的时间线交换；WAV/BWF 保存分轨音频。
- 每次交换保留源工程、软件/插件版本、导出设置、色彩空间、帧率/时间码、资产 Hash 和转换报告。
- 不能无损交换时，明确说明丢失内容，例如 Rig、节点图、材质、效果、字体、关键帧或音频自动化；不得把扁平化输出伪装成可编辑源工程。
- 组合生产示例：Three.js/Babylon.js/Unreal/Unity 生成可控 3D 场景和逐帧序列 → Blender/Houdini 补充资产或模拟 → Fusion/Nuke 合成 → Resolve/Kdenlive 剪辑调色 → REAPER/Fairlight 混音 → FFmpeg 校验与交付。工具链可按项目删减或替换。

### 24.6 真实高级能力验收
每个启用的软件至少交付一项带源码/工程的高级基准：例如 Three.js 自定义 Shader + 动画相机 + 逐帧输出；Houdini 程序化环境/群体；Unreal Sequencer 多机位与离线渲染；Harmony 角色 Rig/逐帧混合；Fusion/Nuke 节点合成与跟踪；Resolve 多轨调色和声音交付。基准必须能重开、复现、检查和导出。只有截图或文字说明不算通过。

## 25. 深度创作与反仓促交付策略

默认创作模式为 `DEEP_CREATIVE`。除非用户明确要求快速草稿，否则不能因为第一个想法容易做、已有模板方便或制作成本低，就立即定稿或开始生成素材。目标是先找到有吸引力、有叙事深度、有视觉辨识度、能真正完成的方案，而不是尽快产出一个“看起来完成”的文件。

### 25.1 深度探索阶段
- 先拆解用户表达背后的目标、受众、情绪、使用场景、文化语境和限制；将未知信息标为假设，不要用最常见的模板自动填充。
- 至少提出 3–5 个实质不同的创意方向；区别必须体现在核心创意、冲突/叙事结构、人物关系、视觉表现或观众体验，而不能只是换颜色、换画风或改标题。
- 方向中至少保留一个高创意/高辨识度方案和一个生产可行方案；不允许默认只展示最低成本方案。
- 每个方向必须包含：核心创意钩子、中心问题/冲突、世界与场景设定、角色阵容与人物关系、观众情绪路径、关键视觉场面、视觉隐喻/母题、镜头语言、声音设计、适用媒介/技法、复杂度与风险。
- 进行有针对性的参考研究和视觉探索；记录外部参考来源、许可和实际借鉴范围，不直接复制受版权保护的作品。

### 25.2 深度设计圣经
选定方向后，先形成足够具体的设计依据，再进入大批量制作：
- Story Bible：故事规则、主题、人物目标/动机/关系、冲突因果、人物弧线、节奏和结局。
- World Bible：时代/地点、空间结构、社会/组织关系、环境运行规则、道具与技术逻辑。
- Character Bible：主配角、群像/背景角色、外观/服装/体态、表演习惯、角色差异和关系图。
- Scene/Environment Bible：地点地图、空间连接、人口/活动分布、建筑/道具锚点、时间/光照和跨镜头连续性。
- Visual Bible：风格、技法、渲染、构图、色彩脚本、光影、材质和视觉母题。
- Cinematic Bible：景别/机位/运镜/剪辑节奏、镜头覆盖、关键视觉场面和视线/动作连续性。
- Sound Bible：旁白/角色声线、环境声、音乐、拟音、声音母题和混音目标。

### 25.3 不得为了完成而简化
- 不得未经分析将宣传片变成 PPT、将叙事动画变成静态图轮播，或把复杂空间缩减成单张背景。
- 不得将角色阵容简化为男女主，除非剧情确实只需要两人；真实场景的背景人员必须由场景逻辑决定。
- 不得默认采用单场景、单镜头、单一构图、单一景别、通用配乐或通用旁白。
- 不得为了省算力而删除重要场面、人物、动作、环境或声音层次。可以提出分层、代理资产、简化非重点细节、缓存和渲染优化，但必须保留叙事与视觉意图。
- 不得以“用户没说”作为省略必要创作设计的理由；可在不改变用户目标的前提下自主提出创意方案，并在重要方向门槛让用户选择。
- 不要无限扩写或为复杂而复杂；每个创意元素都必须服务主题、人物、情绪、世界逻辑或镜头目的。

### 25.4 创意深度评审
在概念、剧本、世界/角色/场景设计、分镜/Animatic 和成片阶段设置独立质量门禁。评审至少分析：原创辨识度、主题/隐喻深度、因果与人物可信度、世界/环境可信度、视觉记忆点、镜头表达、情绪曲线、声音叙事、观众理解度及制作可行性。每项评价必须引用具体设计/场景/镜头/帧证据，并列出尚未解决的问题。

当方案趋同、过度模板化、视觉语言单调、人物功能重复或故事缺少情绪推进时，必须退回创意探索/设计阶段，而不是直接进入生产。创意导演、编剧专家、动画导演和观众评审保留独立意见；不能由生成方案的 Agent 自行批准。

### 25.5 创作决策与交付节奏
- 记录候选方案、核心差异、评审意见、选择理由、用户决策和被舍弃方向的原因，形成 CreativeDecisionLog。
- 每个阶段都应交付真实成果：概念提案、设计圣经、剧本、角色/环境板、分镜、Animatic、工具工程、帧序列、声音和成片。
- 可根据用户要求缩短对话说明，但不能因此跳过必要的创作设计和质量门禁。
- 当资源不足或工具不支持目标时，明确列出“保持创意意图的替代制作法”和“降低目标的方案”，让用户决定；不得静默选择后者。


## 26. 网络素材主动发现、评估与安全导入（强制能力）

AI 总导演和素材研究 Agent 必须主动寻找网络上的可合法使用素材，不能把素材搜集全部交给用户，也不能在没有搜索的情况下直接从零重做。搜索是默认工作步骤之一；下载、购买和导入则必须遵守授权、许可、安全和项目预算。

### 26.1 搜索范围
根据 Brief、Story/Character/Scene/Visual/Sound Bible 和 Shot Breakdown 主动搜索：
- 2D/3D 角色、生物、Rig、表情、服装、道具、车辆、机械和建筑模型。
- 动作库、动作捕捉、姿态序列、步态/手势、群体动作与表演参考。
- 室内外环境、城市/自然场景、地形、植物、模块化建筑、程序化资产。
- PBR 材质、纹理、贴图、HDRI、天空盒、Shader、灯光和特效预设。
- 插画、概念图、分镜、背景、图标、UI/HUD、笔刷、字体和图形。
- 环境声、拟音、音效、音乐片段及合法配音素材。
- 授权允许的照片、实拍/视频素材；视频素材仅作为传统素材或参考，不涉及 AI 视频生成。
- 软件插件、节点/Shader 示例、官方模板和工程；代码/插件必须经过安全审查。

### 26.2 多来源主动检索
1. 从剧本/镜头拆出多类别资产需求，生成中英文、同义词、专业术语、格式和风格等多组搜索词。
2. 查询多个合适的公开目录、官方 API、素材市场和创作者作品集；不得只看第一个结果。
3. 获取预览、作者、来源、格式、分辨率/Polycount、Rig/动画信息、许可、价格和软件兼容性。
4. 按内容匹配、画质、可编辑性、兼容性、风格、授权、成本、文件大小和安全状态综合排序，生成候选对照板。
5. 搜不到时记录查询词、来源、失败状态，再决定换来源、采购授权、采用本地资产或原创制作；不得虚构搜索结果。

### 26.3 素材状态
- REFERENCE_ONLY：只用于灵感/构图/动作研究，不进入正式工程或交付。
- PRODUCTION_CANDIDATE：技术初筛通过，但许可/安全/质量待审核。
- APPROVED_PRODUCTION_ASSET：许可、技术、安全和项目用途审核通过，可导入指定软件。
- RESTRICTED / REJECTED / EXPIRED：受限、拒绝、过期或授权不清，禁止生产使用。
公开可见、可预览或可下载，不代表可以修改、商用、再分发、随工程交付或用于客户项目。

### 26.4 许可、付款与授权
逐资产检查 CC0、CC BY、CC BY-SA、CC BY-NC、CC BY-ND、Public Domain、自定义/商业许可、Editorial-only、订阅授权或未知状态。
- CC BY 保留署名；CC BY-SA 检查衍生作品义务；NC 不得默认用于公司/商业宣传；ND 不得默认修改/制作衍生版本；Editorial-only 不得用于广告/品牌宣传。
- 核对目标媒体、地域、期限、商业使用、修改、嵌入成片、原始素材交付、团队共享、客户交付和署名要求。
- 聚合搜索的许可元数据不是法律结论；必须回到原始来源页面核对作者和许可。
- 付费、订阅、账号登录、API 凭证、积分/额度消耗、购买和高清源文件下载必须先展示费用与许可影响并取得用户批准；不得代替用户购买。

### 26.5 Provider 候选
- Poly Haven：模型/材质/HDRI；使用官方 API，遵守唯一 User-Agent 和 API 来源标识要求，逐项记录 CC0 资产。
- ambientCG：PBR 材质/HDRI/模型；按 CC0 许可使用，持续核验官方 API 可用性。
- Sketchfab：3D 模型；下载遵循官方 API、用户认证和逐模型 Creative Commons 许可要求。
- Openverse：开放许可图片/音频发现；逐条回到原始来源核验许可和署名。
- Freesound：声音/环境音/拟音；按 API 凭证要求调用，逐条检查 CC0/BY/BY-NC 和署名。
- Adobe Stock：商业图片/视频/矢量；检索与正式授权/下载分离，需已有许可/额度或用户批准购买。
- BlenderKit、Fab、OpenGameArt、itch.io、官方软件素材商店和个人作品集作为后续候选；接入前逐项核验 API、认证、价格、条款和下载权限。
以上为候选目录，不代表已接入或永久可用；Provider 启用时必须核验当前条款。

### 26.6 下载安全与软件导入
- 仅走官方 API/明确允许的链接；遵守登录、速率限制、robots、版权与服务条款，不绕过付费墙、DRM、反爬或下载限制。
- 下载前展示 URL/域名、文件名、大小、格式、来源资产 ID、许可、风险和本地目标路径。
- ZIP/7z/BLEND/USD/FBX/插件/脚本进入隔离区；检查路径穿越、压缩炸弹、符号链接、异常大小、恶意脚本和供应链风险。禁止自动执行内嵌脚本、宏和未知插件。
- 3D 检查依赖、纹理、尺寸/坐标、拓扑/Polycount、UV、材质、Rig、骨骼、动画和版本兼容。
- 2D 检查分辨率、透明通道、图层、色彩、字体许可及源工程可编辑性。
- 音频/视频检查编码、时长、采样率/帧率、声道、元数据、同步及用途许可。
- 先在隔离副本/临时工程中导入、预览、保存和重开，再进入正式 Asset Library。转换需保留源文件 Hash、工具/版本、参数、目标 Hash 和数据丢失说明。

### 26.7 复用与原创决策
先检查项目/本地已批准资产，再找许可明确的开放素材，再评估经用户批准的商业素材，确无合适资源时才原创制作。允许混合复用与原创，并进行风格适配、Rig 修复、动作重定向、材质/比例优化和场景融合。不得只因第一项能下载就直接采用，也不得不搜索就一律从零生成。

### 26.8 检索交付报告
每次任务至少保存检索需求/关键词、查询过的 Provider/日期、候选对照板、来源/作者/许可/署名/费用、兼容性和质量检查、推荐/拒绝理由、下载/导入审批、Hash、转换记录、Asset Library ID 和最终授权清单。不得声称“全网搜索”或“已下载/导入”，除非实际完成相应操作。


## Project-local Python dependency isolation (V2-1729)

Use `aianim --root PROJECT venv-setup` for a read-only plan. Only use `--apply` after the user explicitly authorizes creating/reusing the project's `.venv` and installing the project into it. Add `--with-images` only when the declared optional images extra is required. Never install into the system interpreter or invoke a system package manager from this workflow. Do not bypass the separate source/hash/signature checks or approval gates. AI video generation remains prohibited.


## Artifact provenance and supply-chain checks (V2-1730)

Before trusting a locally obtained installer/archive, prepare a provenance manifest with artifact name/version, HTTPS source URL and expected SHA-256. Run `aianim verify-artifact ARTIFACT MANIFEST --trusted-source-host HOST` with an explicit caller-controlled host allowlist. If a publisher signature is available, supply a separately trusted raw Ed25519 public key with `--trusted-ed25519-key KEYFILE`; use `--signature-required` when policy requires signatures. To install the optional verifier runtime inside the project `.venv`, run `aianim --root PROJECT venv-setup --apply --with-signatures`; this selects the declared `signatures` extra and does not change the default dependency set. The verifier does not download, install or execute artifacts. A public key embedded in the manifest is never trusted. The signature binds canonical name/version/source URL/SHA-256 metadata. Hash-only success must be reported as unsigned, not as publisher-authenticated.


## Per-item installation approval gates (V2-1731)

Every missing dependency item must be reviewed separately for administrator privilege, license/commercial use, payment, account/login, driver changes, large-model downloads and system configuration. All gates begin pending. Approval records must bind to the current package/source/risk fingerprint and include an approver identifier, reason and timezone-aware timestamp. A local `approval-check` result only validates record completeness; it does not authenticate the approver and never authorizes installation. Do not bypass external approval or identity verification.


## Guarded installation execution lifecycle (V2-1732)

The install executor is a library API behind an application-owned trusted approval verifier. It must receive both a current package-plan fingerprint and an execution fingerprint that binds the exact command, rollback command and retry/timeout policy. The local `approval-check` command never satisfies this trust boundary. Without an external verifier proving approver identity and policy authorization, `apply=True` is blocked before state files or subprocesses are created.

- Use `build_install_execution_plan` to validate exact argument arrays and produce a dry-run plan.
- Use `execute_install_item` only from a trusted integration that injects an approval verifier; commands always use `shell=False`.
- The project-local ledger provides idempotency, bounded retries, interrupted-run detection, redacted JSONL logs and per-item isolation.
- Rollback is attempted only when partial changes are possible, a rollback command was explicitly supplied, and the trusted authorization explicitly permits rollback.
- The CLI `install-execution-plan` only prints a dry-run plan; it never executes installers. No shell-based command strings or AI video-generation dependencies are allowed.


## Post-install verification (V2-1733)

After an approved installation succeeds, run `aianim verify-installation <ffmpeg|ffprobe|blender|krita|opentoonz>` to check the executable and version. FFmpeg, ffprobe and Blender have deterministic headless smoke tests. Krita and OpenToonz currently report version-only verification; do not treat this as full application smoke acceptance. Verification never installs software, accesses the network, or invokes AI video generation. Version/smoke subprocesses use disposable HOME/USERPROFILE/APPDATA/XDG and Blender-specific profile directories, removed after probing, to avoid changing the user's normal application configuration.


## Alternative production routes (V2-1734)

When a required tool is missing, run `aianim alternative-routes <dependency_id>`; it probes the local tool inventory automatically. Use repeated `--available-tool <tool_id>` arguments only when an explicit inventory override is needed. The decision engine compares required capabilities against an explicit route catalog and reports limitations/quality impact. Default policy preserves capabilities; reduced or deferred routes require an explicit policy. The tool never installs or switches software automatically. Missing FFmpeg can only defer encoded delivery while retaining frame sequences/audio assets; never route to AI video generation.


## Unified Production Task Engine (V2-1735)

Use the canonical task lifecycle for new production work rather than creating another module-specific generic queue:

- Create typed tasks with `production-task-create`; inspect with `production-task-list/show`. A listing returns one page of at most 200 tasks: page with `--offset` until a short page returns, or filter with `--lease-owner` before deciding that a worker has nothing left to do.
- Workers must claim a task before running; use priority-based `production-task-claim-next` when scheduling a project queue. The default lease is 1,800 seconds (30 minutes). Only the active owner may heartbeat, checkpoint or finish; expired workers are fenced out.
- Persist resumable progress with `production-task-checkpoint`; finish with `production-task-finish`; use cancellation requests and `production-task-ack-cancel` at safe worker boundaries.
- Retries are bounded by each task's max-attempt budget. Expired worker leases recover from the last committed checkpoint; a pending cancellation recovers as CANCELLED.
- The original `task-create/task-update` commands remain supported through a legacy adapter.
- FrameOps `get_job` and Inbetween `_snapshot` automatically link/synchronize their domain job status to canonical task records. Keep their specialized frame checkpoints; do not create a second generic queue or delete legacy stores during the compatibility period.
- Keep the Studio database on a local volume. Worker leases and atomic claims depend on SQLite file locks that network shares and virtual-machine shared folders do not provide reliably; such a volume is reported with `multi_process_leases_guaranteed: false` and a single `network_storage_warning` event.
- After changing the engine, run `python tests/manual/acceptance_task_engine.py` on a real workstation and record its results; CI unit tests do not exercise real multi-process contention or upgrade migrations.

## Blender Adapter, AI Video Policy & V2 Core Architecture (V2-1648/1649, V2-1736–V2-1741)

- **Hard AI Video Prohibition (`studio/video_policy.py`)**: `config.json` enforces `policy.ai_video_generation = "PROHIBITED"`; `build_provider`, `build_image_provider`, `build_video_provider`, and `ProductionTaskEngine.create` reject prohibited AI video tokens (`text_to_video`, `image_to_video`, `video_to_video`, `sora`, `runway`, `kling`, `veo`, etc.). Traditional frame rendering and FFmpeg compositing remain allowed.
- **Krita 5.3.5 & Blender 5.3.1 Adapters**:
  - `krita-template` writes OpenRaster `stack.xml` in top-to-bottom order (`Sketch` → `Ink` → `Color`) so opaque `Color` layers never hide line art.
  - `blender-check [--executable PATH]`, `blender-inspect BLEND_FILE`, `blender-render PROJECT_ID BLEND_FILE [--frame-start N --frame-end M]` inspect read-only and render PNG frames from an isolated working copy without modifying source `.blend` files (`--disable-autoexec` + isolated temp env).
- **Unified Asset Library (`asset-library-add|list|sync-legacy|lock`)**: manages `studio_assets` / append-only `studio_asset_versions` with `USER_LOCKED` enforcement, license/attribution/provenance fields, and idempotent import from legacy `assets` and `reference_assets`.
- **Unified Quality Pipeline (`quality-pipeline-add|list|decide|recheck|gate|sync-legacy`)**: three-tier `TECHNICAL` / `VISUAL` / `ARTISTIC` findings, append-only event logs, recheck pass/fail loop, hard-gate summary, and idempotent import from `defects` and `quality_review_findings`.
- **Visual Style System (`visual-style-create|list|approve`)**: three-axis profiles (`style` / `technique` / `render_recipe`) with legacy `reference_assets(category='style')` mapping.
- **Review Model (`review-perspectives`, `script-score`)**: four canonical perspectives (`creative_director`, `screenwriter`, `animation_director`, `audience`) and five-dimension subjective script scoring.
- **Voice Production (`voice-profile-create|approve`, `voice-clip-import|sync|list`)**: offline-first four modules (`Voice Design`, `Voice Production`, `Audio Editing`, `Voice Sync`), registering clips through `UnifiedAssetLibrary` with project-root containment and SHA-256 verification.
