# AI Animation Studio — V2.0.0

一个面向 **Windows 10/11 与 Linux**（**不支持 macOS**）的动画制作工作流基础设施。当前 `V2.0.0` 阶段性进度为 **`840 / 853`（98.5%）**，详见 [V2.0.0 阶段性发布说明](docs/RELEASE-NOTES-V2.0.0.md)、[交接摘要](docs/HANDOVER.md) 与 [V2.0.0 开发清单](docs/V2.0.0-DEVELOPMENT.md)。

> **核心红线与范围**：全程严禁接入或调用任何 AI 视频生成模型（`ai_video_generation = "PROHIBITED"`），允许传统静态图像、逐帧动画、可控 3D/DCC 渲染（Blender / Krita / OpenToonz / Three.js 等）和 FFmpeg 音画合成。网络素材默认仅接入**免费公开、免 API Key** 数据源（Poly Haven、ambientCG、Openverse）与 GitHub CC0 目录，不接入商业付费或需账号凭证 API。

> **本阶段实机已核验能力（2026-12-26，输出默认至 `D:\ai-animation-studio-output`）**：
> - **公开素材适配器与 E2E 闭环**：`studio/public_asset_adapters.py`（7/7 通过），Poly Haven / ambientCG / Openverse 实网探测全部 `TEST_PASSED`；Poly Haven `aarfontein_broken_dam`（`CC0-1.0`）完成 HTTPS 白名单下载 → 隔离区文件头与 SHA-256 校验 → Blender `5.3.1` 导入保存 `.blend` 并渲染 PNG。
> - **Blender 5.3.1 三渲二与多风格对照**：完成基础三渲二与 3 路风格对照（`cel_anime_blue` / `warm_pastel_storybook` / `noir_monochrome`，哈希全部唯一）。
> - **30 秒多场景实机成片**：3 镜头各 `120/120` 帧 SHA-256 唯一（`identical_pairs=0`），FFmpeg 合成 `morning_office_30s.mp4`（`30.000000s`，`805,200` B）。
> - **10 秒 24FPS 2D 分层视差样片**：`240/240` 独立 SHA-256 帧 + 10s WAV + `sample_2d_10s.mp4`（`203,702` B）。
> - **全链路证据矩阵与替代路线核验**：`v2_all_remaining_report.json` 汇总确认全部 8 份实机清单齐备（`V2-1509`、`V2-1673` 通过），`alternative_routes` 4 组缺失路线决策通过（`V2-1734`）。

> **诚实边界（剩余 13 项外部/人工门禁）**：OpenToonz GUI 交互往返（`V2-1521`、`V2-1662`）、真实目标观众盲评与配音盲听（`V2-1468`、`V2-1674`、`V2-1717`、`V2-1851`）、真实 Krita 手绘原画清稿样片（`V2-1515`、`V2-1657`），以及实机安装探测与跨平台/外部身份门禁 PARTIAL（`V2-1726`、`V2-1728`、`V2-1731`～`V2-1733`）尚未完成全部验收。下方保留 V0.1/V1.0 基础命令说明。

## 1. 环境要求

- Python 3.10+
- Windows 10/11 或 Linux
- 不需要先安装数据库；使用 SQLite
- 可选：Pillow（帧预览及 JPEG/TIFF/WebP/BMP 支持）；pytest（运行测试）

## 2. 安装与启动

在项目目录执行：

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e .
aianim init
```

也可以不安装命令入口，直接运行：

```bash
python -m studio.cli --root ./workspace init
```

## 3. 快速创建第一个项目

```bash
# 初始化（首次执行）
aianim --root ./workspace init

# 创建电影项目
aianim --root ./workspace project-create "我的第一部短片" --description "V0.1 验证项目"

# 查看项目 ID
aianim --root ./workspace projects

# 注册编剧任务（将 PROJECT_ID 替换为真实 ID）
aianim --root ./workspace task-create PROJECT_ID "撰写故事梗概" writer "输出 1 分钟短片故事梗概"

# 建立镜头，定义逐帧范围
aianim --root ./workspace shot-create PROJECT_ID "开场镜头" --sequence 1 --fps 24 --start 1 --end 24
```

所有命令均支持 `--root` 指定工作区。Windows 示例可使用 `--root D:\\AI-Animation-Studio-Workspace`。

## 4. 核心能力

| 能力 | V0.1 状态 | 说明 |
|---|---|---|
| SQLite 项目/任务/专家/资产数据库 | 已实现 | 初始化自动建表 |
| 环境检测 | 已实现 | OS、Python、CPU 核数、可读取的内存信息 |
| 工具检测 | 已实现 | Krita、OpenToonz、Blender、FFmpeg、ffprobe；检测不等于完整集成 |
| 专家注册中心 | 已实现 | 9 个默认岗位，可启用/停用记录 |
| 任务状态管理 | 已实现 | 含暂停/接管状态保护 |
| 素材登记、哈希、锁定 | 已实现 | USER_LOCKED 时拒绝版本修改 |
| 素材版本记录 | 已实现 | 新版本登记，不覆盖旧版本文件；可校验哈希后将历史版本恢复为新的版本号 |
| 镜头与逐帧清单 | 已实现 | 检查缺帧、尺寸一致性 |
| 审计日志 | 已实现 | 系统/用户/导演/专家操作记录 |
| 质量报告和硬门禁 | 已实现 | 评分权重来自配置；CRITICAL/MAJOR 缺陷阻断发布建议 |
| AI 模型实际调用 | 部分实现 | V0.1.1 有 OpenAI-compatible 适配器，需用户配置服务 |
| Krita 安全适配 | 部分实现 | 生成分层 ORA 模板；可通过 Krita CLI 将工程副本导出 PNG；未实现自动绘画 |
| OpenToonz | 部分实现 | .tnz 只读检查、映射计划和 +extras 编号帧序列导入包；实际加载、曝光表编辑和场景保存由用户在 OpenToonz GUI 完成 |
| 逐帧批次管理 | 已实现基础版 | 支持常见栅格格式、逐帧资产版本关联、批次幂等导入；回滚按 LIFO 顺序执行并恢复 Shot 原 FPS/范围 |
| OpenToonz 场景 | 部分实现 | 只读检查、曝光映射计划、+extras 包 staging、校验/状态确认/归档；不自动修改 .tnz |
| 自动中间帧/补间 | 未实现 | 逐帧登记接口已建立 |
| FrameOps 作业 | 已实现基础版 | 持久化检查点、分批校验、失败重试、暂停保护、取消请求、审计 |
| FPS 转换 | 已实现受控转换 | 支持保持帧号、最近帧重采样、降帧和复制帧；生成独立批次，源批次保留，可审计回滚；不生成 AI 中间帧 |
| 帧批次差异 | 已实现基础版 | 比较新增、删除、哈希变化及尺寸变化 |
| 多模型并行 Agent | 未实现 | 当前为任务与岗位基础设施 |
| 桌面 GUI | 未实现 | 当前提供 CLI |

## 5. 常用命令

```bash
aianim --root ./workspace experts
aianim --root ./workspace projects
aianim --root ./workspace project-status PROJECT_ID PAUSED
aianim --root ./workspace project-status PROJECT_ID PRODUCTION
aianim --root ./workspace task-update TASK_ID RUNNING
aianim --root ./workspace task-update TASK_ID COMPLETED --deliverable "docs/story-outline.md"
aianim --root ./workspace asset-add PROJECT_ID character-design ./character.png
aianim --root ./workspace asset-lock ASSET_ID
aianim --root ./workspace asset-lock ASSET_ID --unlock
aianim --root ./workspace asset-revise ASSET_ID ./character-v2.png --reason "approved character revision"
aianim --root ./workspace asset-restore ASSET_ID 1 --reason "restore approved version 1"
aianim --root ./workspace frame-add SHOT_ID 1 ./frames/0001.png --width 1920 --height 1080
aianim --root ./workspace frame-check SHOT_ID
aianim --root ./workspace opentoonz-check
aianim --root ./workspace opentoonz-package-frames BATCH_ID ./ot_project/+scenes/shot.tnz --project-root ./ot_project --level-name MainCharacter --column 3 --start-row 1
aianim --root ./workspace opentoonz-package-verify PACKAGE_ID
aianim --root ./workspace opentoonz-package-mark-imported PACKAGE_ID --confirm
aianim --root ./workspace opentoonz-package-mark-detached PACKAGE_ID --confirm
aianim --root ./workspace opentoonz-package-rollback PACKAGE_ID --confirm-unused
aianim --root ./workspace opentoonz-package-list --project-id PROJECT_ID
aianim --root ./workspace frame-batch-inspect ./frames/shot_0001.png ./frames/shot_0002.png --start 1 --end 2
aianim --root ./workspace frame-batch-import PROJECT_ID SHOT_ID ./frames/shot_0001.png ./frames/shot_0002.png --fps 24
aianim --root ./workspace frame-batch-list PROJECT_ID
aianim --root ./workspace frame-batch-preview ./workspace/projects/PROJECT_ID/shots/SHOT_ID/frame_batches/BATCH_ID/frame-batch-manifest.json
aianim --root ./workspace frame-batch-rollback BATCH_ID
aianim --root ./workspace frame-ops-create-verify BATCH_ID --batch-size 25
aianim --root ./workspace frame-ops-run JOB_ID --batch-size 25
aianim --root ./workspace frame-ops-resume JOB_ID
aianim --root ./workspace frame-ops-retry JOB_ID --frame-no 12
aianim --root ./workspace frame-ops-cancel JOB_ID
aianim --root ./workspace frame-fps-plan BATCH_ID 12 --strategy resample
aianim --root ./workspace frame-fps-approve FPS_PLAN_ID --confirm
aianim --root ./workspace frame-fps-execute FPS_PLAN_ID
aianim --root ./workspace frame-fps-rollback FPS_PLAN_ID
aianim --root ./workspace frame-batch-diff OLD_BATCH_ID NEW_BATCH_ID
aianim --root ./workspace defect-add PROJECT_ID MAJOR character "角色比例发生明显漂移"
aianim --root ./workspace quality PROJECT_ID
aianim --root ./workspace logs
```


### 逐帧 FPS 转换

FPS 方案需分三步执行，并且转换命令只处理已经明确批准的方案：

```bash
aianim --root ./workspace frame-fps-plan BATCH_ID 12 --strategy resample
aianim --root ./workspace frame-fps-approve FPS_PLAN_ID --confirm
aianim --root ./workspace frame-fps-execute FPS_PLAN_ID
```

策略语义：

- `keep-frame-numbers`：保留原帧号和帧数，只修改 FPS，因此播放时长会随 FPS 改变。
- `resample`：按目标 FPS 近似保持时长，按每个目标帧的时间中点选择最近的源帧；可能丢帧或重复帧。
- `drop-frames`：只允许降 FPS，按时间位置抽取源帧。
- `duplicate-frames`：只允许升 FPS，按时间位置重复源帧。

当前执行器不会生成插值中间帧或修改原始图像像素。转换会创建新的批次、资产和版本记录，保留源批次，并保存可校验 SHA-256 的恢复快照。撤销转换：

```bash
aianim --root ./workspace frame-fps-rollback FPS_PLAN_ID
```

转换期间若源批次有未完成的 FrameOps 作业、资产被锁定、文件哈希变化、Shot 元数据变化或目标帧号发生冲突，执行会拒绝提交。旧批次回滚必须先处理更新的活动批次。

### OpenToonz 栅格导入包（V0.2.4）

该功能将已验证的帧批次复制到用户指定 OpenToonz 项目的 +extras 目录，并生成带 SHA-256 清单、编号图片序列、Xsheet 映射建议和人工操作说明的导入包。目标 OpenToonz 项目必须已存在 +extras 目录；每一帧必须连续、同尺寸、同格式，并通过源文件哈希校验。Level 名称拒绝路径字符和 Windows 保留设备名，避免跨平台文件名问题。

```bash
# 为现有 .tnz 场景创建导入包（示例列 3，从第 1 行开始）
aianim --root ./workspace opentoonz-package-frames BATCH_ID ./ot_project/+scenes/shot.tnz --project-root ./ot_project --level-name MainCharacter --column 3 --start-row 1

# 验证包内所有帧、manifest 和映射计划
aianim --root ./workspace opentoonz-package-verify PACKAGE_ID
```

然后在 OpenToonz 中打开场景，在 Xsheet/Timeline 选择起始单元，使用 **Level → Load Level…** 载入包内第一个编号图片，并将该 level 放入目标列/行；检查曝光表后保存场景。确认已加载并保存后，执行：

```bash
aianim --root ./workspace opentoonz-package-mark-imported PACKAGE_ID --confirm
```

只有在用户确认 level 已从场景移除并保存场景后，才能标记 DETACHED 并归档包：

```bash
aianim --root ./workspace opentoonz-package-mark-detached PACKAGE_ID --confirm
aianim --root ./workspace opentoonz-package-rollback PACKAGE_ID --confirm-unused
```

**边界：** V0.2.4 只负责安全暂存、核验、映射建议和包归档；它不会修改或保存 .tnz，也不会自动操作 OpenToonz GUI。实际导入与场景保存必须在真实 OpenToonz 软件中完成，版本兼容和逐帧播放尚待实机验收。

官方操作说明：[Working in Xsheet/Timeline](https://opentoonz.readthedocs.io/en/latest/working_in_xsheet.html)；[Managing Projects](https://opentoonz.readthedocs.io/en/latest/managing_projects.html)。

## 6. 用户接管规则

- 将项目状态设为 `PAUSED` 或 `USER_OVERRIDE`，系统会阻止任务进入 `RUNNING` 或 `COMPLETED`。
- 将素材锁定为 `USER_LOCKED` 后，版本修改 API 会拒绝写入。
- 用户修改素材后，应明确解锁，再登记新版本；旧版本记录保留。可使用 `asset-restore ASSET_ID VERSION` 将哈希一致的历史版本恢复为新的递增版本。
- 本版本没有后台 Agent 进程，因此“暂停”保护的是工作流状态和后续写操作，不代表能够中断外部软件中已经启动的渲染进程。

## 7. 自动化测试

```bash
python -m pip install pytest
pytest -q
```

## 8. 目录结构

```text
AI-Animation-Studio-V0.1/
├── README.md
├── SKILL.md                 # 与本工程配套的核心 Skill 规范
├── pyproject.toml
├── requirements.txt
├── config.json              # 首次初始化生成
├── studio/
│   ├── cli.py               # CLI
│   ├── core.py              # 核心业务服务
│   ├── db.py                # SQLite 数据层
│   ├── environment.py       # 环境/硬件探测
│   ├── tools.py             # 外部工具探测
│   ├── experts.py           # 专家岗位注册
│   └── ...
├── tests/
└── docs/
```

## 9. 下一阶段路线

- V0.2.2：FrameOps 持久化检查点、分批帧校验、恢复/重试、取消请求、人工接管保护和批次差异比较。
- V0.2.3：FPS 计划/审批/执行/回滚；支持最近帧重采样与帧号保持、降帧、复制帧；真实 OpenToonz 场景写入与实机验收仍待完成。
- V0.2.4：OpenToonz +extras 栅格导入包、哈希校验、Xsheet 映射计划、导入状态和归档保护；.tnz GUI 写入与实机验收仍待完成。
- V0.2.4：Krita 桥接插件、图层读写和锁定图层保护。
- V0.3.x：参考资产库、Shot 级绑定与参考图像注入 Provider；下一步补齐可编辑图层资产。
- V0.4.x：关键帧/中间帧生产、逐帧审核、角色一致性和局部返工。
- V0.5.x：Blender / FFmpeg 合成渲染与音画同步。
- V0.6.x：跨平台桌面 GUI 与人工接管工作台。
- V0.7.x：质量检测、资源调度、故障恢复和安全审计。
- V1.0.0：端到端项目、跨平台安装验收与正式发布。

完整未完成任务、验收标准和阻塞项以 [docs/HANDOVER.md](docs/HANDOVER.md) 为准。版本升级必须在隔离环境测试并经用户批准。

## 10. V0.1.1：AI 模型适配与总导演专家交接

V0.1.1 新增 OpenAI-compatible Chat Completions 适配器，以及顺序式总导演流水线。它可调用兼容 `/chat/completions` 协议的模型服务，并按编剧、分镜、美术、摄影、动画规划、色彩、质量预审的顺序传递上下文。每个岗位的文本成果写入项目 `deliverables/`，并在 SQLite 中记录任务状态和交付路径。

### 配置模型服务

编辑工作区 `config.json` 中的 `llm`：

```json
{
  "llm": {
    "provider": "openai-compatible",
    "base_url": "https://你的模型服务/v1",
    "model": "你的模型名称",
    "api_key_env": "OPENAI_API_KEY",
    "timeout_seconds": 90
  }
}
```

将密钥放在环境变量中，不要写入配置文件或提交到 Git。PowerShell 当前会话设置示例：

```powershell
$env:OPENAI_API_KEY = "你的密钥"
aianim --root ./workspace provider-check
```

配置检查：

```bash
aianim --root ./workspace provider-check
```

运行总导演流水线（PROJECT_ID 必须替换为实际项目 ID）：

```bash
aianim --root ./workspace director-run PROJECT_ID --goal "制作一部 30 秒、手绘风格的短片，主角是一只迷路的小狐狸"
```

### V0.1.1 的边界

- 适配器采用标准库 `urllib`，不额外引入供应商 SDK。
- 当前仅支持 OpenAI-compatible Chat Completions 形态；不同供应商的特殊鉴权/响应格式需另做适配。
- `provider-check` 只检查本地配置和密钥是否存在，不发送网络请求。

**重试策略（默认关闭）：** 可在 `config.json` 的 `llm` 中设置 `max_retries`（0–3，默认 0）和 `retry_backoff_seconds`（0–10 秒，默认 0.5）。仅对 HTTP 429/500/502/503/504 重试；支持数值型 `Retry-After`，单次等待最多 30 秒。连接失败和超时不重试，避免请求已被远端处理时发生重复生成/计费。

**传输安全注意：** 已认证的文本模型 `/chat/completions` 请求会拒绝 HTTP 3xx 重定向，不会把 Bearer Token 转发到意外地址。`llm.base_url` 必须直接指向最终服务端点；如服务器返回 3xx，请调整网关或 URL 配置。
- 真实模型调用需要用户自行提供服务地址、模型名和 API Key；本次开发环境未获得用户密钥，因此没有对真实供应商进行端到端联网验证。
- 总导演按岗位顺序执行，不代表多个独立模型并行运行；专家是岗位上下文，不是独立自主进程。
- 输出是文本制作文档，不会自动生成绘画图像、Krita 图层或动画帧。
- 每个岗位完成后都会写入交付文件并更新任务状态；项目暂停/用户接管后不会启动下一岗位。


## 11. V0.1.2：Krita 安全适配层

本版本新增 `studio/krita.py`：
- `krita-check`：查找 Krita 命令并探测版本；找不到时如实返回 `NOT_FOUND`。
- `krita-template`：在指定项目 `assets/` 下创建标准 OpenRaster `.ora` 测试画布，含 Color、Ink、Sketch 三个透明图层。Krita 可导入该文件继续编辑。
- `krita-export`：把 `.kra` / `.ora` 源文件复制到项目 `assets/krita_work/`，再调用 Krita CLI 导出 PNG 到项目 `exports/`；不会对原始源文件执行写操作。

示例：

```bash
aianim --root ./workspace krita-check
aianim --root ./workspace krita-template PROJECT_ID --name shot01 --width 1920 --height 1080
aianim --root ./workspace krita-export PROJECT_ID ./workspace/projects/PROJECT_ID/assets/shot01.ora
```

安全边界：模板生成只创建 ORA 文件，不代表 Krita 已成功打开；导出必须有本机 Krita 可执行程序。若 Krita 未安装或 CLI 参数在本机版本不兼容，导出会失败并报告错误。当前自动化测试使用模拟进程验证命令与文件安全，不等于真实 Krita 端到端验收。


## 12. V0.1.3：OpenToonz 探测与逐帧批次

- `opentoonz-check [--executable PATH]`：查找 OpenToonz 可执行程序，并尝试 `--version` 探测。不同发行版对该参数支持不一致；结果会区分探测成功、参数不支持、超时和未找到。该命令不创建或修改场景。
- `frame-batch-inspect FILE... [--start N] [--end N]`：只读检查 PNG 序列。文件名需以帧号结尾，例如 `shot_0001.png`；输出帧数、缺帧、越界帧、尺寸一致性和 SHA-256。
- `frame-batch-import PROJECT_ID SHOT_ID FILE... [--fps N] [--start N] [--end N] [--allow-incomplete]`：校验后把 PNG 复制到项目 `shots/<shot_id>/frame_batches/<batch_id>/`，校验复制前后哈希，将帧登记到 SQLite，并生成 `frame-batch-manifest.json`。原始文件不会移动或覆盖。默认拒绝缺帧/越界/尺寸不一致；只有明确传入 `--allow-incomplete` 才允许导入不完整批次。

当前限制：仅支持 PNG；帧号从文件名最后一组数字提取；尚无缩略图/播放预览、色彩空间校验、图像内容相似度检测、OpenToonz 场景/曝光表读写或自动导入。OpenToonz 真实安装环境探测尚需用户机器验证。


## 13. V0.1.4：帧预览与批次生命周期

- 支持 PNG/JPEG/TIFF/WebP/BMP。PNG 尺寸通过 IHDR 读取；其他格式需要安装可选依赖 `python -m pip install -e .[images]`。PSD 暂不支持，避免误报图层保真。
- 每次导入生成批次记录（`frame_batches` 表），保存帧范围、FPS、帧数、内容指纹、manifest 和预览路径。相同镜头、帧内容与 FPS 重复导入会返回 `ALREADY_IMPORTED`，避免重复登记。
- 导入时保留源文件扩展名，复制后校验 SHA-256。若 Pillow 可用且图像可解码，会生成 `contact-sheet.jpg` 联系表和 `preview.gif` 动画预览；预览失败不影响已校验的帧数据导入，并将错误写入 manifest。
- `frame-batch-list PROJECT_ID [--shot-id SHOT_ID]` 查看批次；`frame-batch-preview MANIFEST` 重新生成预览；`frame-batch-rollback BATCH_ID` 将批次目录移入 `archive/`，删除对应帧登记并标记 `ROLLED_BACK`，文件本身保留。暂停/用户接管/取消/阻塞状态禁止回滚。
- 普通批次回滚会保留归档文件和原始输入；新版本批次会恢复导入前的 Shot FPS/帧范围。历史旧批次没有导入前元数据快照时，系统不会猜测恢复值。FPS 转换另有专用回滚命令，避免误把转换输出当作普通导入批次处理。


## 14. V0.2.0：OpenToonz 场景只读检查与曝光映射计划

新增 `opentoonz-scene-inspect`，只读解析 `.tnz` XML 场景文件，提取可识别的画布、帧率、层级/列/曝光结构。新增 `opentoonz-map-plan`，将已导入帧批次转换为候选 level / column / exposure 映射 JSON，并检查 FPS 与画布尺寸差异。

示例：

```bash
aianim opentoonz-scene-inspect ./scene.tnz
aianim opentoonz-map-plan ./scene.tnz ./frame-batch-manifest.json --level-name AI_SHOT_001 --column 1 --output ./mapping-plan.json
```

**安全边界：** V0.2.0 只读 `.tnz` 并生成计划，不修改场景文件、不伪造 OpenToonz 原生 level 文件。OpenToonz XML 字段语义随版本变化，真实软件打开/保存/重开及曝光表导入仍需在用户机器上验收。


## 15. V0.2.0：OpenToonz 场景检查与映射计划

```bash
# 只读检查 .tnz 场景
aianim opentoonz-scene-inspect ./scene.tnz

# 根据帧批次清单生成曝光映射建议
aianim opentoonz-map-plan ./scene.tnz ./frame-batch-manifest.json \
  --level-name AI_SHOT_001 --column 1 --output ./mapping-plan.json
```

此版本只读解析场景 XML 并输出映射计划。它不会修改 `.tnz`，不会写入 OpenToonz level，也不代表已经完成真实软件集成。请先审查计划与警告，再进行人工导入。真实 OpenToonz 场景样本与跨版本实机验收仍是后续任务。


## 16. 当前仓库交接状态

本次交接分支先同步了 HANDOVER 总清单和 README 路线说明。注意：V0.2.2 FrameOps 本地集成包的源码尚未合入本仓库；在代码、测试和依赖文件真正提交前，不应把 README 中列出的 FrameOps 能力视为当前仓库已具备。请以 `docs/HANDOVER.md` 的“V0.2.2 FrameOps 交接记录”核对已交付内容、待办和验收状态。


### FrameOps runner safety note

A FrameOps job is claimed through a conditional SQLite state update before a batch starts. A second/re-entrant runner cannot claim the same READY job while it is RUNNING. This is a job-level guard; process-crash recovery and full pause/cancel race guarantees remain under validation.


FrameOps cancellation behavior: if a cancellation request already exists before a batch starts, the runner finalizes the job as `CANCELLED` without claiming or processing any frame. Requests arriving during execution are observed at frame boundaries. The atomic runner-claim regression is still awaiting a clean CI pass.

Latest FrameOps runner-claim/cancellation fixes are under CI validation in GitHub Actions run `49415743723` (Ubuntu/Windows × Python 3.10/3.12).


### FrameOps process ownership and recovery

FrameOps holds an OS-level lock per job while a runner is active (`flock` on POSIX and `msvcrt.locking` on Windows). A second process cannot run or resume the same job while that lock is held. If a process exits unexpectedly, the OS releases the lock; `frame-ops-resume` can then recover the persisted `RUNNING` job and continue from committed frame checkpoints. A frame interrupted before its checkpoint commit is verified again from the beginning. SQLite connections use a 10-second busy timeout. This locking approach has not yet been verified on network filesystems/shared folders.


FrameOps cancellation wins over normal batch completion: if a cancellation request is committed before finalization, the job ends as `CANCELLED`, even when the last frame verification has just completed. Already committed frame checkpoints are retained; remaining frames stay pending.


The atomic runner-claim regression passed all four Ubuntu/Windows × Python 3.10/3.12 CI jobs in run `49415743723` (44 tests passed in the Ubuntu/Python 3.10 job). Later OS-level recovery-lock and SQLite contention changes are still in CI validation.


During recovery, a concurrent user cancellation is never cleared by the resume path. Existing cancellation requests are finalized before READY-state checks, including when a project is paused.


FrameOps regression coverage now includes injected SQLite disk-full failure during checkpoint commit and a synthetic 500-frame batch baseline. These automated tests validate rollback/retry behavior and guard against gross memory/time regressions; they do not substitute for physical disk exhaustion or production-image performance acceptance.


Earlier atomic runner-claim checks passed in all four CI cells (runs `49415743723` and `49415840242`). The expanded crash-recovery, cancellation-race, SQLite contention, injected disk-full and synthetic 500-frame tests are awaiting run `49416927547`; the branch is not yet release-accepted.


Failed-frame retries are serialized by the same per-job OS lock as normal runs and recovery. Cancelled and completed jobs cannot be revived through `frame-ops-retry`.


A pending cancellation request takes precedence over failed-frame retry. The job is finalized as `CANCELLED` and failed checkpoint evidence is left unchanged.


The per-job OS lock, crash recovery, and SQLite short-writer-lock tests passed all four Ubuntu/Windows × Python 3.10/3.12 CI jobs in run `49416448066` (48 passed in the checked Ubuntu/Python 3.10 log). Newer disk-fault, scale and retry concurrency tests remain under validation.


The latest retry-lock/cancellation-precedence test commit is under CI run `49417335714` (four Ubuntu/Windows × Python 3.10/3.12 jobs, queued at last check). The added retry and disk/scale tests are not yet reported as passing.


Cancelling an idle FrameOps job (READY, PAUSED or FAILED) finalizes it immediately. A RUNNING job records the request and stops at a safe frame boundary, preserving committed checkpoints.


Frame-batch import now commits frame rows, Shot metadata and the batch record in one SQLite transaction after files, hashes, manifest and previews are prepared. A failed registration rolls back relational state and removes the copied batch directory without touching source files.


The Windows per-job lock initializes a one-byte lock file before acquiring the `msvcrt.locking` byte-range lock; cross-platform behavior remains gated by Windows CI.


Windows CI includes a platform-specific assertion that the per-job lock file is initialized with exactly one NUL byte before the `msvcrt.locking` byte-range lock is acquired.


## 17. V0.2.6：AI 中间帧 Provider 与逐帧审核

本版本增加 OpenAI-compatible 图像编辑 Provider 与持久化中间帧任务。任务从同一镜头中已登记的两个端点关键帧读取参考图，逐帧请求模型生成中间姿势。**这是真实图像服务调用的适配器，不是光流/几何插帧算法；是否得到连续、符合动作意图的中间帧仍取决于所配置模型，并且必须逐帧人工检查。**

### Provider 配置

初始化工作区后，在 `config.json` 中配置：

```json
{
  "image_generation": {
    "provider": "openai-compatible",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-image-1",
    "api_key_env": "OPENAI_API_KEY",
    "timeout_seconds": 180,
    "image_field_name": "image[]",
    "allowed_download_hosts": []
  }
}
```

API Key 只放在当前运行环境的环境变量中，不要写进 `config.json`、代码、日志或 Git。PowerShell 示例：

```powershell
$env:OPENAI_API_KEY = "在本机安全设置的密钥"
aianim image-provider-check
```

Provider 调用 OpenAI-compatible `/images/edits` multipart 接口，并把前后关键帧作为两张参考图发送。兼容服务必须支持多张 `image[]` 输入及 `b64_json` 输出；若返回下载 URL，必须把该 URL 的 host 加入 `allowed_download_hosts`。`image-provider-check` 只检查配置，不会联网，也不会产生费用。可将 `base_url` 指向本地兼容服务；原生 ComfyUI/其他私有 API 若不兼容该协议，仍需单独适配器。

**传输安全注意：** 已认证的图片编辑 API 请求会拒绝 HTTP 3xx 重定向，不会把 Bearer Token 或关键帧上传内容转发到重定向目标。`base_url` 必须直接指向最终 API 端点，不要依赖服务端重定向。下载生成图片的 URL 使用单独的主机 allow-list；允许的资产主机不会收到 Provider API Key。

### 建立并运行中间帧任务

两个端点必须先登记到同一个 Shot 的 `frames` 表，帧号之间至少留一个缺帧位置，且两个端点画布尺寸一致：

```bash
# 创建任务：会为端点之间的每一帧建立持久化检查点
aianim inbetween-create SHOT_ID 1 4 --prompt "角色向前走，双臂自然摆动，保持服装、线条和镜头构图一致"

# 执行待生成帧；可限制本次最多请求的帧数以控制服务调用量
aianim inbetween-run JOB_ID --max-frames 2

# 查询任务与逐帧状态
aianim inbetween-status JOB_ID

# 对失败帧重试
aianim inbetween-retry JOB_ID --frame-no 2

# 审核：只批准这一帧进入项目 frames/assets 登记
aianim inbetween-approve JOB_ID 2

# 或拒绝这一帧，必须留下原因
aianim inbetween-reject JOB_ID 3 --reason "手部轮廓不连续，需要重做"

# 在下一个安全帧边界取消任务
aianim inbetween-cancel JOB_ID
```

生成图像与 JSON 元数据保存在 `projects/<project_id>/shots/<shot_id>/inbetween/<job_id>/`。元数据包含源关键帧 SHA-256、时间比例、最终提示词、Provider、模型、请求 ID、图像尺寸和输出 SHA-256。作业与每帧状态写入 SQLite；运行中进程持有 job 级 OS 锁，进程意外退出后重新运行可恢复未提交帧检查点。

**审核边界：** 新输出默认处于 `GENERATED_REVIEW`，不会自动写入正式 Shot 帧表。执行 `inbetween-approve` 后，帧与 FRAME asset/version 以 `AI_DRAFT` 状态登记，仍需后续美术/质量审核；拒绝的帧不会进入帧表。该功能不会自动改写 OpenToonz `.tnz`，也不会自动导入 Xsheet。



## V0.2.6 Provider transport security
Authenticated image-generation multipart API requests reject HTTP redirects. Configure `image_generation.base_url` to the final Provider endpoint directly; the client will not forward credentials or keyframe uploads to a redirect destination. Generated-image URL downloads use a separate explicit `allowed_download_hosts` policy. CI verifies the redirect-rejection behavior with mocked responses; real Provider interoperability and visual output quality still require external acceptance.


### Image download redirect credential isolation
Allow-listed generated-image download redirects are checked by origin. When a redirect changes origin, Authorization, Proxy-Authorization and Cookie headers are removed before following it. Redirect URLs containing embedded username/password credentials are rejected. This prevents an explicitly allow-listed CDN redirect from inheriting sensitive request headers from the Provider endpoint.

**文本模型认证请求安全：** OpenAI-compatible `/chat/completions` 请求拒绝 HTTP 3xx 重定向，避免 Bearer Token 被自动转发到意外地址。`llm.base_url` 必须直接指向最终 API endpoint；若服务返回 3xx，请修正 endpoint 或网关路由。

**LLM Provider 响应保护：** `llm.timeout_seconds` 必须设置为大于 0 且不超过 600 秒；Chat Completions JSON 响应最多读取 4 MiB。HTTP 错误响应体和底层连接异常详情不会写入任务错误，响应 JSON 必须符合 `choices[0].message.content` 结构。默认 timeout 为 90 秒。


## 18. V0.2.7：已批准 AI 中间帧接入 FrameOps 与 OpenToonz

当一个中间帧任务的**全部中间帧都已逐帧批准**后，可以把完整 Shot 的已登记帧创建为一个只读 FrameBatch 快照。该快照不会复制、移动或重新登记原始帧文件；其中包含端点关键帧和所有已批准 AI 中间帧，并保存每张 AI 图的 job/model/provider/request、源关键帧哈希、输出哈希及 sidecar 来源证明。

当前导出要求中间帧任务覆盖 Shot 当前完整帧范围，且所有缺失帧均为 `APPROVED`。被拒绝、待审核、失败或未登记的帧不会进入批次。

### 从 AI 审核到 OpenToonz +extras

```bash
# 全部 AI 中间帧人工批准后，创建来源可追溯的帧批次快照；
# 同时自动创建一个 FrameOps 检查任务
aianim inbetween-batch-create JOB_ID --batch-size 25

# 使用上一步返回的 verification_job.id 执行校验；
# 如果状态仍是 READY，继续运行直到 status=COMPLETED
aianim frame-ops-run FRAMEOPS_JOB_ID

# FrameOps 全部 VERIFIED 后，生成 OpenToonz +extras 包和 Xsheet mapping plan
aianim opentoonz-package-frames BATCH_ID SCENE_PATH --project-root OPENTOONZ_PROJECT_ROOT --level-name WalkCycle --column 2 --start-row 5

# 生成后复核包内图像哈希、mapping plan 与 AI 来源记录
aianim opentoonz-package-verify PACKAGE_ID
```

OpenToonz 包含有 `source.batch_origin`、FrameOps 验证任务 ID，以及每个 AI 中间帧的来源元数据。创建包和后续 verify 都会复核 AI job 状态、逐帧批准状态、sidecar/hash 与 FrameOps 全部验证成功的结果。真实 OpenToonz 导入仍需手动执行 Level → Load Level、Xsheet 曝光、保存并确认；不会自动修改 `.tnz`。

### 快照回滚边界

`frame-batch-rollback BATCH_ID` 对 AI 中间帧快照只归档 manifest/contact sheet/preview，不会删除或移动 Shot 中的原始帧文件、AI_DRAFT assets 或 asset_versions。若快照仍被 READY/IMPORTED OpenToonz 包引用，必须先完成包的安全归档/DETACHED 生命周期，不能直接回滚来源批次。

普通由文件导入的传统 FrameBatch 回滚行为保持原样。AI 快照指纹绑定具体 in-between job，避免两个不同生成任务因为像素哈希碰巧一致而串用来源记录。


**导出前提：** Shot 的端点关键帧和 AI 中间帧都必须位于 Studio 项目存储目录内。若端点帧当前登记在外部目录，请先复制到项目目录，再重新登记；桥接本身不会复制或移动原始素材。


## V0.2.8：角色／场景／道具／风格参考资产库

新增独立参考资产库，支持四类资产：`character`、`scene`、`prop`、`style`。导入时将文件复制到项目内的 `assets/references/<category>/<asset_id>/`，不移动或覆盖原文件；登记 SHA-256、大小、来源路径、标签、JSON 元数据与版本历史。相同项目、类别和内容哈希的重复导入会返回既有记录。

```bash
# 导入角色设定图
aianim reference-asset-add PROJECT_ID character "Fox" ./fox-model-sheet.png --description "主角三视图" --tag hero --tag orange --metadata '{"costume":"blue jacket"}'

# 列出角色参考，按标签筛选
aianim reference-asset-list PROJECT_ID --category character --tag hero

# 人工批准；只有 DRAFT 可批准
aianim reference-asset-approve ASSET_ID --reason "角色设定已审核"

# 新版本会保留旧版本文件与哈希，并重新进入 DRAFT
aianim reference-asset-revise ASSET_ID ./fox-model-sheet-v2.png --reason "调整服装细节"

# 锁定后禁止修改/审批/归档；解锁必须显式操作
aianim reference-asset-lock ASSET_ID
aianim reference-asset-lock ASSET_ID --unlock

# 归档仅改变状态，不删除文件或版本记录
aianim reference-asset-archive ASSET_ID --reason "角色设计退役"
```

资产状态为 `DRAFT → APPROVED → ARCHIVED`；修订会创建单调递增版本并重置为 `DRAFT`，锁定资产不可修改。元数据限制 64 KiB、单文件限制 250 MiB；项目库副本通过临时文件、SHA-256 复核和原子替换写入。该版本提供本地 SQLite/CLI 管理，不代表 GUI 资产浏览器或图像语义检索已经完成。


## V0.2.9：逐帧图像规格与画布质量校验

新增图像元数据检查，支持 PNG、JPEG、TIFF、WebP、BMP。逐张报告画布宽高、像素数、格式、色彩模式/色彩空间、位深、通道、透明通道、帧数、ICC 配置文件 SHA-256/描述和 DPI。未知 ICC 不会被自动猜测成 sRGB；未嵌入配置文件会明确标记。

```bash
# 只检查并输出每张图的规格与批次规格差异
aianim frame-image-inspect ./frames/*.png

# 强制统一画布、RGB、8-bit，并要求透明通道
aianim frame-image-validate ./frames/*.png --width 1920 --height 1080 --color-space RGB --bit-depth 8 --alpha-policy required

# 强制嵌入 ICC；默认要求整批图像的规格/ICC 一致
aianim frame-image-validate ./frames/*.png --require-icc

# 有意混用图像规格时，可以显式放宽批次一致性门禁
aianim frame-image-validate ./frames/*.png --allow-mixed-profile
```

`frame-image-validate` 的质量门禁失败时返回退出码 2，便于 CI/批处理阻止后续导入。默认不修改、不转换源图像；此功能仅检查与报告，不会擅自转换色彩空间、位深或透明通道。超出 100 MP 的单图会拒绝解码，避免意外加载超大图像。需要安装 `python -m pip install -e ".[images]"`。


## V0.3.0：镜头级参考资产绑定

参考资产库现在可以直接关联到具体 Shot。绑定类型与资产类别固定对应：`character → identity`、`scene → environment`、`prop → prop`、`style → visual_style`。每个镜头的每种用途最多一个主参考，其余作为辅助参考；权重范围 1–100。

只有已审批（APPROVED）的参考资产可以绑定。跨项目引用、类别/用途不匹配和重复绑定都会被拒绝。归档资产会从活动镜头清单中排除，并释放主参考位置；解绑只移除关联，不删除资产或版本历史。

```bash
# 绑定已审批的角色参考并设为主参考
aianim shot-reference-bind SHOT_ID REF_ASSET_ID --usage identity --primary --weight 100

# 绑定风格辅助参考
aianim shot-reference-bind SHOT_ID STYLE_REF_ID --usage visual_style --weight 70

# 查看镜头参考
aianim shot-reference-list SHOT_ID

# 生成确定性的、仅含已审批资产的结构化上下文清单
aianim shot-reference-manifest SHOT_ID

# 更换主参考或解除关联
aianim shot-reference-set-primary SHOT_ID REF_ASSET_ID
aianim shot-reference-unbind SHOT_ID REF_ASSET_ID
```

Manifest 包含资产版本、SHA-256、项目内路径、标签和 metadata，并计算 fingerprint。Metadata 保持为结构化数据，不会被拼接或执行成模型指令。源资产保持只读。该清单为后续图像生成 Provider 提供可审计输入，但当前版本尚未自动将参考图像上传/注入真实 Provider 请求。


## V0.3.1：镜头参考图注入 AI 图像 Provider

AI 中间帧作业创建时，会把该 Shot 当前已审批的参考资产快照写入 SQLite。每次真正发起图像请求前，系统重新检查资产仍为 APPROVED、版本/路径/大小/SHA-256 与作业快照一致，参考文件位于当前项目的 assets/references/ 内且无符号链接；变化、归档、修订或损坏都会阻断作业，不会悄悄退回到只用端点帧。

默认最多注入 4 张 Shot 参考图，连同起始/结束关键帧，单次请求最多 6 张图片。可在 config.json 的 image_generation.max_shot_references 设置 0–4。Provider 使用重复的 image_field_name multipart 字段提交图片；服务端必须支持多图输入，否则应使用适配该服务的专用 Provider。生成帧的 JSON sidecar 与审计事件记录参考资产 ID、类别/用途、优先级、权重、版本、哈希和 manifest fingerprint。参考 metadata 只保存为结构化来源数据，不会拼接进提示词。

该功能使用模拟 Provider 完成自动化测试；真实 Provider 是否支持多张 image[] 输入、如何区分端点帧与设定图、生成结果是否保持角色/场景一致，仍须对实际服务端点和代表性素材进行人工验收。真实联网调用可能产生费用，CI 不发送 API 请求。


## V0.3.2：Shot 逐帧视觉连续性审计

新增只读命令 \`aianim shot-continuity-audit <shot_id>\`，对 Shot 已登记帧按帧号排序，计算相邻帧的感知哈希距离与缩放灰度像素平均差异。报告会标记疑似重复帧、疑似突变、缺失帧、登记尺寸与实际尺寸不一致，并返回逐帧对比数据，供动画师复核。

示例：

\`\`\`bash
aianim shot-continuity-audit sht_xxx
aianim shot-continuity-audit sht_xxx --duplicate-distance 2 --abrupt-threshold 0.40
\`\`\`

这是一项图像层面的启发式审计，不理解角色语义、动作意图、镜头切换或剧情。故意的切镜、闪白、快速动作可能被标记为突变；相似背景也可能让不同姿势显得相似。报告不会自动删帧、改帧或阻断导出。需要安装 \`.[images]\`（Pillow）。阈值可按项目素材校准。


## 质量审查工作流（V0.3.3）

连续性审计可以把疑似重复帧、画面突变、缺失帧、尺寸不匹配和越界帧登记为持久化人工审查项。审查项支持人工接受、驳回、解决或豁免，并记录审查人、说明和历史。自动检测只生成候选，不会自动批准或修改任何帧，也不代表角色身份/动作语义理解。

```bash
# 为镜头生成待人工复核候选
aianim --root ./workspace quality-review-create SHOT_ID

# 查看待审查项
aianim --root ./workspace quality-review-list --shot-id SHOT_ID --status OPEN

# 记录人工决定（REJECTED / WAIVED 必须填写说明）
aianim --root ./workspace quality-review-decide FINDING_ID ACCEPTED --reviewer "Animator"
aianim --root ./workspace quality-review-decide FINDING_ID REJECTED --reviewer "Animator" --note "Intentional held frame"

# 查看审查历史
aianim --root ./workspace quality-review-history FINDING_ID
```


## 时序亮度闪烁候选检测（V0.3.4）

Shot 连续性审计新增三帧时序亮度检查：当中间帧亮度显著偏离前后两帧、且前后两帧亮度相近时，生成疑似孤立亮度闪烁候选。该结果使用 32×32 灰度采样均值，属于启发式信号，不判断闪光是否符合剧情，也不覆盖色彩闪烁、局部区域闪烁或语义运动。所有候选进入人工审查队列，不会自动修改或拒绝帧。

```bash
# 连续性审计并设置闪烁阈值（默认 0.20，允许 0.05–0.80）
aianim --root ./workspace shot-continuity-audit SHOT_ID --flicker-threshold 0.20

# 同时生成重复帧、突变、缺帧、尺寸异常及亮度闪烁的人工审查项
aianim --root ./workspace quality-review-create SHOT_ID --flicker-threshold 0.20
```


## V0.3.5 — 颜色漂移与局部闪烁候选

在 V0.3.4 全局亮度闪烁检测基础上，增加两类可解释候选：

- **颜色漂移**：比较相邻帧 32×32 采样图的 RGB 通道均值，去除中性灰度分量后计算色度变化，降低纯灰阶亮度变化造成的误报。
- **局部闪烁**：把画面采样为 4×4 区域，比较连续三帧的区域亮度；仅当少于半数区域出现孤立尖峰时报告局部闪烁，避免与全局闪白重复。

```bash
# 阈值默认：颜色漂移 0.18、局部亮度尖峰 0.22
aianim --root ./workspace shot-continuity-audit SHOT_ID \
  --color-drift-threshold 0.18 --local-flicker-threshold 0.22

aianim --root ./workspace quality-review-create SHOT_ID \
  --color-drift-threshold 0.18 --local-flicker-threshold 0.22
```

新增候选会进入持久化人工审核队列（`POSSIBLE_COLOR_DRIFT`、`POSSIBLE_LOCALIZED_FLICKER`）。检测仍是全帧均值和粗网格启发式，不理解调色意图、对象身份或运动补偿；局部运动、遮挡、镜头切换及有意调色可能造成误报/漏报。所有检测只读，不修改画面。


## V0.3.6 — 参考图驱动的外观一致性候选（首阶段）

新增可替换的视觉描述器接口，以及内置 builtin-color-layout-v1 轻量描述器。系统将 Shot 已绑定且仍处于 APPROVED 状态的角色、道具和视觉风格主参考，与 Shot 登记帧逐帧比较；超过阈值时生成带帧号、参考资产 ID/版本/SHA-256、描述器版本和归一化距离的人工审核候选。

使用示例：

    aianim --root ./workspace quality-review-visual-create SHOT_ID
    aianim --root ./workspace quality-review-visual-create SHOT_ID --threshold 0.18 --max-frames 300
    aianim --root ./workspace quality-review-list --shot-id SHOT_ID --status OPEN

内置描述器由 4×4 RGB 空间采样和 RGB 直方图构成，输出 0–1 归一化特征，并以平均绝对距离形成候选。它只能发现颜色与粗略布局差异，不能识别角色身份、服装语义、姿势或道具类别，也可能受光照、镜头、裁切、背景与动画动作影响。候选不代表错误，不会自动批准、驳回或修改帧/参考资产。仅使用主参考，场景环境参考暂不参与该项比较。

描述器接口允许后续接入本地/远端 embedding provider；当前没有内置或调用语义视觉模型，也不发送网络请求。需要安装 Pillow：python -m pip install -e ".[images]"。真实素材阈值校准及语义模型验收仍待后续阶段。


## V0.3.7 — 可选 HTTP 语义视觉 Embedding Provider

在 V0.3.6 可替换描述器接口上新增通用 HTTP 图像向量适配器。它采用明确的 JSON 图像输入协议（model、input.type=image、MIME 和 Base64 图像数据）以及 data[0].embedding 响应结构。该适配器不是对仅支持文本的通用 Embeddings API 的兼容承诺；本地或远端服务须实现文档中的图像输入契约。

**默认仍使用本地 builtin 描述器，不发送网络请求。** 使用 HTTP Provider 时，必须同时指定端点、模型并显式添加 --allow-network-upload。本次审计中的每张已选参考图和每张待审帧都会被上传到配置端点；远端处理可能产生费用，也可能涉及素材出域，使用前应确认服务商的数据保留和隐私条款。

```bash
# 可选：把 API Key 放在环境变量中，不写入命令、配置文件或仓库
# Windows PowerShell
$env:AIANIM_VISUAL_EMBEDDING_API_KEY = "your-key"
# Linux
export AIANIM_VISUAL_EMBEDDING_API_KEY="your-key"
# 显式启用网络上传；端点可填写服务根路径，程序自动补 /embeddings
aianim --root ./workspace quality-review-visual-create SHOT_ID \
  --provider http-embedding \
  --endpoint https://vision.example/v1 \
  --model your-image-embedding-model \
  --api-key-env AIANIM_VISUAL_EMBEDDING_API_KEY \
  --timeout 30 --max-frames 100 --threshold 0.18 \
  --allow-network-upload
```

HTTP Provider 安全边界：外部 HTTP 端点强制 HTTPS；明文 HTTP 仅允许 loopback（localhost/127.0.0.1/::1）；拒绝 URL 用户名/密码、查询参数、重定向和非图像 MIME；单图最大 8 MiB、响应最大 4 MiB、超时 1–120 秒；错误不回显 URL、密钥或响应体。请求 ID、模型标识、参考/帧 SHA-256、Provider 版本与比较距离会进入候选证据。Embedding 使用归一化余弦距离（0–1），不同模型的阈值不可直接互换，需要真实素材校准。

CI 仅使用模拟 HTTP 响应，不访问真实服务、不上传用户素材、不需要 API Key。真实模型兼容性、模型语义质量、数据保留政策和生产阈值仍须人工验收。

## V0.3.8 — 场景/环境参考连续性候选

视觉参考审计现在也纳入 Shot 绑定的 APPROVED 场景（environment）参考。每种用途仍沿用统一选择策略：优先选择该用途的主参考；没有主参考时选择排序靠前的一张。角色、道具、风格和场景环境分别生成对应候选，场景背景偏差标记为 POSSIBLE_SCENE_ENVIRONMENT_DRIFT。

```bash
# 对角色、道具、风格和场景环境参考生成视觉差异候选
aianim --root ./workspace quality-review-visual-create SHOT_ID --threshold 0.22

# 将候选写入人工审核队列，查看场景环境候选
aianim --root ./workspace quality-review-list --shot-id SHOT_ID --status OPEN
```

环境候选使用同一 Provider 和归一化距离阈值；它只表示相对所选参考图的视觉差异，不判断背景变化是否符合镜头运动、景深、光照、天气或剧情意图。多视角环境参考仍需明确设置主参考；误报/漏报由动画师人工复核。自动检测不会自动接受、拒绝、修改或删除任何帧/参考资产。

## V0.3.9 — 外部姿势关键点连续性审核（开发中）

本阶段不从像素自动推断人体姿势，而是消费外部姿势估计器或人工标注生成的 sidecar JSON，检测相邻帧关键点突变，以及三帧中间帧偏离首尾插值的局部抖动。候选进入现有人工审核队列，不会自动判错或修改帧。

每张帧图旁放置一个 sidecar 文件，例如 frame_0001.png.pose.json：

```json
{
  "schema_version": 1,
  "provider": "your-pose-estimator",
  "model_version": "model-2026-12",
  "frame_sha256": "64-character-lowercase-sha256-of-the-exact-frame",
  "keypoints": {
    "nose": {"x": 0.50, "y": 0.12, "confidence": 0.98},
    "left_shoulder": {"x": 0.40, "y": 0.28, "confidence": 0.93},
    "right_shoulder": {"x": 0.60, "y": 0.28, "confidence": 0.94},
    "hip": {"x": 0.50, "y": 0.60, "confidence": 0.91}
  }
}
```

x/y 为相对于画面宽高归一化到 0–1 的坐标；confidence 也必须在 0–1。sidecar 必须绑定当前帧的 SHA-256，防止帧图更新后误用旧姿势标注。provider/model_version 在同一 Shot 中必须一致。

命令示例：

    aianim --root ./workspace pose-continuity-audit SHOT_ID --jump-threshold 0.25 --jitter-threshold 0.12
    aianim --root ./workspace quality-review-pose-create SHOT_ID --min-confidence 0.25 --min-common-keypoints 4

限制：每个 sidecar 最大 1 MiB、每帧最多 256 个关键点、帧图最大 100 MiB。缺少 sidecar 的帧会列入 missing_sidecar_frames，不会推测关键点。快速动作、遮挡、镜头切换和有意姿势变化可能触发候选；这不是动作语义理解，也不包含内置姿势估计模型。CI 使用合成 sidecar，不调用真实 pose 服务。


## V0.4.0 — 跨镜头连续性参考配置（已合并）

可将一个已配置 Shot 的已批准角色、场景、道具和风格参考捕获为项目级连续性配置，并复用于同项目其他 Shot。配置只保存参考资产关联，不复制或修改原始素材；资产被归档后会显示为不可用，应用时跳过。默认保留目标 Shot 已有主参考；只有显式指定 `--replace-primary` 才会替换/提升主参考。

```bash
# 从已配置 Shot 捕获一套可复用参考
aianim --root ./workspace continuity-profile-from-shot SHOT_ID "Main character continuity"

# 查看项目内的配置
aianim --root ./workspace continuity-profile-list PROJECT_ID
aianim --root ./workspace continuity-profile-show PROFILE_ID

# 应用到同项目的另一个 Shot；默认不覆盖现有主参考
aianim --root ./workspace continuity-profile-apply PROFILE_ID TARGET_SHOT_ID

# 明确允许替换配置中对应 usage 的主参考
aianim --root ./workspace continuity-profile-apply PROFILE_ID TARGET_SHOT_ID --replace-primary
```

配置仅复用已批准的项目内参考资产；跨项目应用、草稿资产、类别/用途不匹配会被拒绝。应用可重复执行，已绑定项不会重复创建。该功能不推断角色身份，也不自动判断不同镜头中的构图、动作或角色外观是否正确。


### V0.4.1 — 参考配置应用预览（已合并）

正式应用连续性参考配置前，可先查看只读变更预览：

```bash
aianim --root ./workspace continuity-profile-preview PROFILE_ID TARGET_SHOT_ID
# 查看允许替换主参考时的预览（不会实际修改）
aianim --root ./workspace continuity-profile-preview PROFILE_ID TARGET_SHOT_ID --replace-primary
```

预览列出待新增、待提升主参考、已存在、已归档/不可用项目和主参考冲突；不会写入 Shot 绑定或审计事件。确认预览后，再显式执行 `continuity-profile-apply`。
预览在显式 `--replace-primary` 模式下还会列出将被降级的目标主参考，避免只显示新主参考而隐藏被替换项。
undefined

## V0.4.2 — 连续性参考配置版本历史（已合并 PR #42）

每次创建连续性配置、添加/移除参考，以及引用资产被归档或修订时，系统都会记录一个带递增版本号的 JSON 快照。资产归档/修订与对应历史记录在同一数据库事务中提交。快照包含参考资产 ID、类别/用途、主参考标记、权重、备注，以及资产版本、SHA-256、大小和当时状态。历史记录可用于追溯，并在读取时校验快照 SHA-256。

```bash
# 查看配置的所有历史版本
aianim --root ./workspace continuity-profile-history PROFILE_ID

# 查看并校验指定版本的完整快照
aianim --root ./workspace continuity-profile-revision PROFILE_ID 2
```

版本快照用于追溯；当前支持只读差异比较和受校验的历史配置恢复。删除配置会按既有删除语义一并删除其版本历史。profile 参考条目的并发写入保护见 V0.5.0。


### V0.4.3 — 连续性参考配置历史差异（已合并 PR #43）

比较两个已保存版本前，系统会分别验证快照 SHA-256。差异按参考资产 ID 对齐，列出新增、移除及字段变化（例如版本号、SHA-256、状态、主参考标记、权重和备注），不修改任何配置或素材。

```bash
aianim --root ./workspace continuity-profile-diff PROFILE_ID 2 5
```

此命令只读，不提供恢复/回滚，也不会更改 Shot 绑定。


版本差异比较命令已在 PR #43 合并：

```bash
aianim --root ./workspace continuity-profile-diff PROFILE_ID 2 5
```

命令先验证两个历史快照的 SHA-256，再按参考资产 ID 输出新增、移除和字段级变化；不会修改配置、素材或 Shot 绑定。


连续性参考配置历史版本恢复（V0.4.4，已合并 PR #44）：

    aianim --root ./workspace continuity-profile-restore PROFILE_ID REVISION

恢复前会验证历史快照 SHA-256，并要求所有历史参考资产仍在同一项目、保持 APPROVED，且当前版本号与 SHA-256 和历史快照完全一致。恢复操作原子更新 profile 元数据与参考条目，并追加一个新的不可变 revision；不会覆盖旧历史、恢复旧资产文件或回滚 Shot 绑定。



## V0.5.0 — profile optimistic concurrency guard

Profile reference add/remove and revision restore accept an optional expected revision. The token is checked under SQLite's immediate write transaction before any mutation, preventing a stale caller from silently applying an operation against a newer profile state. Use `continuity-profile-history PROFILE_ID` to obtain the current revision and pass it with `--expected-revision N`:

```bash
aianim --root ./workspace continuity-profile-history PROFILE_ID
aianim --root ./workspace continuity-profile-add PROFILE_ID ASSET_ID --expected-revision 7
aianim --root ./workspace continuity-profile-remove PROFILE_ID ASSET_ID --expected-revision 8
aianim --root ./workspace continuity-profile-restore PROFILE_ID 3 --expected-revision 9
```

If the current revision differs, the operation is rejected before changing the profile. Reload the profile history and reconcile manually; the tool does not automatically replay stale edits. The flag is optional for backward compatibility, so concurrent workflows should always supply it. Real shared-workspace multi-operator acceptance remains pending.


## V0.6.0 Desktop workbench

Install with `python -m pip install -e .`, then run `aianim-workbench --root ./workspace` (or `python -m studio.workbench --root ./workspace`). The Tkinter workbench shows project, shot, frame batch, task, asset, frame and open review data. It provides audited project pause/takeover/release controls and human review accept/reject/resolve actions; rejection requires a note. The GUI does not automatically modify frames or assets.


## V0.7.0 — Image quality candidates

Run `aianim --root ./workspace image-quality-audit ./frames/*.png` to flag possible blank or blurry images for human review. Thresholds can be set with `--blank-stddev-threshold` (0–32, default 2) and `--blur-edge-threshold` (0–128, default 4). The audit is heuristic and read-only: it does not modify files or decide whether a frame is acceptable. It requires the Pillow images extra and enforces 100 MiB per image and 100 megapixels.


## V1.0 release preflight

Run `aianim --root ./workspace project-preflight PROJECT_ID` before packaging or handing off a project. The read-only report checks SQLite integrity and foreign keys, blocked project/task states, missing or hash-mismatched assets, missing declared Shot frames, missing frame files, and unresolved quality-review candidates. ERROR items fail `passed`; WARNING items require human attention. It does not modify the project or claim that external applications have been tested.


## V1.0 project release archive

Export a project directory as a verified ZIP with a SHA-256 file manifest using `aianim --root ./workspace project-export PROJECT_ID ./release/project.zip`. The exporter refuses symlinks and paths outside project storage, caps files/total source size, verifies ZIP CRC and every archived file hash, and atomically publishes only after verification. This packages project files and metadata; it does not render video or include the studio-wide SQLite database.


## FFmpeg Shot 渲染（V1.0.0）

使用 `render-shot <shot_id> <output.mp4>` 渲染 Shot 中登记的连续帧。可通过 `--ffmpeg-path` 指定 FFmpeg，通过 `--audio` 合成项目目录内的音轨（`.wav/.mp3/.aac/.m4a/.flac/.ogg/.opus`），通过 `--crf` 指定画质参数，通过 `--timeout` 设置最长渲染秒数。成功时生成输出视频和 `<输出文件>.report.json`，报告包含输出 SHA-256、音轨哈希、帧范围、尺寸、帧率、编码器及可用的 ffprobe 音视频流元数据。需要安装 FFmpeg；ffprobe 可选。


## 备份与恢复

`backup-create <archive.zip>` 将 SQLite 在线快照、Studio 配置和项目文件打包为带 SHA-256 manifest 的归档。`backup-restore <archive.zip> <new-directory>` 校验后恢复到新目录或空目录，不覆盖已有数据。备份应保存在 Studio 根目录之外。

## 安装

安装 Python 包：`python -m pip install ai-animation-studio`；隔离安装可用 `pipx install ai-animation-studio`。从源码构建 wheel 与 sdist：`python -m pip install build && python -m build`。Packages workflow 验证 Ubuntu 与 Windows 上的构建、元数据与 CLI 启动；macOS 不属于支持平台。


### V1.0.0 status

`SKILL.md`, CLI (`aianim` / `aianim-workbench`), FFmpeg/ffprobe Shot render (with optional project-scoped `--audio` and `--crf`), release preflight, verified project archive, studio backup/restore and installable wheel/sdist build (`1.0.0`) are implemented and verified by automated tests plus clean Windows FFmpeg & backup/restore verification. Real artwork aesthetic evaluation and Krita/OpenToonz/Blender GUI round-trip acceptance remain open for environments with those tools installed; see `docs/ACCEPTANCE.md` and `docs/HANDOVER.md`.


## Environment Bootstrap

```bash
aianim environment-check
aianim install-plan                 # read-only dry-run; no installation
aianim --root ./my-project venv-setup # inspect project-local .venv plan
aianim --root ./my-project venv-setup --apply # explicit project-local setup
aianim --root ./my-project venv-setup --apply --with-signatures # install optional signature verification support
aianim verify-artifact tool.zip provenance.json --trusted-source-host downloads.example.org # offline source/hash verification
aianim approval-check install-item.json approval-record.json # review completeness only; never authorizes installation
aianim install-execution-plan install-item.json command.json # guarded execution plan only; never executes
```


**Guarded installation execution planning:** `aianim install-execution-plan <item.json> <command.json> --timeout 1800` builds a dry-run plan with a 30-minute per-command timeout ceiling. It never runs the installer. Actual execution remains behind the application-owned trusted approval verifier.


**Post-install verification:** `aianim verify-installation ffmpeg --expected-version 7.1` performs a read-only version check and deterministic null-render smoke test. Supported tools: FFmpeg, ffprobe, Blender, Krita and OpenToonz. GUI tools without a documented headless smoke contract are reported as version-only, not fully verified.


**Alternative production routes:** `aianim alternative-routes opentoonz --quality-floor preserve` probes the local tool inventory automatically and proposes a user-approved route only when required capabilities are covered. Use repeated `--available-tool` arguments to override the detected inventory explicitly. Use `--quality-floor allow_reduced` or `allow_deferred` only when reduced capability or deferred delivery is explicitly acceptable. No tool is installed or switched automatically; AI video-generation fallback is prohibited.


### Unified Production Task Engine (V2-1735 implementation candidate)

The default worker lease is 1,800 seconds (30 minutes), and heartbeats can extend a live lease. The unified task API provides worker-owned execution leases, bounded retries, heartbeats, resumable JSON checkpoints, cancellation requests and append-only audit events. The existing `task-create/task-update` API remains available through a compatibility adapter.

```bash
# Create a typed production task
aianim --root ./workspace production-task-create PROJECT_ID "Render shot 01" --task-type RENDER --max-attempts 3

# List and inspect canonical tasks. A listing is one page of at most 200 tasks:
# keep raising --offset while a full page comes back, or narrow with --lease-owner.
aianim --root ./workspace production-task-list --project-id PROJECT_ID
aianim --root ./workspace production-task-list --project-id PROJECT_ID --offset 200
aianim --root ./workspace production-task-list --project-id PROJECT_ID --status RUNNING --lease-owner worker-01
aianim --root ./workspace production-task-show TASK_ID

# Claim, checkpoint and heartbeat from a worker
aianim --root ./workspace production-task-claim-next PROJECT_ID worker-01 --lease-seconds 1800
# Or claim a known task ID
# aianim --root ./workspace production-task-claim TASK_ID worker-01 --lease-seconds 1800
aianim --root ./workspace production-task-checkpoint TASK_ID worker-01 45 --data '{"frame":108}'
aianim --root ./workspace production-task-heartbeat TASK_ID worker-01 --lease-seconds 1800
aianim --root ./workspace production-task-finish TASK_ID worker-01 COMPLETED --deliverable renders/shot-01.mp4
aianim --root ./workspace production-task-ack-cancel TASK_ID worker-01

# Request cancellation, bounded retry, or recover an expired worker lease
aianim --root ./workspace production-task-cancel TASK_ID
aianim --root ./workspace production-task-retry TASK_ID
aianim --root ./workspace production-task-resume-expired TASK_ID
```

FrameOps job reads and Inbetween job snapshots lazily register/synchronize their status with canonical task records. Their specialized frame-level checkpoints remain authoritative; do not create another generic queue.

Multi-process claiming and lease fences rely on SQLite file locks, so they are guaranteed only when the Studio database is on a local volume. A database on a network share, mapped network drive or virtual-machine shared folder is detected, reported as `multi_process_leases_guaranteed: false` and logged once as a `network_storage_warning` event; it is not blocked.

`python tests/manual/acceptance_task_engine.py` runs the real-workstation acceptance that CI cannot: concurrent priority claiming across worker processes, lease ownership against a non-owner process, wall-clock lease expiry and recovery, and the one-time upgrade migration of a large legacy `tasks` table.


### V2.0.0 Core Architecture & Real Windows Tool Integration (2026-12-24)

- **Krita & Blender adapters**: `create_ora_template` now orders OpenRaster layers top-to-bottom (`Sketch` → `Ink` → `Color`), verified with Krita 5.3.5 CLI export. `studio/blender.py` adds `blender-check`, `blender-inspect` (read-only `--disable-autoexec`), and `blender-render` (isolated working-copy PNG rendering), verified with Blender 5.3.1.
- **AI video prohibition**: `studio/video_policy.py` enforces `policy.ai_video_generation = "PROHIBITED"` across config loading, provider builders, and `ProductionTaskEngine`.
- **Unified V2 modules**:
  - `asset-library-*` (`studio/asset_library.py`): unified metadata, licensing/provenance, `USER_LOCKED` enforcement, append-only versions, and legacy sync.
  - `quality-pipeline-*` (`studio/quality_pipeline.py`): `TECHNICAL` / `VISUAL` / `ARTISTIC` tiers, recheck loop, hard-gate summary, and legacy sync.
  - `visual-style-*` (`studio/visual_style.py`): three-axis `style` / `technique` / `render_recipe` profiles.
  - `review-perspectives` / `script-score` (`studio/review_model.py`): four perspectives and five-dimension subjective script rubric.
  - `voice-*` (`studio/voice_production.py`): offline-first Voice Design, Import, Editing, and Sync integrated with `UnifiedAssetLibrary`.
- **OpenToonz**: still requires installation on a user machine for real GUI/scene round-trip acceptance.
