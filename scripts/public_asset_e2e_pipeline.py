"""Zero-key public asset E2E pipeline: discover -> license check -> quarantine -> Blender import.

Targets V2-1886 and V2-1891 using only free public CC0 APIs (Poly Haven).
Outputs to D:\\ai-animation-studio-output\\public_asset_e2e (via scripts._output_dir).
Strictly prohibits AI video generation and credentialed/commercial APIs.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

from _output_dir import get_output_root

USER_AGENT = "ai-animation-studio/2.0 (zero-key public asset e2e)"
BLENDER_EXE = Path(r"D:\360\Blender\blender.exe")
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
ALLOWED_HOSTS = {"api.polyhaven.com", "dl.polyhaven.org"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_https_allowed(url: str) -> None:
    if not url.startswith("https://"):
        raise ValueError(f"Only https:// URLs allowed: {url}")
    host = url.split("/", 3)[2].lower()
    if host not in ALLOWED_HOSTS:
        raise ValueError(f"Host not in allowlist: {host}")


def _http_get_json(url: str, timeout: int = 20) -> dict[str, Any]:
    _check_https_allowed(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(url: str, dest: Path, timeout: int = 45) -> int:
    _check_https_allowed(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    total = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as out:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_DOWNLOAD_BYTES:
                raise ValueError(f"Download exceeded safety cap ({MAX_DOWNLOAD_BYTES} bytes)")
            out.write(chunk)
    return total


def pick_small_cc0_hdri() -> tuple[str, str, dict[str, Any]]:
    print("[1/4] Querying Poly Haven CC0 HDRI catalog...", flush=True)
    catalog = _http_get_json("https://api.polyhaven.com/assets?t=hdris")
    candidates = sorted(catalog.keys())
    for asset_id in candidates[:15]:
        files = _http_get_json(f"https://api.polyhaven.com/files/{asset_id}")
        hdri_1k = files.get("hdri", {}).get("1k", {}).get("hdr", {})
        url = hdri_1k.get("url")
        size = int(hdri_1k.get("size") or 0)
        if isinstance(url, str) and url.startswith("https://") and 0 < size <= MAX_DOWNLOAD_BYTES:
            return asset_id, url, catalog[asset_id]
    raise RuntimeError("No suitable 1k CC0 HDRI found within safety cap")


def main() -> None:
    out_dir = get_output_root() / "public_asset_e2e"
    quarantine_dir = out_dir / "quarantine"
    approved_dir = out_dir / "approved"
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    approved_dir.mkdir(parents=True, exist_ok=True)

    asset_id, dl_url, meta = pick_small_cc0_hdri()
    q_path = quarantine_dir / f"{asset_id}_1k.hdr"
    print(f"[2/4] Downloading {asset_id} (1k HDR) to quarantine...", flush=True)
    byte_count = _download_file(dl_url, q_path)
    header = q_path.read_bytes()[:12]
    is_valid_hdr = header.startswith(b"#?RADIANCE") or header.startswith(b"#?RGBE")
    if not is_valid_hdr:
        raise ValueError(f"Quarantine check failed: invalid Radiance HDR magic {header!r}")

    sha256 = _sha256_file(q_path)
    approved_path = approved_dir / q_path.name
    shutil.copy2(q_path, approved_path)
    provenance = {
        "asset_id": asset_id,
        "provider": "poly_haven",
        "license": "CC0-1.0",
        "commercial_use": True,
        "attribution_required": False,
        "source_url": f"https://polyhaven.com/a/{asset_id}",
        "download_url": dl_url,
        "bytes": byte_count,
        "sha256": sha256,
        "quarantine_magic_ok": is_valid_hdr,
        "title": meta.get("name", asset_id),
        "authors": meta.get("authors", {}),
    }
    prov_path = approved_dir / "asset_provenance.json"
    prov_path.write_text(json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf-8")

    print("[3/4] Importing approved CC0 HDRI into Blender 5.3.1 headless...", flush=True)
    blend_script = Path(__file__).resolve().parent / "blender_import_hdri_check.py"
    blend_out = out_dir / "polyhaven_hdri_e2e.blend"
    png_out = out_dir / "polyhaven_hdri_e2e.png"
    proc = subprocess.run(
        [
            str(BLENDER_EXE),
            "--background",
            "--factory-startup",
            "--python",
            str(blend_script),
            "--",
            str(approved_path),
            str(blend_out),
            str(png_out),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    print("[4/4] Writing E2E manifest...", flush=True)
    manifest = {
        "ai_video_generation": "PROHIBITED",
        "status": "TEST_PASSED" if (proc.returncode == 0 and blend_out.exists() and png_out.exists()) else "FAILED",
        "output_dir": str(out_dir),
        "asset_provenance": provenance,
        "blender_exit_code": proc.returncode,
        "blend_file": str(blend_out),
        "blend_bytes": blend_out.stat().st_size if blend_out.exists() else 0,
        "render_png": str(png_out),
        "render_bytes": png_out.stat().st_size if png_out.exists() else 0,
        "render_sha256": _sha256_file(png_out) if png_out.exists() else "",
        "reuse_targets": ["blender", "provenance_json_catalog"],
    }
    manifest_path = out_dir / "public_asset_e2e_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    if manifest["status"] != "TEST_PASSED":
        print(proc.stderr[-800:])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
