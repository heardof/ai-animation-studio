"""Raster image metadata and batch-specification validation."""
from __future__ import annotations

import hashlib
import io
import struct
from pathlib import Path

SUPPORTED = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}
MAX_PIXELS = 100_000_000
PROFILE_KEYS = (
    "width", "height", "color_space", "mode", "bit_depth",
    "has_alpha", "icc_profile_sha256",
)


class ImageInspectionError(ValueError):
    pass


def _color_space(mode):
    if mode in {"1", "L", "LA", "I", "I;16", "I;16B", "I;16L", "F"}:
        return "GRAYSCALE"
    if mode in {"RGB", "RGBA", "RGBa"}:
        return "RGB"
    if mode == "CMYK":
        return "CMYK"
    if mode in {"P", "PA"}:
        return "INDEXED"
    if mode == "YCbCr":
        return "YCBCR"
    if mode == "LAB":
        return "LAB"
    return "OTHER"


def _bit_depth(path, image, mode):
    suffix = Path(path).suffix.lower()
    if suffix == ".png":
        with open(path, "rb") as stream:
            header = stream.read(26)
        if len(header) >= 26 and header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR":
            return int(header[24]), [int(header[24])]
    if suffix in {".tif", ".tiff"}:
        try:
            value = image.tag_v2.get(258)  # TIFF BitsPerSample
            if value is not None:
                bits = [int(item) for item in value] if isinstance(value, (tuple, list)) else [int(value)]
                if bits and all(0 < item <= 64 for item in bits):
                    return max(bits), bits
        except (TypeError, ValueError, AttributeError):
            pass
    if suffix == ".bmp":
        with open(path, "rb") as stream:
            header = stream.read(30)
        if len(header) >= 30 and header[:2] == b"BM":
            bits_per_pixel = struct.unpack("<H", header[28:30])[0]
            channels = max(1, len(image.getbands()))
            if bits_per_pixel and bits_per_pixel % channels == 0:
                return bits_per_pixel // channels, [bits_per_pixel // channels]
    if suffix in {".jpg", ".jpeg", ".webp"}:
        return 8, [8]
    known = {
        "1": 1, "L": 8, "P": 8, "LA": 8, "RGB": 8, "RGBA": 8,
        "RGBa": 8, "CMYK": 8, "YCbCr": 8, "I;16": 16,
        "I;16L": 16, "I;16B": 16, "I": 32, "F": 32,
    }
    value = known.get(mode)
    return (value, [value]) if value else (None, [])


def inspect_image(path):
    try:
        from PIL import Image, ImageCms
    except ImportError as exc:
        raise ImageInspectionError(
            "Pillow is required for image metadata inspection; install with: pip install -e '.[images]'"
        ) from exc

    source = Path(path).expanduser()
    if source.is_symlink():
        raise ImageInspectionError("Symbolic-link image paths are not accepted")
    source = source.resolve(strict=True)
    if not source.is_file():
        raise ImageInspectionError("Image path must be a regular file")
    if source.suffix.lower() not in SUPPORTED:
        raise ImageInspectionError("Unsupported image format: %s" % (source.suffix or "(no extension)"))

    try:
        with Image.open(source) as probe:
            image_format = probe.format
            width, height = probe.size
            frame_count = int(getattr(probe, "n_frames", 1))
            if width < 1 or height < 1 or width * height > MAX_PIXELS:
                raise ImageInspectionError("Image dimensions are invalid or exceed the 100 MP inspection limit")
            probe.verify()
        with Image.open(source) as image:
            if getattr(image, "n_frames", 1) > 1:
                image.seek(0)
            image.load()
            mode = image.mode
            bands = list(image.getbands())
            info = dict(image.info)
            tags = getattr(image, "tag_v2", None)
            bit_depth, sample_bit_depths = _bit_depth(source, image, mode)
            icc = info.get("icc_profile")
            if isinstance(icc, str):
                icc = icc.encode("latin1", "replace")
            has_icc = isinstance(icc, bytes) and bool(icc)
            icc_hash = hashlib.sha256(icc).hexdigest() if has_icc else None
            icc_description = None
            icc_valid = None
            if has_icc:
                try:
                    profile = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                    icc_description = ImageCms.getProfileDescription(profile).strip()
                    icc_valid = True
                except Exception:
                    icc_valid = False
            has_alpha = "A" in bands or "transparency" in info
            color_space = _color_space(mode)
            return {
                "path": str(source), "filename": source.name, "format": image_format,
                "width": int(width), "height": int(height), "pixels": int(width * height),
                "mode": mode, "bands": bands, "color_space": color_space,
                "bit_depth": bit_depth, "sample_bit_depths": sample_bit_depths,
                "has_alpha": bool(has_alpha), "frame_count": frame_count,
                "icc_embedded": bool(has_icc), "icc_profile_sha256": icc_hash,
                "icc_profile_bytes": len(icc) if has_icc else 0,
                "icc_profile_description": icc_description,
                "icc_profile_valid": icc_valid,
                "dpi": info.get("dpi"),
                "warnings": (
                    ["ICC profile could not be parsed"] if has_icc and icc_valid is False else []
                ),
                "passed": True,
            }
    except ImageInspectionError:
        raise
    except Exception as exc:
        raise ImageInspectionError("Cannot decode image %s (%s)" % (source.name, type(exc).__name__)) from exc


def inspect_images(files):
    if not files:
        raise ImageInspectionError("No image files supplied")
    results = [inspect_image(path) for path in files]
    profiles = {}
    for item in results:
        key = tuple(item.get(field) for field in PROFILE_KEYS)
        profiles.setdefault(key, []).append(item["filename"])
    return {
        "image_count": len(results),
        "profile_consistent": len(profiles) == 1,
        "profile_variations": [
            {
                "width": key[0], "height": key[1], "color_space": key[2],
                "mode": key[3], "bit_depth": key[4], "has_alpha": key[5],
                "icc_profile_sha256": key[6], "files": names,
            }
            for key, names in profiles.items()
        ],
        "images": results,
    }


def validate_images(files, width=None, height=None, color_space=None,
                    bit_depth=None, alpha_policy="any", require_icc=False,
                    require_consistent_profile=True):
    if (width is None) != (height is None):
        raise ImageInspectionError("Canvas validation requires both width and height")
    if width is not None and (int(width) < 1 or int(height) < 1):
        raise ImageInspectionError("Canvas width and height must be positive")
    if bit_depth is not None and int(bit_depth) not in {1, 2, 4, 8, 10, 12, 14, 16, 32, 64}:
        raise ImageInspectionError("Unsupported expected bit depth")
    if alpha_policy not in {"any", "required", "forbidden"}:
        raise ImageInspectionError("alpha_policy must be any, required or forbidden")
    if color_space is not None:
        color_space = str(color_space).upper()
        if color_space not in {"RGB", "GRAYSCALE", "CMYK", "INDEXED", "YCBCR", "LAB", "OTHER"}:
            raise ImageInspectionError("Unsupported expected color space")

    report = inspect_images(files)
    issues = []
    for item in report["images"]:
        frame_issues = []
        if width is not None and (item["width"] != int(width) or item["height"] != int(height)):
            frame_issues.append("canvas_mismatch")
        if color_space is not None and item["color_space"] != color_space:
            frame_issues.append("color_space_mismatch")
        if bit_depth is not None and item["bit_depth"] != int(bit_depth):
            frame_issues.append("bit_depth_mismatch")
        if alpha_policy == "required" and not item["has_alpha"]:
            frame_issues.append("alpha_channel_missing")
        if alpha_policy == "forbidden" and item["has_alpha"]:
            frame_issues.append("unexpected_alpha_channel")
        if require_icc and not item["icc_embedded"]:
            frame_issues.append("icc_profile_missing")
        item["issues"] = frame_issues
        item["passed"] = not frame_issues
        for issue in frame_issues:
            issues.append({"filename": item["filename"], "issue": issue})

    if require_consistent_profile and not report["profile_consistent"]:
        issues.append({"filename": None, "issue": "mixed_image_profiles"})
    report.update({
        "expected": {
            "width": width, "height": height, "color_space": color_space,
            "bit_depth": bit_depth, "alpha_policy": alpha_policy,
            "require_icc": bool(require_icc),
            "require_consistent_profile": bool(require_consistent_profile),
        },
        "issues": issues,
        "passed": not issues,
    })
    return report
