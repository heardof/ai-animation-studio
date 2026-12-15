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
