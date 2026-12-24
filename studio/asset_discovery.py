"""Online Asset Discovery Provider Contract & Requirement Decomposer (Chapter 31).

Implements:
- V2-1852: Unified `AssetDiscoveryProvider` interface & capability declaration.
- V2-1853: Structured asset requirement decomposition from Brief/Scene/Shot/Sound specs.
- V2-1854: Deterministic multi-language, synonym, and format-aware query expansion.
- V2-1864: Cross-provider candidate deduplication and license-aware ranking.

Offline-safe by design: performs zero network requests and requires no external API keys.
Hard policy constraint: AI video generation assets/providers are strictly prohibited.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import re
from typing import Any

ASSET_KINDS = (
    "character",
    "scene",
    "prop",
    "motion",
    "texture",
    "hdri",
    "font",
    "graphic",
    "sfx",
    "music",
    "reference_image",
)

_PROHIBITED_TOKENS = (
    "text_to_video",
    "text-to-video",
    "image_to_video",
    "image-to-video",
    "video_to_video",
    "video-to-video",
    "ai_video",
    "ai-video",
    "sora",
    "runway",
    "kling",
    "veo",
    "pika",
    "luma",
    "hailuo",
)

_SYNONYMS: dict[str, tuple[str, ...]] = {
    "office": ("workspace", "corporate interior", "办公"),
    "lobby": ("reception", "entrance hall", "大堂"),
    "employee": ("office worker", "commuter", "员工"),
    "desk": ("workstation", "office table", "办公桌"),
    "chair": ("office chair", "seat", "椅子"),
    "turnstile": ("access gate", "security barrier", "门禁"),
    "morning": ("dawn", "daylight", "早晨"),
    "hdri": ("environment map", "equirectangular", "环境贴图"),
    "footsteps": ("walking foley", "shoe steps", "脚步声"),
    "ambient": ("room tone", "background atmosphere", "环境音"),
}

_FORMAT_DEFAULTS: dict[str, tuple[str, ...]] = {
    "character": ("glTF", "GLB", "FBX", "ORA", "PNG"),
    "scene": ("OpenUSD", "glTF", "GLB", "FBX"),
    "prop": ("glTF", "GLB", "FBX", "OBJ"),
    "motion": ("BVH", "FBX", "glTF"),
    "texture": ("PNG", "OpenEXR", "JPG"),
    "hdri": ("OpenEXR", "HDR"),
    "font": ("OTF", "TTF"),
    "graphic": ("SVG", "PNG"),
    "sfx": ("WAV", "FLAC"),
    "music": ("WAV", "FLAC"),
    "reference_image": ("PNG", "JPG"),
}


class AssetDiscoveryError(ValueError):
    """Raised on invalid discovery contracts, policy violations, or unapproved downloads."""


def assert_discovery_policy_safe(*values: str) -> None:
    combined = " ".join(str(v or "") for v in values).lower()
    for token in _PROHIBITED_TOKENS:
        if token in combined:
            raise AssetDiscoveryError(
                f"AI video generation token '{token}' is strictly prohibited in asset discovery."
            )


@dataclass(frozen=True)
class ProviderCapabilities:
    provider_id: str
    display_name: str
    supports_search: bool = True
    supports_download: bool = False
    requires_auth: bool = False
    supported_kinds: tuple[str, ...] = ("prop", "texture", "hdri")
    rate_limit_rpm: int = 30
    commercial_license_api: bool = False
    ai_video_allowed: bool = False

    def __post_init__(self) -> None:
        if self.ai_video_allowed:
            raise AssetDiscoveryError("ai_video_allowed must remain False under project policy.")
        assert_discovery_policy_safe(self.provider_id, self.display_name)
        bad = [k for k in self.supported_kinds if k not in ASSET_KINDS]
        if bad:
            raise AssetDiscoveryError(f"Unsupported asset kinds in capabilities: {bad}")
        if self.rate_limit_rpm < 1:
            raise AssetDiscoveryError("rate_limit_rpm must be >= 1")


@dataclass(frozen=True)
class AssetRequirement:
    req_id: str
    asset_kind: str
    description: str
    source_section: str
    priority: str = "NORMAL"
    target_formats: tuple[str, ...] = ()
    require_commercial: bool = True
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True)
class DiscoveryCandidate:
    provider_id: str
    external_id: str
    title: str
    asset_kind: str
    source_url: str
    author: str = ""
    license_name: str = ""
    commercial_use_allowed: bool | None = None
    paid_or_quota: bool = False
    formats: tuple[str, ...] = ()
    preview_url: str = ""

    def __post_init__(self) -> None:
        assert_discovery_policy_safe(self.provider_id, self.title, self.asset_kind, self.source_url)
        if not self.source_url.startswith("https://"):
            raise AssetDiscoveryError(f"source_url must use https://: {self.source_url}")
        if self.asset_kind not in ASSET_KINDS:
            raise AssetDiscoveryError(f"Invalid asset_kind: {self.asset_kind}")


class AssetDiscoveryProvider(ABC):
    """Unified contract for online asset discovery providers (V2-1852)."""

    @property
    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        """Return declared API capabilities and limits."""

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        """Return provider status without performing downloads or purchases."""

    @abstractmethod
    def search(self, query: str, filters: dict[str, Any] | None = None) -> list[DiscoveryCandidate]:
        """Search candidates matching query and optional filters."""

    @abstractmethod
    def get_asset(self, asset_id: str) -> DiscoveryCandidate:
        """Fetch full metadata for one external asset ID."""

    @abstractmethod
    def get_license(self, asset_id: str) -> dict[str, Any]:
        """Return source-verified license details for one asset."""

    @abstractmethod
    def get_preview(self, asset_id: str) -> dict[str, Any]:
        """Return preview URL/metadata without downloading the full production asset."""

    def download(self, asset_id: str, approval: dict[str, Any] | None = None) -> dict[str, Any]:
        """Guarded download hook: refuses execution without explicit user approval."""
        if not approval or not approval.get("approved_by"):
            raise AssetDiscoveryError("Explicit approval with 'approved_by' is required before download.")
        if not self.capabilities.supports_download:
            raise AssetDiscoveryError(f"Provider '{self.capabilities.provider_id}' does not support download.")
        raise NotImplementedError("Subclasses enabling downloads must implement quarantine-first download.")


def decompose_asset_requirements(spec: dict[str, Any]) -> list[AssetRequirement]:
    """Decompose Brief/Scene/Shot/Sound specs into structured AssetRequirement items (V2-1853)."""
    if not isinstance(spec, dict):
        raise AssetDiscoveryError("spec must be a dict")
    require_commercial = bool(spec.get("require_commercial", True))
    requirements: list[AssetRequirement] = []
    counter = 1

    def _add(kind: str, desc: str, source: str, priority: str = "NORMAL") -> None:
        nonlocal counter
        text = str(desc or "").strip()
        if not text:
            return
        assert_discovery_policy_safe(kind, text)
        norm_kind = kind if kind in ASSET_KINDS else "reference_image"
        tokens = tuple(dict.fromkeys(w for w in re.split(r"[\s,/;|]+", text.lower()) if len(w) >= 2))
        requirements.append(
            AssetRequirement(
                req_id=f"req_{counter:03d}",
                asset_kind=norm_kind,
                description=text,
                source_section=source,
                priority=priority,
                target_formats=_FORMAT_DEFAULTS.get(norm_kind, ("PNG",)),
                require_commercial=require_commercial,
                keywords=tokens,
            )
        )
        counter += 1

    for ch in spec.get("characters") or []:
        _add("character", ch, "characters", "HIGH")
    for sc in spec.get("scenes") or []:
        _add("scene", sc, "scenes", "HIGH")
        _add("hdri", f"{sc} lighting hdri", "scenes", "NORMAL")
    for prop in spec.get("props") or []:
        _add("prop", prop, "props", "NORMAL")
    for tex in spec.get("textures") or []:
        _add("texture", tex, "textures", "NORMAL")
    for mot in spec.get("motions") or []:
        _add("motion", mot, "motions", "NORMAL")
    for fnt in spec.get("fonts") or []:
        _add("font", fnt, "fonts", "LOW")
    for sfx in spec.get("sfx") or []:
        _add("sfx", sfx, "sound", "NORMAL")
    for mus in spec.get("music") or []:
        _add("music", mus, "sound", "NORMAL")

    return requirements


def expand_discovery_queries(req: AssetRequirement, *, max_queries: int = 6) -> list[str]:
    """Generate multi-language, synonym, and format-aware search queries (V2-1854)."""
    if max_queries < 1:
        raise AssetDiscoveryError("max_queries must be >= 1")
    queries: list[str] = [req.description]
    base_lower = req.description.lower()

    for key, syns in _SYNONYMS.items():
        if key in base_lower:
            for syn in syns:
                candidate = f"{syn} {req.asset_kind}"
                if candidate not in queries:
                    queries.append(candidate)
                if len(queries) >= max_queries:
                    return queries[:max_queries]

    for fmt in req.target_formats:
        q = f"{req.description} {fmt}"
        if q not in queries:
            queries.append(q)
        if len(queries) >= max_queries:
            return queries[:max_queries]

    return queries[:max_queries]


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def _candidate_score(cand: DiscoveryCandidate, *, require_commercial: bool = True, preferred_formats: tuple[str, ...] = ()) -> int:
    score = 0
    if cand.author:
        score += 10
    if cand.license_name:
        score += 15
    if require_commercial:
        if cand.commercial_use_allowed is True:
            score += 40
        elif cand.commercial_use_allowed is False:
            score -= 100
    if not cand.paid_or_quota:
        score += 20
    if cand.preview_url:
        score += 5
    if preferred_formats:
        pref = {f.lower() for f in preferred_formats}
        if any(f.lower() in pref for f in cand.formats):
            score += 15
    return score


def deduplicate_and_rank_candidates(
    candidates: list[DiscoveryCandidate],
    *,
    require_commercial: bool = True,
    preferred_formats: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Deduplicate multi-provider results and rank by license clarity & suitability (V2-1864)."""
    seen_keys: set[str] = set()
    unique: list[DiscoveryCandidate] = []
    duplicate_count = 0

    for cand in candidates:
        url_key = f"url:{_normalize_url(cand.source_url)}"
        meta_key = f"meta:{cand.asset_kind}:{cand.title.strip().lower()}:{cand.author.strip().lower()}"
        if url_key in seen_keys or (cand.author and meta_key in seen_keys):
            duplicate_count += 1
            continue
        seen_keys.add(url_key)
        if cand.author:
            seen_keys.add(meta_key)
        unique.append(cand)

    ranked = sorted(
        unique,
        key=lambda c: (
            -_candidate_score(c, require_commercial=require_commercial, preferred_formats=preferred_formats),
            c.provider_id,
            c.title.lower(),
        ),
    )
    return {
        "input_count": len(candidates),
        "unique_count": len(ranked),
        "duplicate_count": duplicate_count,
        "ranked": [
            {
                "provider_id": c.provider_id,
                "external_id": c.external_id,
                "title": c.title,
                "asset_kind": c.asset_kind,
                "source_url": c.source_url,
                "author": c.author,
                "license_name": c.license_name,
                "commercial_use_allowed": c.commercial_use_allowed,
                "paid_or_quota": c.paid_or_quota,
                "formats": list(c.formats),
                "score": _candidate_score(
                    c,
                    require_commercial=require_commercial,
                    preferred_formats=preferred_formats,
                ),
            }
            for c in ranked
        ],
    }


@dataclass
class StubAssetDiscoveryProvider(AssetDiscoveryProvider):
    """Offline in-memory provider used for unit tests and dry-run planning."""

    _caps: ProviderCapabilities
    _items: list[DiscoveryCandidate] = field(default_factory=list)

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._caps

    def health_check(self) -> dict[str, Any]:
        return {
            "provider_id": self._caps.provider_id,
            "status": "OK_OFFLINE_STUB",
            "requires_auth": self._caps.requires_auth,
            "network_accessed": False,
        }

    def search(self, query: str, filters: dict[str, Any] | None = None) -> list[DiscoveryCandidate]:
        assert_discovery_policy_safe(query)
        q = str(query or "").strip().lower()
        kind = (filters or {}).get("asset_kind")
        hits = []
        for item in self._items:
            if kind and item.asset_kind != kind:
                continue
            if not q or q in item.title.lower() or q in item.asset_kind.lower():
                hits.append(item)
        return hits

    def get_asset(self, asset_id: str) -> DiscoveryCandidate:
        for item in self._items:
            if item.external_id == asset_id:
                return item
        raise AssetDiscoveryError(f"Asset not found: {asset_id}")

    def get_license(self, asset_id: str) -> dict[str, Any]:
        item = self.get_asset(asset_id)
        return {
            "external_id": item.external_id,
            "author": item.author,
            "license_name": item.license_name,
            "commercial_use_allowed": item.commercial_use_allowed,
            "source_url": item.source_url,
        }

    def get_preview(self, asset_id: str) -> dict[str, Any]:
        item = self.get_asset(asset_id)
        return {
            "external_id": item.external_id,
            "preview_url": item.preview_url or item.source_url,
        }
