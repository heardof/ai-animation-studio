from __future__ import annotations
import json, re
from pathlib import Path
from .providers import build_provider, ProviderError
from .util import log_event, now

PIPELINE = [
    ("writer", "故事与剧本", "撰写故事梗概、角色目标、冲突、节奏和可制作的剧本。"),
    ("storyboard", "分镜设计", "基于剧本设计镜头序列、景别、机位、动作和镜头衔接。"),
    ("art", "美术设定", "建立角色、场景、道具的视觉设定与一致性约束。"),
    ("camera", "摄影与透视", "检查构图、透视、镜头运动和空间连续性。"),
    ("animator", "动画规划", "为镜头提出关键姿势、动作阶段、帧范围和逐帧制作说明；不得声称已生成图像。"),
    ("color", "色彩方案", "建立色彩脚本、色板、光影和镜头间色彩连续性。"),
    ("quality", "独立质量预审", "依据前序文本成果进行风险预审，列出待人工/视觉工具验证的项目。")
]

class DirectorRunner:
    def __init__(self, studio):
        self.studio = studio

    def run(self, project_id: str, goal: str, max_tokens: int = 1800):
        project = self.studio.db.one("SELECT * FROM projects WHERE id=?", (project_id,))
        if not project:
            raise ValueError("Project not found")
        if project["status"] in {"PAUSED", "USER_OVERRIDE", "CANCELLED"}:
            raise PermissionError("Project is paused, under user control, or cancelled")
        provider = build_provider(self.studio.config)
        root = self.studio.root / self.studio.config["projects_dir"] / project_id / "deliverables"
        root.mkdir(parents=True, exist_ok=True)
        context = f"项目名称：{project['name']}\n项目描述：{project['description']}\n用户目标：{goal}"
        results = []
        for role, label, instruction in PIPELINE:
            # Re-check user control before every expert handoff.
            current = self.studio.db.one("SELECT status FROM projects WHERE id=?", (project_id,))
            if current["status"] in {"PAUSED", "USER_OVERRIDE", "CANCELLED"}:
                results.append({"role": role, "status": "STOPPED_BY_USER_CONTROL"})
                break
            expert = self.studio.db.one("SELECT * FROM experts WHERE role=? AND enabled=1", (role,))
            if not expert:
                results.append({"role": role, "status": "BLOCKED", "reason": "expert disabled or missing"})
                break
            task = self.studio.create_task(project_id, f"{label}：{project['name']}", role,
                                           instruction, inputs={"goal": goal, "pipeline": "director-v0.1.1"})
            self.studio.update_task(task["id"], "RUNNING")
            messages = [
                {"role": "system", "content": f"你是 AI Animation Studio 的{expert['name']}。{expert['instructions']}\n本次职责：{instruction}\n必须输出可供下一岗位使用的结构化、具体成果。不要声称执行了未执行的绘图、渲染或文件操作。明确列出假设、风险和待验证项。"},
                {"role": "user", "content": context}
            ]
            try:
                output = provider.generate(messages, {"max_tokens": max_tokens})
                safe_role = re.sub(r"[^a-zA-Z0-9_-]", "_", role)
                path = root / f"{len(results)+1:02d}-{safe_role}.md"
                path.write_text(f"# {label}\n\n> 由模型生成；尚未经过人工批准。\n\n{output}\n", encoding="utf-8")
                self.studio.update_task(task["id"], "COMPLETED", str(path))
                context += f"\n\n## {label}交付\n{output}"
                results.append({"role": role, "status": "COMPLETED", "task_id": task["id"], "deliverable": str(path)})
            except Exception as exc:
                self.studio.update_task(task["id"], "BLOCKED", str(exc))
                results.append({"role": role, "status": "BLOCKED", "task_id": task["id"], "reason": str(exc)})
                break
        report = {"project_id": project_id, "goal": goal, "started_at": now(),
                  "pipeline": results, "completed_roles": sum(x["status"] == "COMPLETED" for x in results),
                  "total_roles": len(PIPELINE), "requires_human_review": True}
        report_path = root / "HANDOFF-REPORT.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        log_event(self.studio.db, "DIRECTOR", "director", "director_pipeline_finished",
                  "project", project_id, report)
        return report
