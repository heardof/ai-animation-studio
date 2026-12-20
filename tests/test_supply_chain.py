import base64
import hashlib
import json

import pytest

from studio.supply_chain import verify_artifact


def _manifest(path, **overrides):
    values = {
        "name": "sample-tool",
        "version": "1.2.3",
        "source_url": "https://downloads.example.org/sample-tool-1.2.3.zip",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    values.update(overrides)
    return values


def test_hash_verification_is_offline_and_does_not_install(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"verified payload")
    result = verify_artifact(
        artifact, _manifest(artifact), ["downloads.example.org"]
    )
    assert result["status"] == "HASH_VERIFIED_UNSIGNED"
    assert result["source_host_allowed"] is True
    assert result["source_verified"] is False
    assert result["publisher_signature_verified"] is False
    assert result["hash_verified"] is True
    assert result["network_accessed"] is False
    assert result["installation_performed"] is False
    assert result["artifact_executed"] is False
    assert result["ai_video_generation"] == "PROHIBITED"


def test_hash_mismatch_fails_closed(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"actual")
    manifest = _manifest(artifact, sha256="0" * 64)
    result = verify_artifact(artifact, manifest, ["downloads.example.org"])
    assert result["status"] == "FAILED"
    assert result["hash_verified"] is False
    assert "SHA-256" in result["error"]


@pytest.mark.parametrize("source", [
    "http://downloads.example.org/file.zip",
    "https://user:password@downloads.example.org/file.zip",
    "https://downloads.example.org:8443/file.zip",
])
def test_unsafe_source_url_is_rejected(tmp_path, source):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"payload")
    result = verify_artifact(
        artifact, _manifest(artifact, source_url=source), ["downloads.example.org"]
    )
    assert result["status"] == "FAILED"
    assert result["source_verified"] is False


def test_source_host_must_be_in_out_of_band_allowlist(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"payload")
    result = verify_artifact(artifact, _manifest(artifact), ["other.example.org"])
    assert result["status"] == "FAILED"
    assert "allowlist" in result["error"]


def test_missing_hash_is_rejected(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"payload")
    manifest = _manifest(artifact)
    manifest.pop("sha256")
    result = verify_artifact(artifact, manifest, ["downloads.example.org"])
    assert result["status"] == "FAILED"
    assert "sha256" in result["error"]


def test_symlinked_artifact_is_rejected(tmp_path):
    artifact = tmp_path / "real.bin"
    artifact.write_bytes(b"payload")
    link = tmp_path / "linked.bin"
    try:
        link.symlink_to(artifact)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not available for this test account")
    result = verify_artifact(link, _manifest(artifact), ["downloads.example.org"])
    assert result["status"] == "FAILED"
    assert "symlink" in result["error"]


def test_signature_required_but_missing_fails(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"payload")
    result = verify_artifact(
        artifact, _manifest(artifact), ["downloads.example.org"], signature_required=True
    )
    assert result["status"] == "FAILED"
    assert result["signature_status"] == "REQUIRED_BUT_MISSING"


def test_malformed_signature_is_rejected(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"payload")
    manifest = _manifest(artifact, signature={
        "algorithm": "ed25519", "value_base64": "not base64!"
    })
    result = verify_artifact(
        artifact, manifest, ["downloads.example.org"], trusted_public_key=b"x" * 32
    )
    assert result["status"] == "FAILED"
    assert result["signature_status"] == "NOT_CHECKED"


def test_ed25519_signature_verifies_when_crypto_runtime_is_available(tmp_path):
    crypto = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"signed payload")
    digest_hex = hashlib.sha256(artifact.read_bytes()).hexdigest()
    signed_payload = json.dumps({
        "name": "sample-tool",
        "version": "1.2.3",
        "source_url": "https://downloads.example.org/sample-tool-1.2.3.zip",
        "sha256": digest_hex,
    }, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    private = crypto.Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes_raw() if hasattr(
        private.public_key(), "public_bytes_raw"
    ) else None
    if public is None:
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    signature = private.sign(signed_payload)
    manifest = _manifest(artifact, signature={
        "algorithm": "ed25519",
        "value_base64": base64.b64encode(signature).decode("ascii"),
    })
    result = verify_artifact(
        artifact, manifest, ["downloads.example.org"], trusted_public_key=public,
        signature_required=True,
    )
    assert result["status"] == "VERIFIED"
    assert result["signature_status"] == "VERIFIED"
    assert result["source_verified"] is True
    assert result["publisher_signature_verified"] is True


def test_cli_verification_parser_requires_explicit_source_trust():
    from studio.cli import build_parser

    args = build_parser().parse_args([
        "verify-artifact", "artifact.zip", "manifest.json",
        "--trusted-source-host", "downloads.example.org",
    ])
    assert args.command == "verify-artifact"
    assert args.trusted_source_host == ["downloads.example.org"]
    assert args.signature_required is False
    strict = build_parser().parse_args([
        "verify-artifact", "artifact.zip", "manifest.json",
        "--trusted-source-host", "downloads.example.org", "--signature-required",
    ])
    assert strict.signature_required is True


def test_cli_reports_verification_failure_with_nonzero_exit(tmp_path, monkeypatch):
    from studio import cli

    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"payload")
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(cli, "verify_artifact", lambda *args, **kwargs: {
        "status": "FAILED", "error": "hash mismatch"
    })
    assert cli.main([
        "verify-artifact", str(artifact), str(manifest),
        "--trusted-source-host", "downloads.example.org",
    ]) == 1


def test_cli_returns_nonzero_for_invalid_manifest_file(tmp_path):
    from studio import cli

    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"payload")
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{invalid", encoding="utf-8")
    assert cli.main([
        "verify-artifact", str(artifact), str(manifest),
        "--trusted-source-host", "downloads.example.org",
    ]) == 1


def test_ed25519_signature_binds_version_and_source_metadata(tmp_path):
    crypto = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"signed payload")
    manifest = _manifest(artifact)
    payload = json.dumps({
        "name": manifest["name"],
        "version": manifest["version"],
        "source_url": manifest["source_url"],
        "sha256": manifest["sha256"],
    }, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    private = crypto.Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    manifest["signature"] = {
        "algorithm": "ed25519",
        "value_base64": base64.b64encode(private.sign(payload)).decode("ascii"),
    }
    manifest["version"] = "9.9.9"
    result = verify_artifact(
        artifact, manifest, ["downloads.example.org"],
        trusted_public_key=public, signature_required=True,
    )
    assert result["status"] == "FAILED"
    assert result["signature_status"] == "INVALID"
    assert result["source_verified"] is False


def test_cli_hash_only_verification_returns_zero(tmp_path):
    import json
    from studio import cli

    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"payload")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(_manifest(artifact)), encoding="utf-8")
    assert cli.main([
        "verify-artifact", str(artifact), str(manifest),
        "--trusted-source-host", "downloads.example.org",
    ]) == 0


def test_report_redacts_source_url_query_tokens(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"payload")
    manifest = _manifest(
        artifact,
        source_url="https://downloads.example.org/file.zip?token=secret-value",
    )
    result = verify_artifact(artifact, manifest, ["downloads.example.org"])
    assert result["status"] == "HASH_VERIFIED_UNSIGNED"
    assert "secret-value" not in result["source_url"]
    assert result["source_url"].endswith("?[REDACTED]")
