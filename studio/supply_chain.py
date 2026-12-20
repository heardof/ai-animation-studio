"""Offline verification of artifact provenance, SHA-256 and optional signatures.

This module never downloads, installs or executes artifacts. Trusted source hosts
and optional Ed25519 public keys must be supplied out-of-band by the caller.
"""
from __future__ import annotations

import base64
import binascii
import hmac
import json
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .util import sha256_file


def _source_host(source_url):
    if not isinstance(source_url, str) or not source_url:
        raise ValueError("Manifest source_url is required")
    parsed = urlsplit(source_url)
    if parsed.scheme.lower() != "https":
        raise ValueError("Artifact source must use HTTPS")
    if not parsed.hostname or parsed.username is not None or parsed.password is not None:
        raise ValueError("Artifact source URL must have a hostname and no embedded credentials")
    if parsed.port not in (None, 443):
        raise ValueError("Artifact source URL must use the default HTTPS port")
    if parsed.fragment:
        raise ValueError("Artifact source URL must not contain a fragment")
    return parsed.hostname.rstrip(".").lower()


def _safe_source_url(source_url):
    parsed = urlsplit(source_url)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "[REDACTED]" if parsed.query else "", ""))


def _manifest_digest(manifest):
    digest = manifest.get("sha256")
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError("Manifest sha256 must contain exactly 64 hexadecimal characters")
    try:
        bytes.fromhex(digest)
    except ValueError as exc:
        raise ValueError("Manifest sha256 must be hexadecimal") from exc
    return digest.lower()


def _verify_ed25519(signature_info, trusted_public_key, signed_payload):
    if not isinstance(signature_info, dict):
        raise ValueError("Manifest signature must be an object")
    if signature_info.get("algorithm") != "ed25519":
        raise ValueError("Only Ed25519 artifact signatures are supported")
    encoded = signature_info.get("value_base64")
    if not isinstance(encoded, str) or not encoded:
        raise ValueError("Manifest signature value_base64 is required")
    try:
        signature = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Manifest signature is not valid base64") from exc
    if len(signature) != 64:
        raise ValueError("Ed25519 signature must be exactly 64 bytes")
    if not isinstance(trusted_public_key, bytes) or len(trusted_public_key) != 32:
        raise ValueError("A separately trusted 32-byte Ed25519 public key is required")
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:
        return "UNAVAILABLE"
    try:
        Ed25519PublicKey.from_public_bytes(trusted_public_key).verify(
            signature, signed_payload
        )
    except Exception:
        return "INVALID"
    return "VERIFIED"


def verify_artifact(
    artifact_path,
    manifest,
    trusted_source_hosts,
    trusted_public_key=None,
    signature_required=False,
):
    """Verify a local artifact against an externally trusted manifest.

    The signature, when present, covers canonical JSON metadata including the
    artifact name, version, source URL and SHA-256 digest. The Ed25519 public
    key is deliberately not read from the manifest.
    """
    report = {
        "schema_version": "1.0",
        "verification_type": "offline_artifact_provenance",
        "status": "FAILED",
        "source_verified": False,
        "source_host_allowed": False,
        "publisher_signature_verified": False,
        "hash_verified": False,
        "signature_status": "NOT_CHECKED",
        "installation_performed": False,
        "network_accessed": False,
        "artifact_executed": False,
        "ai_video_generation": "PROHIBITED",
    }
    try:
        if not isinstance(manifest, dict):
            raise ValueError("Manifest must be a JSON object")
        name = manifest.get("name")
        version = manifest.get("version")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Manifest name is required")
        if not isinstance(version, str) or not version.strip():
            raise ValueError("Manifest version is required")
        host = _source_host(manifest.get("source_url"))
        trusted_hosts = {
            str(item).strip().rstrip(".").lower()
            for item in (trusted_source_hosts or [])
            if isinstance(item, str) and str(item).strip()
        }
        if host not in trusted_hosts:
            raise ValueError("Artifact source host is not in the caller's trusted host allowlist")
        report.update({
            "artifact_name": name,
            "artifact_version": version,
            "source_url": _safe_source_url(manifest["source_url"]),
            "source_host": host,
            "source_host_allowed": True,
        })
        expected = _manifest_digest(manifest)
        path = Path(artifact_path).expanduser()
        if path.is_symlink():
            raise ValueError("Refusing to hash a symlinked artifact")
        if not path.exists() or not path.is_file():
            raise ValueError("Artifact path must be an existing regular file")
        actual = sha256_file(path)
        report.update({
            "artifact_path": str(path.resolve()),
            "expected_sha256": expected,
            "actual_sha256": actual,
            "hash_verified": hmac.compare_digest(expected, actual),
        })
        if not report["hash_verified"]:
            raise ValueError("Artifact SHA-256 does not match the trusted manifest")
        signature_info = manifest.get("signature")
        if signature_info is None:
            report["signature_status"] = "REQUIRED_BUT_MISSING" if signature_required else "NOT_PROVIDED"
            if signature_required:
                raise ValueError("A signature is required but the manifest does not provide one")
            report["status"] = "HASH_VERIFIED_UNSIGNED"
            report["warning"] = "Hash matches the supplied manifest; publisher/source authenticity is not established without a trusted signature."
            return report
        signed_payload = json.dumps({
            "name": name,
            "version": version,
            "source_url": manifest["source_url"],
            "sha256": expected,
        }, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        signature_status = _verify_ed25519(signature_info, trusted_public_key, signed_payload)
        report["signature_status"] = signature_status
        if signature_status == "UNAVAILABLE":
            raise ValueError("Ed25519 verification is unavailable; install/use the approved cryptography runtime before trusting signatures")
        if signature_status != "VERIFIED":
            raise ValueError("Artifact signature verification failed")
        report["source_verified"] = True
        report["publisher_signature_verified"] = True
        report["status"] = "VERIFIED"
        return report
    except (OSError, TypeError, ValueError) as exc:
        report["error"] = str(exc)
        return report
