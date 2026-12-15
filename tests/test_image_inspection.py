import pytest
from PIL import Image, ImageCms

from studio.image_inspection import (
    ImageInspectionError, inspect_image, inspect_images, validate_images,
)
from studio.cli import build_parser, main


def test_inspect_rgb_png_reports_canvas_color_depth_and_alpha(tmp_path):
    path = tmp_path / "frame_0001.png"
    Image.new("RGB", (320, 180), (10, 20, 30)).save(path)
    result = inspect_image(path)
    assert result["width"] == 320
    assert result["height"] == 180
    assert result["color_space"] == "RGB"
    assert result["mode"] == "RGB"
    assert result["bit_depth"] == 8
    assert result["has_alpha"] is False
    assert result["icc_embedded"] is False
    assert result["passed"] is True


def test_inspect_rgba_png_detects_alpha_channel(tmp_path):
    path = tmp_path / "frame_0001.png"
    Image.new("RGBA", (16, 16), (255, 0, 0, 100)).save(path)
    result = inspect_image(path)
    assert result["has_alpha"] is True
    assert result["bands"] == ["R", "G", "B", "A"]


def test_inspect_16bit_grayscale_png_reads_header_precision(tmp_path):
    path = tmp_path / "frame_0001.png"
    Image.new("I;16", (8, 8), 1024).save(path)
    result = inspect_image(path)
    assert result["color_space"] == "GRAYSCALE"
    assert result["bit_depth"] == 16


def test_inspect_embedded_icc_profile_hash_and_description(tmp_path):
    path = tmp_path / "frame_0001.png"
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    Image.new("RGB", (8, 8), (1, 2, 3)).save(path, icc_profile=profile)
    result = inspect_image(path)
    assert result["icc_embedded"] is True
    assert result["icc_profile_sha256"]
    assert result["icc_profile_valid"] is True
    assert "sRGB" in result["icc_profile_description"]


def test_inspect_batch_detects_mixed_profiles(tmp_path):
    rgb = tmp_path / "frame_0001.png"
    rgba = tmp_path / "frame_0002.png"
    Image.new("RGB", (8, 8)).save(rgb)
    Image.new("RGBA", (8, 8)).save(rgba)
    result = inspect_images([rgb, rgba])
    assert result["image_count"] == 2
    assert result["profile_consistent"] is False
    assert len(result["profile_variations"]) == 2


def test_validate_images_checks_canvas_color_depth_and_alpha(tmp_path):
    good = tmp_path / "frame_0001.png"
    bad = tmp_path / "frame_0002.png"
    Image.new("RGBA", (64, 64)).save(good)
    Image.new("RGB", (32, 64)).save(bad)
    result = validate_images(
        [good, bad], width=64, height=64, color_space="RGB",
        bit_depth=8, alpha_policy="required",
    )
    assert result["passed"] is False
    assert {"filename": "frame_0002.png", "issue": "canvas_mismatch"} in result["issues"]
    assert {"filename": "frame_0002.png", "issue": "alpha_channel_missing"} in result["issues"]


def test_validate_images_can_reject_missing_icc_and_mixed_profiles(tmp_path):
    one = tmp_path / "frame_0001.png"
    two = tmp_path / "frame_0002.png"
    Image.new("RGB", (8, 8)).save(one)
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    Image.new("RGB", (8, 8)).save(two, icc_profile=profile)
    result = validate_images([one, two], require_icc=True)
    assert result["passed"] is False
    assert any(issue["issue"] == "icc_profile_missing" for issue in result["issues"])
    assert any(issue["issue"] == "mixed_image_profiles" for issue in result["issues"])


def test_validate_images_allows_mixed_profiles_only_when_requested(tmp_path):
    rgb = tmp_path / "frame_0001.png"
    rgba = tmp_path / "frame_0002.png"
    Image.new("RGB", (8, 8)).save(rgb)
    Image.new("RGBA", (8, 8)).save(rgba)
    result = validate_images([rgb, rgba], require_consistent_profile=False)
    assert result["passed"] is True


def test_image_inspection_rejects_invalid_limits_and_symlinks(tmp_path):
    path = tmp_path / "frame_0001.png"
    Image.new("RGB", (4, 4)).save(path)
    with pytest.raises(ImageInspectionError, match="both width and height"):
        validate_images([path], width=4)
    with pytest.raises(ImageInspectionError, match="alpha_policy"):
        validate_images([path], alpha_policy="maybe")
    with pytest.raises(ImageInspectionError, match="Unsupported expected bit depth"):
        validate_images([path], bit_depth=7)
    broken = tmp_path / "frame_0002.png"
    broken.write_bytes(b"not an image")
    with pytest.raises(ImageInspectionError, match="Cannot decode image"):
        inspect_image(broken)
    if hasattr(path, "symlink_to"):
        link = tmp_path / "frame_0003.png"
        try:
            link.symlink_to(path)
        except OSError:
            return
        with pytest.raises(ImageInspectionError, match="Symbolic-link"):
            inspect_image(link)


def test_image_inspection_cli_arguments(tmp_path):
    args = build_parser().parse_args([
        "--root", str(tmp_path), "frame-image-validate", "frame_0001.png",
        "--width", "1920", "--height", "1080", "--color-space", "RGB",
        "--bit-depth", "8", "--alpha-policy", "forbidden", "--require-icc",
    ])
    assert args.command == "frame-image-validate"
    assert args.width == 1920
    assert args.height == 1080
    assert args.color_space == "RGB"
    assert args.alpha_policy == "forbidden"
    assert args.require_icc is True


def test_image_validate_cli_returns_nonzero_for_failed_quality_gate(tmp_path, capsys):
    path = tmp_path / "frame_0001.png"
    Image.new("RGB", (8, 8)).save(path)
    result = main([
        "--root", str(tmp_path / "workspace"), "frame-image-validate",
        str(path), "--alpha-policy", "required",
    ])
    assert result == 2
    assert '"passed": false' in capsys.readouterr().out
