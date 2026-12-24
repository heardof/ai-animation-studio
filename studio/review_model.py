"""Four-perspective expert review & five-dimension script scoring model (V2-1739)."""
from __future__ import annotations

REVIEW_PERSPECTIVES = {
    "creative_director": "创意导演：统筹创意方向、主题表达、视觉统一性与受众契合度。",
    "screenwriter": "编剧专家：把关故事结构、角色弧光、冲突节奏与对白自然度。",
    "animation_director": "动画导演：评估镜头语言、表演张力、动作节奏与可制作性。",
    "audience": "观众评审：检验理解门槛、情绪共鸣、节奏拖沓与记忆点。",
}

SCRIPT_SCORE_DIMENSIONS = {
    "story_structure": 25,
    "character_arc": 20,
    "dialogue_voice": 20,
    "visual_storytelling": 20,
    "production_feasibility": 15,
}


def evaluate_script_scores(scores: dict, evidence_tags: dict | None = None,
                           reviewer_perspective: str = "screenwriter") -> dict:
    """Compute weighted five-dimension script evaluation with explicit subjectivity warning."""
    if reviewer_perspective not in REVIEW_PERSPECTIVES:
        raise ValueError(f"Unsupported review perspective: {reviewer_perspective}")
    normalized = {}
    for key in SCRIPT_SCORE_DIMENSIONS:
        raw = scores.get(key, 0)
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError(f"Score for {key} must be numeric")
        normalized[key] = max(0.0, min(100.0, float(raw)))
    total_weight = sum(SCRIPT_SCORE_DIMENSIONS.values())
    weighted = round(
        sum(normalized[k] * SCRIPT_SCORE_DIMENSIONS[k] for k in SCRIPT_SCORE_DIMENSIONS) / total_weight,
        2,
    )
    grade = "卓越" if weighted >= 95 else "优秀" if weighted >= 90 else "需要优化" if weighted >= 80 else "不合格"
    tags = evidence_tags or {}
    if not isinstance(tags, dict):
        raise ValueError("evidence_tags must be a JSON object")
    return {
        "reviewer_perspective": reviewer_perspective,
        "perspective_description": REVIEW_PERSPECTIVES[reviewer_perspective],
        "dimensions": SCRIPT_SCORE_DIMENSIONS,
        "scores": normalized,
        "evidence_tags": tags,
        "weighted_score": weighted,
        "grade": grade,
        "passed": weighted >= 80.0,
        "subjective": True,
        "note": "五维剧本评分为主观审校辅助工具，不得替代人工批准或硬性质量门禁。",
    }


def list_review_perspectives() -> list[dict]:
    """Return the four canonical review perspectives."""
    return [{"id": k, "description": v} for k, v in REVIEW_PERSPECTIVES.items()]
