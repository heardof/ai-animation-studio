"""Zero-key public asset discovery adapters (Poly Haven, ambientCG, Openverse).

Implements the unified ``AssetDiscoveryProvider`` contract from
``studio.asset_discovery`` with:
- Strict ``https://`` scheme enforcement and host allowlisting.
- Sliding-window rate limiting to respect anonymous quotas and prevent bulk scraping.
- License filtering (CC0 commercial-safe, ``require_commercial`` rejecting ``-nc``).
- Hard AI video-generation prohibition via ``studio.video_policy.assert_ai_video_prohibited``
  and ``studio.asset_discovery.assert_discovery_policy_safe``.
- Pluggable HTTP JSON ``transport`` callable (defaults to stdlib ``urllib.request``)
  so all unit tests run 100% offline with zero external network calls.
"""
from __future__ import annotations

from collections import deque
import json
import threading
import time
from typing import Any, Callable
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen

from .asset_discovery import (
    ASSET_KINDS,
    AssetDiscoveryError,
    AssetDiscoveryProvider,
    DiscoveryCandidate,
    ProviderCapabilities,
    assert_discovery_policy_safe,
)
from .video_policy import PolicyViolationError, assert_ai_video_prohibited

DEFAULT_USER_AGENT = "AIAnimationStudio/2.0 (public-asset-adapter; https://github.com/heardof/ai-animation-studio)"
DEFAULT_TIMEOUT_SECONDS = 15.0
DEFAULT_MAX_RESPONSE_BYTES = 5 * 1024 * 1024

ALLOWED_HOSTS = frozenset({
    "api.polyhaven.com",
    "polyhaven.com",
    "ambientcg.com",
    "api.openverse.org",
})

JsonTransport = Callable[[str, dict[str, str], float], dict[str, Any]]


def _assert_policy_safe(*values: Any, context: str = "public_asset_adapter") -> None:
    """Enforce both Studio video_policy and asset_discovery policy guards."""
    for value in values:
        try:
            assert_ai_video_prohibited(value, context=context)
        except PolicyViolationError as exc:
            raise AssetDiscoveryError(str(exc)) from exc
        if isinstance(value, str):
            assert_discovery_policy_safe(value)


def validate_public_url(url: str, *, allowed_hosts: frozenset[str] = ALLOWED_HOSTS) -> str:
    """Validate URL uses https:// and targets an allowlisted public asset host."""
    cleaned = str(url or "").strip()
    _assert_policy_safe(cleaned, context="url")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        raise AssetDiscoveryError(f"Only https:// URLs are permitted, got: {cleaned}")
    host = (parsed.hostname or "").lower()
    if host not in allowed_hosts:
        raise AssetDiscoveryError(f"Host '{host}' is not in the public asset allowlist.")
    return cleaned


def is_license_allowed(
    license_name: str,
    *,
    require_commercial: bool = True,
    allow_attribution: bool = True,
) -> tuple[bool, bool, str]:
    """Evaluate a license string.

    Returns ``(allowed, attribution_required, normalized_license)``.
    """
    raw = str(license_name or "").strip().lower()
    if not raw:
        return (False if require_commercial else True, False, "")

    if "cc0" in raw or "public domain" in raw or raw in ("pdm", "cc0-1.0", "cc0 1.0"):
        return (True, False, "CC0-1.0")

    is_non_commercial = (
        "by-nc" in raw
        or "nc-" in raw
        or raw in ("nc", "by-nc-sa", "by-nc-nd")
        or "non-commercial" in raw
        or "noncommercial" in raw
    )
    if require_commercial and is_non_commercial:
        return (False, True, license_name.strip())

    attribution_required = any(tok in raw for tok in ("by", "cc-by", "cc by", "attribution"))
    if attribution_required and not allow_attribution:
        return (False, True, license_name.strip())

    if "cc" in raw or raw in ("by", "by-sa", "by-nd"):
        return (True, attribution_required, license_name.strip())

    return (False if require_commercial else True, attribution_required, license_name.strip())


def filter_candidates_by_license(
    candidates: list[DiscoveryCandidate],
    *,
    require_commercial: bool = True,
    allow_attribution: bool = True,
) -> list[DiscoveryCandidate]:
    """Filter discovery candidates against commercial/attribution license rules."""
    kept: list[DiscoveryCandidate] = []
    for cand in candidates:
        allowed, _attr, _norm = is_license_allowed(
            cand.license_name,
            require_commercial=require_commercial,
            allow_attribution=allow_attribution,
        )
        if not allowed:
            continue
        if require_commercial and cand.commercial_use_allowed is False:
            continue
        kept.append(cand)
    return kept


class RateLimiter:
    """Thread-safe sliding-window rate limiter (requests per minute)."""

    def __init__(self, max_per_minute: int, *, clock: Callable[[], float] = time.monotonic):
        if max_per_minute < 1:
            raise AssetDiscoveryError("max_per_minute must be >= 1")
        self.max_per_minute = max_per_minute
        self._clock = clock
        self._events: deque[float] = deque()
        self._lock = threading.Lock()

    def _prune(self, now_ts: float) -> None:
        cutoff = now_ts - 60.0
        while self._events and self._events[0] <= cutoff:
            self._events.popleft()

    def acquire(self, *, block: bool = False) -> None:
        """Record one request slot or raise ``AssetDiscoveryError`` if quota is exceeded."""
        with self._lock:
            now_ts = self._clock()
            self._prune(now_ts)
            if len(self._events) >= self.max_per_minute:
                if not block:
                    raise AssetDiscoveryError(
                        f"Rate limit exceeded ({self.max_per_minute} requests/minute). "
                        "Bulk scraping is disabled."
                    )
                wait_seconds = max(0.0, 60.0 - (now_ts - self._events[0]))
                if wait_seconds > 0:
                    time.sleep(wait_seconds)
                now_ts = self._clock()
                self._prune(now_ts)
            self._events.append(now_ts)

    def remaining(self) -> int:
        with self._lock:
            self._prune(self._clock())
            return max(0, self.max_per_minute - len(self._events))


def default_json_transport(
    url: str,
    headers: dict[str, str],
    timeout: float,
    *,
    max_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
) -> dict[str, Any]:
    """Perform a bounded HTTPS GET and return parsed JSON."""
    safe_url = validate_public_url(url)
    req = Request(safe_url, headers=headers, method="GET")
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 - scheme and host validated above
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise AssetDiscoveryError(f"Response exceeded {max_bytes} bytes limit for {safe_url}")
    payload = json.loads(data.decode("utf-8"))
    if not isinstance(payload, dict):
        raise AssetDiscoveryError("Expected JSON object response from public asset endpoint.")
    return payload


class _BasePublicProvider(AssetDiscoveryProvider):
    """Shared HTTPS, rate-limit, policy, and pluggable transport logic."""

    allowed_hosts: frozenset[str] = ALLOWED_HOSTS

    def __init__(
        self,
        *,
        transport: JsonTransport | None = None,
        rate_limiter: RateLimiter | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        if timeout <= 0:
            raise AssetDiscoveryError("timeout must be > 0")
        self._transport: JsonTransport = transport or default_json_transport
        self._rate_limiter = rate_limiter or RateLimiter(self.capabilities.rate_limit_rpm)
        self._timeout = timeout
        self._user_agent = user_agent

    def _get_json(self, url: str) -> dict[str, Any]:
        safe_url = validate_public_url(url, allowed_hosts=self.allowed_hosts)
        self._rate_limiter.acquire(block=False)
        headers = {
            "Accept": "application/json",
            "User-Agent": self._user_agent,
        }
        payload = self._transport(safe_url, headers, self._timeout)
        if not isinstance(payload, dict):
            raise AssetDiscoveryError(f"Provider '{self.capabilities.provider_id}' returned non-dict payload.")
        return payload

    def health_check(self) -> dict[str, Any]:
        caps = self.capabilities
        return {
            "provider_id": caps.provider_id,
            "display_name": caps.display_name,
            "status": "READY",
            "requires_auth": caps.requires_auth,
            "supports_download": caps.supports_download,
            "rate_limit_rpm": caps.rate_limit_rpm,
            "remaining_rpm": self._rate_limiter.remaining(),
            "ai_video_allowed": caps.ai_video_allowed,
        }


class PolyHavenProvider(_BasePublicProvider):
    """Poly Haven CC0 public API adapter (zero API key required)."""

    allowed_hosts = frozenset({"api.polyhaven.com", "polyhaven.com"})
    _TYPE_TO_KIND = {
        0: "hdri",
        1: "texture",
        2: "prop",
    }
    _KIND_TO_TYPE = {
        "hdri": "hdris",
        "texture": "textures",
        "prop": "models",
        "scene": "models",
    }

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id="poly_haven",
            display_name="Poly Haven (CC0)",
            supports_search=True,
            supports_download=False,
            requires_auth=False,
            supported_kinds=("hdri", "texture", "prop", "scene"),
            rate_limit_rpm=60,
            commercial_license_api=True,
            ai_video_allowed=False,
        )

    def search(self, query: str, filters: dict[str, Any] | None = None) -> list[DiscoveryCandidate]:
        q = str(query or "").strip().lower()
        _assert_policy_safe(q, filters or {}, context="poly_haven.search")
        opts = filters or {}
        asset_kind = str(opts.get("asset_kind") or "").strip().lower()
        limit = max(1, min(int(opts.get("limit", 20)), 50))
        params: dict[str, str] = {}
        if asset_kind in self._KIND_TO_TYPE:
            params["t"] = self._KIND_TO_TYPE[asset_kind]
        url = "https://api.polyhaven.com/assets"
        if params:
            url = f"{url}?{urlencode(params)}"
        data = self._get_json(url)
        candidates: list[DiscoveryCandidate] = []
        for asset_id, meta in data.items():
            if not isinstance(meta, dict):
                continue
            title = str(meta.get("name") or asset_id)
            tags = " ".join(str(t) for t in (meta.get("tags") or []))
            categories = " ".join(str(c) for c in (meta.get("categories") or []))
            haystack = f"{asset_id} {title} {tags} {categories}".lower()
            if q and q not in haystack:
                continue
            resolved_kind = self._TYPE_TO_KIND.get(meta.get("type"), asset_kind or "prop")
            if resolved_kind not in ASSET_KINDS:
                resolved_kind = "prop"
            authors = meta.get("authors")
            author_str = ", ".join(authors.keys()) if isinstance(authors, dict) else str(authors or "")
            formats = ("HDR", "EXR") if resolved_kind == "hdri" else ("PNG", "JPG") if resolved_kind == "texture" else ("BLEND", "GLTF")
            candidates.append(
                DiscoveryCandidate(
                    provider_id="poly_haven",
                    external_id=str(asset_id),
                    title=title,
                    asset_kind=resolved_kind,
                    source_url=f"https://polyhaven.com/a/{quote(str(asset_id), safe='_-')}",
                    author=author_str,
                    license_name="CC0-1.0",
                    commercial_use_allowed=True,
                    paid_or_quota=False,
                    formats=formats,
                    preview_url=f"https://polyhaven.com/a/{quote(str(asset_id), safe='_-')}",
                )
            )
            if len(candidates) >= limit:
                break
        return candidates

    def get_asset(self, asset_id: str) -> DiscoveryCandidate:
        aid = str(asset_id or "").strip()
        if not aid:
            raise AssetDiscoveryError("asset_id is required")
        _assert_policy_safe(aid, context="poly_haven.get_asset")
        info = self._get_json(f"https://api.polyhaven.com/info/{quote(aid, safe='_-')}")
        resolved_kind = self._TYPE_TO_KIND.get(info.get("type"), "prop")
        authors = info.get("authors")
        author_str = ", ".join(authors.keys()) if isinstance(authors, dict) else str(authors or "")
        return DiscoveryCandidate(
            provider_id="poly_haven",
            external_id=aid,
            title=str(info.get("name") or aid),
            asset_kind=resolved_kind,
            source_url=f"https://polyhaven.com/a/{quote(aid, safe='_-')}",
            author=author_str,
            license_name="CC0-1.0",
            commercial_use_allowed=True,
            paid_or_quota=False,
            formats=("HDR", "EXR") if resolved_kind == "hdri" else ("PNG", "JPG") if resolved_kind == "texture" else ("BLEND", "GLTF"),
            preview_url=f"https://polyhaven.com/a/{quote(aid, safe='_-')}",
        )

    def get_license(self, asset_id: str) -> dict[str, Any]:
        aid = str(asset_id or "").strip()
        _assert_policy_safe(aid, context="poly_haven.get_license")
        return {
            "provider_id": "poly_haven",
            "asset_id": aid,
            "license_name": "CC0-1.0",
            "commercial_use_allowed": True,
            "attribution_required": False,
            "modification_allowed": True,
            "redistribution_allowed": True,
            "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        }

    def get_preview(self, asset_id: str) -> dict[str, Any]:
        aid = str(asset_id or "").strip()
        _assert_policy_safe(aid, context="poly_haven.get_preview")
        return {
            "provider_id": "poly_haven",
            "asset_id": aid,
            "preview_url": f"https://polyhaven.com/a/{quote(aid, safe='_-')}",
            "download_performed": False,
        }


class AmbientCGProvider(_BasePublicProvider):
    """ambientCG CC0 public API adapter (zero API key required)."""

    allowed_hosts = frozenset({"ambientcg.com"})
    _TYPE_TO_KIND = {
        "material": "texture",
        "decal": "texture",
        "atlas": "texture",
        "hdri": "hdri",
        "3dmodel": "prop",
    }

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id="ambientcg",
            display_name="ambientCG (CC0)",
            supports_search=True,
            supports_download=False,
            requires_auth=False,
            supported_kinds=("texture", "hdri", "prop"),
            rate_limit_rpm=30,
            commercial_license_api=True,
            ai_video_allowed=False,
        )

    def search(self, query: str, filters: dict[str, Any] | None = None) -> list[DiscoveryCandidate]:
        q = str(query or "").strip()
        _assert_policy_safe(q, filters or {}, context="ambientcg.search")
        opts = filters or {}
        limit = max(1, min(int(opts.get("limit", 20)), 50))
        params: dict[str, str | int] = {"q": q, "limit": limit, "include": "displayData,downloadData"}
        if opts.get("type"):
            params["type"] = str(opts["type"])
        data = self._get_json(f"https://ambientcg.com/api/v2/full_json?{urlencode(params)}")
        found_assets = data.get("foundAssets") or []
        candidates: list[DiscoveryCandidate] = []
        for entry in found_assets:
            if not isinstance(entry, dict):
                continue
            aid = str(entry.get("assetId") or "").strip()
            if not aid:
                continue
            data_type = str(entry.get("dataType") or "Material").lower()
            kind = self._TYPE_TO_KIND.get(data_type, "texture")
            preview_map = entry.get("previewImage") or {}
            preview_url = ""
            if isinstance(preview_map, dict):
                for key in ("512-PNG", "256-PNG", "1024-PNG", "128-PNG"):
                    if preview_map.get(key):
                        preview_url = str(preview_map[key])
                        break
            candidates.append(
                DiscoveryCandidate(
                    provider_id="ambientcg",
                    external_id=aid,
                    title=str(entry.get("displayName") or aid),
                    asset_kind=kind,
                    source_url=f"https://ambientcg.com/view?id={quote(aid, safe='_-')}",
                    author="ambientCG",
                    license_name="CC0-1.0",
                    commercial_use_allowed=True,
                    paid_or_quota=False,
                    formats=("PNG", "JPG") if kind == "texture" else ("EXR", "HDR") if kind == "hdri" else ("GLB", "OBJ"),
                    preview_url=preview_url,
                )
            )
        return candidates

    def get_asset(self, asset_id: str) -> DiscoveryCandidate:
        aid = str(asset_id or "").strip()
        if not aid:
            raise AssetDiscoveryError("asset_id is required")
        _assert_policy_safe(aid, context="ambientcg.get_asset")
        data = self._get_json(f"https://ambientcg.com/api/v2/full_json?{urlencode({'id': aid, 'include': 'displayData'})}")
        found = data.get("foundAssets") or []
        if not found:
            raise AssetDiscoveryError(f"ambientCG asset not found: {aid}")
        entry = found[0]
        data_type = str(entry.get("dataType") or "Material").lower()
        kind = self._TYPE_TO_KIND.get(data_type, "texture")
        return DiscoveryCandidate(
            provider_id="ambientcg",
            external_id=aid,
            title=str(entry.get("displayName") or aid),
            asset_kind=kind,
            source_url=f"https://ambientcg.com/view?id={quote(aid, safe='_-')}",
            author="ambientCG",
            license_name="CC0-1.0",
            commercial_use_allowed=True,
            paid_or_quota=False,
            formats=("PNG", "JPG") if kind == "texture" else ("EXR", "HDR") if kind == "hdri" else ("GLB", "OBJ"),
        )

    def get_license(self, asset_id: str) -> dict[str, Any]:
        aid = str(asset_id or "").strip()
        _assert_policy_safe(aid, context="ambientcg.get_license")
        return {
            "provider_id": "ambientcg",
            "asset_id": aid,
            "license_name": "CC0-1.0",
            "commercial_use_allowed": True,
            "attribution_required": False,
            "modification_allowed": True,
            "redistribution_allowed": True,
            "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        }

    def get_preview(self, asset_id: str) -> dict[str, Any]:
        aid = str(asset_id or "").strip()
        _assert_policy_safe(aid, context="ambientcg.get_preview")
        return {
            "provider_id": "ambientcg",
            "asset_id": aid,
            "preview_url": f"https://ambientcg.com/view?id={quote(aid, safe='_-')}",
            "download_performed": False,
        }


class OpenverseProvider(_BasePublicProvider):
    """Openverse anonymous API v1 adapter (zero API key required; rate & page capped)."""

    allowed_hosts = frozenset({"api.openverse.org"})
    MAX_ANON_PAGE_SIZE = 20
    MAX_ANON_PAGES = 12

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_id="openverse",
            display_name="Openverse (CC0 / CC Anonymous)",
            supports_search=True,
            supports_download=False,
            requires_auth=False,
            supported_kinds=("reference_image", "graphic", "sfx", "music"),
            rate_limit_rpm=100,
            commercial_license_api=True,
            ai_video_allowed=False,
        )

    def _endpoint_for_kind(self, asset_kind: str) -> tuple[str, str]:
        kind = str(asset_kind or "reference_image").strip().lower()
        if kind in ("sfx", "music"):
            return ("https://api.openverse.org/v1/audio/", kind)
        if kind == "graphic":
            return ("https://api.openverse.org/v1/images/", "graphic")
        return ("https://api.openverse.org/v1/images/", "reference_image")

    def search(self, query: str, filters: dict[str, Any] | None = None) -> list[DiscoveryCandidate]:
        q = str(query or "").strip()
        _assert_policy_safe(q, filters or {}, context="openverse.search")
        opts = filters or {}
        endpoint, resolved_kind = self._endpoint_for_kind(str(opts.get("asset_kind") or "reference_image"))
        page = max(1, min(int(opts.get("page", 1)), self.MAX_ANON_PAGES))
        page_size = max(1, min(int(opts.get("page_size", 20)), self.MAX_ANON_PAGE_SIZE))
        require_commercial = bool(opts.get("require_commercial", True))
        allow_attribution = bool(opts.get("allow_attribution", True))
        params: dict[str, str | int] = {
            "q": q,
            "page": page,
            "page_size": page_size,
        }
        if opts.get("license"):
            params["license"] = str(opts["license"])
        elif require_commercial:
            params["license_type"] = "commercial"
        data = self._get_json(f"{endpoint}?{urlencode(params)}")
        results = data.get("results") or []
        candidates: list[DiscoveryCandidate] = []
        for entry in results:
            if not isinstance(entry, dict):
                continue
            eid = str(entry.get("id") or "").strip()
            src_url = str(entry.get("foreign_landing_url") or entry.get("url") or "").strip()
            if not eid or not src_url.startswith("https://"):
                continue
            lic = str(entry.get("license") or "").strip()
            lic_ver = str(entry.get("license_version") or "").strip()
            lic_full = f"CC {lic.upper()} {lic_ver}".strip() if lic and not lic.lower().startswith("cc") else lic
            allowed, _attr, norm_lic = is_license_allowed(
                lic_full,
                require_commercial=require_commercial,
                allow_attribution=allow_attribution,
            )
            if not allowed:
                continue
            fmt = str(entry.get("filetype") or "").upper()
            formats = (fmt,) if fmt else (("WAV", "MP3") if resolved_kind in ("sfx", "music") else ("PNG", "JPG"))
            candidates.append(
                DiscoveryCandidate(
                    provider_id="openverse",
                    external_id=eid,
                    title=str(entry.get("title") or eid),
                    asset_kind=resolved_kind,
                    source_url=src_url,
                    author=str(entry.get("creator") or ""),
                    license_name=norm_lic,
                    commercial_use_allowed=True if require_commercial else None,
                    paid_or_quota=False,
                    formats=formats,
                    preview_url=str(entry.get("thumbnail") or ""),
                )
            )
        return candidates

    def get_asset(self, asset_id: str) -> DiscoveryCandidate:
        aid = str(asset_id or "").strip()
        if not aid:
            raise AssetDiscoveryError("asset_id is required")
        _assert_policy_safe(aid, context="openverse.get_asset")
        entry = self._get_json(f"https://api.openverse.org/v1/images/{quote(aid, safe='-_')}/")
        src_url = str(entry.get("foreign_landing_url") or entry.get("url") or "").strip()
        lic = str(entry.get("license") or "").strip()
        lic_ver = str(entry.get("license_version") or "").strip()
        lic_full = f"CC {lic.upper()} {lic_ver}".strip() if lic and not lic.lower().startswith("cc") else lic
        allowed, _attr, norm_lic = is_license_allowed(lic_full, require_commercial=True)
        return DiscoveryCandidate(
            provider_id="openverse",
            external_id=aid,
            title=str(entry.get("title") or aid),
            asset_kind="reference_image",
            source_url=src_url,
            author=str(entry.get("creator") or ""),
            license_name=norm_lic,
            commercial_use_allowed=allowed,
            paid_or_quota=False,
            preview_url=str(entry.get("thumbnail") or ""),
        )

    def get_license(self, asset_id: str) -> dict[str, Any]:
        cand = self.get_asset(asset_id)
        allowed, attr_req, norm_lic = is_license_allowed(cand.license_name, require_commercial=True)
        return {
            "provider_id": "openverse",
            "asset_id": cand.external_id,
            "license_name": norm_lic,
            "commercial_use_allowed": allowed,
            "attribution_required": attr_req,
            "source_url": cand.source_url,
        }

    def get_preview(self, asset_id: str) -> dict[str, Any]:
        cand = self.get_asset(asset_id)
        return {
            "provider_id": "openverse",
            "asset_id": cand.external_id,
            "preview_url": cand.preview_url or cand.source_url,
            "download_performed": False,
        }


def create_default_public_providers(
    *,
    transport: JsonTransport | None = None,
) -> dict[str, AssetDiscoveryProvider]:
    """Return all zero-key public asset providers keyed by provider_id."""
    return {
        "poly_haven": PolyHavenProvider(transport=transport),
        "ambientcg": AmbientCGProvider(transport=transport),
        "openverse": OpenverseProvider(transport=transport),
    }
