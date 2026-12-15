"""Read-only still-image quality heuristics for human review."""
from __future__ import annotations
from pathlib import Path

MAX_BYTES = 100 * 1024 * 1024
MAX_PIXELS = 100_000_000

class ImageQualityError(ValueError):
    pass

def audit_image_quality(files, blank_stddev_threshold=2.0, blur_edge_threshold=4.0):
    try:
        from PIL import Image, ImageFilter, ImageStat
    except ImportError as exc:
        raise ImageQualityError('Pillow is required; install the images extra') from exc
    if not 0 <= blank_stddev_threshold <= 32:
        raise ImageQualityError('blank_stddev_threshold must be 0..32')
    if not 0 <= blur_edge_threshold <= 128:
        raise ImageQualityError('blur_edge_threshold must be 0..128')
    results=[]
    for value in files:
        path=Path(value).expanduser()
        try:
            if path.is_symlink(): raise ImageQualityError(f'Symlink image is not allowed: {path}')
            if not path.is_file(): raise ImageQualityError(f'Image file not found: {path}')
            if path.stat().st_size > MAX_BYTES: raise ImageQualityError(f'Image exceeds 100 MiB: {path}')
            with Image.open(path) as source:
                if source.width * source.height > MAX_PIXELS: raise ImageQualityError(f'Image exceeds 100 MP: {path}')
                gray=source.convert('L')
                stats=ImageStat.Stat(gray)
                stddev=float(stats.stddev[0])
                edges=gray.filter(ImageFilter.FIND_EDGES)
                edge_mean=float(ImageStat.Stat(edges).mean[0])
                findings=[]
                if stddev <= blank_stddev_threshold: findings.append('POSSIBLE_BLANK_FRAME')
                if edge_mean <= blur_edge_threshold: findings.append('POSSIBLE_BLUR')
                results.append({'path':str(path.resolve()),'width':source.width,'height':source.height,
                    'grayscale_stddev':round(stddev,4),'edge_mean':round(edge_mean,4),
                    'findings':findings,'review_required':bool(findings)})
        except ImageQualityError: raise
        except Exception as exc: raise ImageQualityError(f'Cannot inspect image {path}: {exc}') from exc
    return {'images':results,'review_required_count':sum(bool(x['findings']) for x in results),
            'automated_decision':False,'mutated_files':False,
            'note':'Heuristic candidates only; no frame or asset was modified.'}
