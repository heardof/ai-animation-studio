"""V2.0.0 Phase 0 baseline audit, ADR template & traceability contracts (V2-0001..V2-0010).

Provides stdlib-only governance helpers for:
- Live module/test inventory scanning across studio/ and tests/.
- Standardized feature status classification.
- Common ID, timestamp, status, and error-code schema validation.
- Evidence tier hierarchy (MOCK < INTEGRATION < REAL_SOFTWARE < REAL_MODEL).
- Requirements traceability matrix & ADR Markdown template generator.
- Hard policy: ai_video_generation = "PROHIBITED".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence, Tuple


POLICY_AI_VIDEO = "PROHIBITED"

STATUS_CLASSIFICATIONS: Tuple[str, ...] = (
    "IMPLEMENTED",
    "PARTIAL",
    "PLANNED",
    "BLOCKED",
    "NEEDS_REAL_WORLD_TEST",
)

TEST_EVIDENCE_TIERS: Tuple[str, ...] = (
    "MOCK",
    "INTEGRATION",
    "REAL_SOFTWARE",
    "REAL_MODEL",
)

STANDARD_ERROR_CODES: Dict[str, str] = {
    "E_POLICY_FORBIDDEN": "Requested action violates hard policy (e.g. AI video generation).",
    "E_MISSING_PREREQ": "Required tool, file, or approved input is missing.",
    "E_INVALID_SCHEMA": "Payload failed contract validation.",
    "E_LOCKED_ASSET": "Cannot mutate USER_LOCKED asset or immutable approved revision.",
    "E_LICENSE_BLOCKED": "Asset or tool license/approval gate not satisfied.",
}

ID_PATTERN = re.compile(r"^[a-z][a-z0-9_:-]{2,63}$")


def validate_public_id(identifier: str) -> bool:
    """V2-0007: Validate canonical lowercase public ID format."""
    return bool(ID_PATTERN.match(identifier.strip()))


@dataclass(frozen=True)
class TraceabilityEntry:
    requirement_id: str
    module_name: str
    code_path: str
    test_path: str
    status: str
    evidence_tier: str
    notes: str = ""

    def __post_init__(self) -> None:
        if self.status not in STATUS_CLASSIFICATIONS:
            raise ValueError(f"Unsupported status: {self.status}")
        if self.evidence_tier not in TEST_EVIDENCE_TIERS:
            raise ValueError(f"Unsupported evidence tier: {self.evidence_tier}")


def scan_repo_inventory(repo_root: Path) -> Dict[str, object]:
    """V2-0002: Scan live studio/*.py and tests/test_*.py files on disk."""
    studio_dir = repo_root / "studio"
    tests_dir = repo_root / "tests"
    modules = sorted(p.name for p in studio_dir.glob("*.py") if p.name != "__init__.py") if studio_dir.is_dir() else []
    tests = sorted(p.name for p in tests_dir.glob("test_*.py")) if tests_dir.is_dir() else []
    return {
        "repo_root": str(repo_root),
        "studio_module_count": len(modules),
        "unit_test_file_count": len(tests),
        "studio_modules": tuple(modules),
        "unit_test_files": tuple(tests),
        "ai_video_generation": POLICY_AI_VIDEO,
    }


def render_adr_template(
    adr_id: str,
    title: str,
    context: str,
    decision: str,
    consequences: Sequence[str],
    *,
    status: str = "PROPOSED",
) -> str:
    """V2-0006: Generate a canonical Architecture Decision Record (ADR) template."""
    lines = [
        f"# ADR-{adr_id}: {title}",
        "",
        f"- **Status**: {status}",
        f"- **AI Video Policy**: {POLICY_AI_VIDEO}",
        "",
        "## Context",
        context.strip(),
        "",
        "## Decision",
        decision.strip(),
        "",
        "## Consequences",
    ]
    for item in consequences:
        lines.append(f"- {item}")
    return "\n".join(lines) + "\n"


def validate_module_boundaries() -> Dict[str, str]:
    """V2-0008 / V2-0009: Canonical single-owner service boundaries."""
    return {
        "task_queue_owner": "studio/task_engine.py",
        "asset_version_owner": "studio/asset_library.py",
        "quality_pipeline_owner": "studio/quality_pipeline.py",
        "visual_style_owner": "studio/visual_style.py",
        "video_policy_owner": "studio/video_policy.py",
        "db_migration_strategy": "additive_backward_compatible_only",
    }
