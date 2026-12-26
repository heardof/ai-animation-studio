"""Asset metadata, multi-factor ranking, provenance snapshots & derived-asset ledger (Chapter 31).

Covers:
- V2-1863: Canonical candidate metadata model (preview, source, author, format, license).
- V2-1865: Multi-factor weighted ranking (relevance/quality/format/style/editability/cost/compat).
- V2-1868: Immutable source/license snapshot, attribution, intended use & grant scope record.
- V2-1878: Temp-import -> preview -> save -> reopen -> formal asset library registration workflow.
- V2-1879: Derived transformation ledger (style_adapt/mesh_optimize/rig_retarget/layer_split_2d).
- V2-1884: Retrieval source-accuracy & license human spot-check benchmark evaluator.

Pure stdlib, offline-safe, zero external credentials. Enforces ai_video_generation = PROHIBITED.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse


RANKING_WEIGHTS: dict[str, float] = {
    "visual_relevance": 0.25,
    "quality": 0.15,
    "format_fit": 0.15,
    "style_fit": 0.15,
    "editability": 0.10,
    "cost_efficiency": 0.10,
    "compatibility": 0.10,
}

TEMP_IMPORT_STATES = ("TEMP_IMPORTED", "PREVIEWED", "SAVED", "REOPENED", "REGISTERED")
DERIVATION_OPS = ("style_adapt", "mesh_optimize", "rig_retarget", "layer_split_2d")
PROHIBITED_TOKENS = ("text_to_video", "image_to_video", "video_to_video", "sora", "runway", "kling", "veo")


class ProvenanceWorkflowError(ValueError):
    """Raised when metadata, provenance, temp-import, or derivation rules are violated."""


def _assert_safe_text(text: str, label: str) -> None:
    low = str(text or "").lower()
    for tok in PROHIBITED_TOKENS:
        if tok in low:
            raise ProvenanceWorkflowError(f"Prohibited AI video token {tok!r} in {label}")


@dataclass(frozen=True)
class AssetCandidateMetadata:
    """Canonical candidate metadata model (V2-1863)."""

    provider_id: str
    external_id: str
    title: str
    source_url: str
    author: str
    license_name: str
    formats: tuple[str, ...]
    preview_url: str = ""
    cost_usd: float = 0.0
    tags: tuple[str, ...] = ()
    extra: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _assert_safe_text(self.title, "title")
        _assert_safe_text(self.source_url, "source_url")
        if not self.provider_id.strip() or not self.external_id.strip():
            raise ProvenanceWorkflowError("provider_id and external_id are required")
        parsed = urlparse(self.source_url)
        if parsed.scheme.lower() != "https" or not parsed.netloc:
            raise ProvenanceWorkflowError("source_url must use https")
        if self.preview_url:
            p_prev = urlparse(self.preview_url)
            if p_prev.scheme.lower() != "https" or not p_prev.netloc:
                raise ProvenanceWorkflowError("preview_url must use https")
        if not self.formats:
            raise ProvenanceWorkflowError("At least one format is required")
        if self.cost_usd < 0.0:
            raise ProvenanceWorkflowError("cost_usd cannot be negative")


def score_and_rank_candidates(
    items: Sequence[Mapping[str, Any]],
    *,
    weights: Mapping[str, float] | None = None,
) -> list[dict[str, Any]]:
    """Multi-factor weighted ranking over 7 canonical quality/fit dimensions (V2-1865)."""
    w = dict(RANKING_WEIGHTS if weights is None else weights)
    total_w = sum(float(v) for v in w.values())
    if total_w <= 0:
        raise ProvenanceWorkflowError("Ranking weights must sum to a positive number")

    scored: list[dict[str, Any]] = []
    for item in items:
        _assert_safe_text(str(item.get("title", "")), "item.title")
        factors = dict(item.get("factors") or {})
        weighted_sum = 0.0
        breakdown: dict[str, float] = {}
        for key, weight in w.items():
            val = float(factors.get(key, 0.0))
            if not (0.0 <= val <= 10.0):
                raise ProvenanceWorkflowError(f"Factor {key!r} must be within 0..10, got {val}")
            breakdown[key] = val
            weighted_sum += val * float(weight)
        final_score = round((weighted_sum / total_w) * 10.0, 2)
        scored.append({
            "external_id": str(item.get("external_id", "")),
            "title": str(item.get("title", "")),
            "score": final_score,
            "factors": breakdown,
            "ai_video_generation": "PROHIBITED",
        })
    scored.sort(key=lambda x: (-x["score"], x["external_id"]))
    return scored


def create_provenance_snapshot(
    candidate: AssetCandidateMetadata,
    *,
    attribution_text: str,
    intended_use: str,
    grant_scope: Mapping[str, Any],
    captured_at: str,
) -> dict[str, Any]:
    """Create an immutable, SHA-256 hashed source/license snapshot (V2-1868)."""
    if not str(intended_use or "").strip():
        raise ProvenanceWorkflowError("intended_use is required")
    body = {
        "provider_id": candidate.provider_id,
        "external_id": candidate.external_id,
        "title": candidate.title,
        "source_url": candidate.source_url,
        "author": candidate.author,
        "license_name": candidate.license_name,
        "formats": list(candidate.formats),
        "attribution_text": str(attribution_text or "").strip(),
        "intended_use": intended_use.strip(),
        "grant_scope": dict(grant_scope),
        "captured_at": str(captured_at).strip(),
        "ai_video_generation": "PROHIBITED",
    }
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return {**body, "snapshot_sha256": digest}


def advance_temp_import_stage(
    current_stage: str,
    target_stage: str,
    *,
    asset_id: str,
    evidence_note: str = "",
) -> dict[str, Any]:
    """Enforce sequential temp-import -> preview -> save -> reopen -> register flow (V2-1878)."""
    cur = str(current_stage or "").strip().upper()
    tgt = str(target_stage or "").strip().upper()
    if cur not in TEMP_IMPORT_STATES or tgt not in TEMP_IMPORT_STATES:
        raise ProvenanceWorkflowError(f"States must be within {TEMP_IMPORT_STATES}")
    cur_idx = TEMP_IMPORT_STATES.index(cur)
    tgt_idx = TEMP_IMPORT_STATES.index(tgt)
    if tgt_idx != cur_idx + 1:
        raise ProvenanceWorkflowError(f"Must advance strictly one step at a time: {cur} -> {tgt} rejected")
    if tgt == "REGISTERED" and not str(evidence_note or "").strip():
        raise ProvenanceWorkflowError("evidence_note is required to register asset formally")
    return {
        "asset_id": str(asset_id).strip(),
        "previous_stage": cur,
        "current_stage": tgt,
        "evidence_note": str(evidence_note or "").strip(),
        "ai_video_generation": "PROHIBITED",
    }


def record_derived_transformation(
    *,
    parent_asset_id: str,
    parent_snapshot_sha256: str,
    derived_asset_id: str,
    operation: str,
    tool_used: str,
    parameters: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Record derived asset transform preserving parent provenance chain (V2-1879)."""
    op = str(operation or "").strip().lower()
    if op not in DERIVATION_OPS:
        raise ProvenanceWorkflowError(f"Unsupported derivation op {operation!r}; expected {DERIVATION_OPS}")
    if not str(parent_asset_id).strip() or not str(derived_asset_id).strip():
        raise ProvenanceWorkflowError("parent_asset_id and derived_asset_id are required")
    if len(str(parent_snapshot_sha256).strip()) < 16:
        raise ProvenanceWorkflowError("parent_snapshot_sha256 must be a valid hash prefix or full SHA-256")
    _assert_safe_text(tool_used, "tool_used")
    return {
        "parent_asset_id": parent_asset_id.strip(),
        "parent_snapshot_sha256": parent_snapshot_sha256.strip(),
        "derived_asset_id": derived_asset_id.strip(),
        "operation": op,
        "tool_used": tool_used.strip(),
        "parameters": dict(parameters or {}),
        "ai_video_generation": "PROHIBITED",
    }


def evaluate_spot_check_benchmark(
    samples: Sequence[Mapping[str, Any]],
    *,
    min_source_accuracy: float = 0.95,
    min_license_accuracy: float = 0.98,
) -> dict[str, Any]:
    """Evaluate human spot-check benchmark for source & license accuracy (V2-1884)."""
    if not samples:
        raise ProvenanceWorkflowError("At least one human spot-check sample is required")
    total = len(samples)
    src_ok = sum(1 for s in samples if bool(s.get("source_accurate", False)))
    lic_ok = sum(1 for s in samples if bool(s.get("license_accurate", False)))
    src_acc = round(src_ok / total, 4)
    lic_acc = round(lic_ok / total, 4)
    passed = (src_acc >= min_source_accuracy) and (lic_acc >= min_license_accuracy)
    return {
        "sample_count": total,
        "source_accuracy": src_acc,
        "license_accuracy": lic_acc,
        "min_source_accuracy": min_source_accuracy,
        "min_license_accuracy": min_license_accuracy,
        "passed": passed,
    }
