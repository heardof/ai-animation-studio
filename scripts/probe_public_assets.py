"""Live read-only probe for zero-key public asset adapters (Poly Haven, ambientCG, Openverse).

Performs strictly 1 small HTTPS GET query per provider (limit=3, page_size=3, zero downloads).
Writes output/public_assets_live_probe.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.public_asset_adapters import create_default_public_providers  # noqa: E402


def main() -> None:
    providers = create_default_public_providers()
    report: dict = {"ai_video_generation": "PROHIBITED", "providers": {}}

    queries = {
        "poly_haven": ("studio", {"asset_kind": "hdri", "limit": 3}),
        "ambientcg": ("wood", {"limit": 3}),
        "openverse": ("office", {"asset_kind": "reference_image", "page": 1, "page_size": 3, "require_commercial": True}),
    }

    for pid, (q, filters) in queries.items():
        prov = providers[pid]
        try:
            items = prov.search(q, filters)
            report["providers"][pid] = {
                "status": "TEST_PASSED" if items else "EMPTY",
                "count": len(items),
                "sample": [
                    {
                        "external_id": c.external_id,
                        "title": c.title,
                        "asset_kind": c.asset_kind,
                        "license_name": c.license_name,
                        "source_url": c.source_url,
                    }
                    for c in items
                ],
            }
        except Exception as exc:  # noqa: BLE001
            report["providers"][pid] = {
                "status": "FAILED",
                "error": f"{type(exc).__name__}: {exc}",
            }

    from _output_dir import get_output_root
    out_path = get_output_root() / "public_assets_live_probe.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote: {out_path}")
    for pid, info in report["providers"].items():
        print(f"  {pid}: {info['status']} (count={info.get('count', 0)})")


if __name__ == "__main__":
    main()
