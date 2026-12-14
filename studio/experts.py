from __future__ import annotations
from .util import uid, now

DEFAULT_EXPERTS = [
 ("director", "AI 总导演", "维护项目目标、拆分任务、审批交付和汇报风险。"),
 ("writer", "首席编剧", "负责故事结构、剧本、对白和情绪节奏。"),
 ("storyboard", "分镜导演", "负责镜头表、分镜说明和镜头连续性。"),
 ("art", "美术指导", "负责角色、场景、道具和视觉规范。"),
 ("camera", "摄影指导", "负责景别、构图、机位、透视和运镜设计。"),
 ("animator", "动画师", "负责关键帧、中间帧、动作节奏和帧序列。"),
 ("color", "色彩指导", "负责色板、光影和色彩连续性。"),
 ("tools", "工具工程师", "负责外部工具检测、适配器和真实执行记录。"),
 ("quality", "质量评审员", "负责缺陷识别、证据记录和复审。")
]

def register_defaults(db):
    added=[]
    with db.connect() as con:
        for role,name,instructions in DEFAULT_EXPERTS:
            exists=con.execute("SELECT id FROM experts WHERE role=?",(role,)).fetchone()
            if not exists:
                eid=uid("exp")
                con.execute("INSERT INTO experts(id,role,name,enabled,instructions,created_at) VALUES(?,?,?,?,?,?)",
                    (eid,role,name,1,instructions,now()))
                added.append(name)
    return added

def list_experts(db):
    return db.rows("SELECT id,role,name,enabled,instructions,created_at FROM experts ORDER BY role")
