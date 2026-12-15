"""Read-only OpenToonz .tnz inspection and deterministic import-plan generation.

The adapter deliberately does not rewrite scene XML: OpenToonz scene schemas vary
between releases and a malformed edit can corrupt a production scene.
"""
from __future__ import annotations
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


class OpenToonzSceneError(ValueError):
    pass


def _local(tag: str) -> str:
    return tag.rsplit('}', 1)[-1].lower()


def _integer(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def inspect_scene(scene_path: str | Path) -> dict:
    path = Path(scene_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    if path.suffix.lower() != '.tnz':
        raise OpenToonzSceneError('Expected an OpenToonz .tnz scene file')
    raw = path.read_bytes()
    if len(raw) > 64 * 1024 * 1024:
        raise OpenToonzSceneError('Scene file exceeds 64 MiB safety limit')
    # Scan the complete bounded input, not only its prefix: XML permits leading
    # whitespace/comments before a DTD, which could otherwise evade a prefix check.
    upper = raw.upper()
    if b'<!DOCTYPE' in upper or b'<!ENTITY' in upper:
        raise OpenToonzSceneError('DOCTYPE/ENTITY declarations are not accepted')
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise OpenToonzSceneError(f'Invalid scene XML: {exc}') from exc

    nodes = []
    properties = {}
    for elem in root.iter():
        tag = _local(elem.tag)
        attrs = {str(k): str(v) for k, v in elem.attrib.items()}
        if tag in {'property', 'param', 'option'} and attrs.get('name') and 'value' in attrs:
            properties.setdefault(attrs['name'].lower(), attrs['value'])
        if attrs or (elem.text and elem.text.strip()):
            nodes.append({'tag': tag, 'attributes': attrs,
                          'text': elem.text.strip()[:200] if elem.text and elem.text.strip() else None})
        for key, value in attrs.items():
            k = key.lower()
            if k in {'width', 'height', 'frame_rate', 'fps', 'start_frame', 'end_frame', 'length'}:
                properties.setdefault(k, value)
            if k in {'name', 'id'} and tag in {'scene', 'xsheet', 'level', 'column'}:
                properties.setdefault(f'{tag}_{k}', value)

    width = _integer(properties.get('width'))
    height = _integer(properties.get('height'))
    fps_raw = properties.get('frame_rate', properties.get('fps'))
    fps = None
    if fps_raw is not None:
        try:
            fps = float(str(fps_raw).split()[0])
        except ValueError:
            fps = None
    levels = [n for n in nodes if n['tag'] in {'level', 'simplelevel', 'childlevel'}]
    columns = [n for n in nodes if n['tag'] in {'column', 'columndata'}]
    xsheets = [n for n in nodes if n['tag'] in {'xsheet', 'sheet'}]
    exposures = [n for n in nodes if n['tag'] in {'cell', 'exposure', 'frame'}]
    return {
        'status': 'INSPECTED_READ_ONLY', 'scene_path': str(path),
        'scene_root_tag': _local(root.tag), 'file_size_bytes': len(raw),
        'scene': {'width': width, 'height': height, 'fps': fps,
                  'raw_properties': properties},
        'structure': {'level_nodes': len(levels), 'column_nodes': len(columns),
                      'xsheet_nodes': len(xsheets), 'exposure_like_nodes': len(exposures)},
        'levels': levels[:500], 'columns': columns[:500],
        'exposure_like_nodes': exposures[:2000],
        'limitations': [
            'OpenToonz scene XML is inspected generically; exact field semantics vary by version.',
            'No scene file, level, column or exposure cell was modified.',
            'A real OpenToonz open/save/reopen test is still required.'
        ]
    }


def create_mapping_plan(scene_path: str | Path, manifest_path: str | Path,
                        level_name: str, column_index: int = 1,
                        output_path: str | Path | None = None) -> dict:
    if not level_name.strip():
        raise OpenToonzSceneError('level_name must not be empty')
    if column_index < 1:
        raise OpenToonzSceneError('column_index must be >= 1')
    scene = inspect_scene(scene_path)
    manifest_file = Path(manifest_path).expanduser().resolve()
    if not manifest_file.is_file():
        raise FileNotFoundError(manifest_file)
    try:
        manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OpenToonzSceneError(f'Invalid frame batch manifest: {exc}') from exc
    frames = manifest.get('frames')
    if not isinstance(frames, list) or not frames:
        raise OpenToonzSceneError('Manifest has no frame entries')
    fps = _integer(manifest.get('fps'))
    if fps is None or fps < 1:
        raise OpenToonzSceneError('Manifest FPS is missing or invalid')
    frame_rows = sorted(frames, key=lambda x: int(x['frame_no']))
    seen = set()
    exposures = []
    for index, item in enumerate(frame_rows, start=1):
        number = int(item['frame_no'])
        if number in seen:
            raise OpenToonzSceneError(f'Duplicate frame number in manifest: {number}')
        seen.add(number)
        source = Path(item.get('project_path') or item.get('source') or '').expanduser()
        if not source.is_file():
            raise OpenToonzSceneError(f'Frame file missing: {source}')
        exposures.append({'xsheet_row': index, 'source_frame_no': number,
                          'level_name': level_name.strip(), 'column_index': column_index,
                          'file_path': str(source.resolve()), 'exposure': 1})
    warnings = []
    scene_fps = scene['scene']['fps']
    if scene_fps is not None and abs(scene_fps - fps) > 0.001:
        warnings.append(f'FPS mismatch: scene={scene_fps}, batch={fps}')
    scene_w, scene_h = scene['scene']['width'], scene['scene']['height']
    dims = {(int(x.get('width', 0)), int(x.get('height', 0))) for x in frame_rows}
    if scene_w and scene_h and dims and dims != {(scene_w, scene_h)}:
        warnings.append(f'Canvas mismatch: scene={scene_w}x{scene_h}, batch_dimensions={sorted(dims)}')
    plan = {
        'status': 'PLAN_ONLY_REQUIRES_USER_APPROVAL',
        'scene_path': scene['scene_path'], 'scene_inspection': scene['scene'],
        'manifest_path': str(manifest_file), 'batch_id': manifest.get('batch_id'),
        'fps': fps, 'frame_count': len(exposures),
        'target': {'level_name': level_name.strip(), 'column_index': column_index},
        'exposures': exposures, 'warnings': warnings,
        'write_performed': False,
        'next_step': 'Review this plan, then implement/version-test a native OpenToonz import bridge before modifying the .tnz scene.'
    }
    if output_path:
        out = Path(output_path).expanduser().resolve()
        protected_inputs = {scene['scene_path'], str(manifest_file)}
        protected_inputs.update(str(Path(item.get('project_path') or item.get('source') or '').expanduser().resolve())
                                for item in frame_rows)
        if str(out) in protected_inputs:
            raise OpenToonzSceneError(
                'Mapping plan output must not overwrite the scene, manifest or source frame files'
            )
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
        plan['plan_path'] = str(out)
    return plan
