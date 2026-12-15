import json
from pathlib import Path
import pytest
from studio.opentoonz_scene import inspect_scene, create_mapping_plan, OpenToonzSceneError


def test_inspect_tnz_extracts_scene_metadata(tmp_path):
    scene = tmp_path / 'scene.tnz'
    scene.write_text('''<?xml version="1.0"?><project><scene name="Demo"><properties><property name="width" value="1920"/><property name="height" value="1080"/><property name="frame_rate" value="24"/></properties><xsheet><column name="Col1"><cell row="1"/></column></xsheet><level name="A"/></scene></project>''', encoding='utf-8')
    result = inspect_scene(scene)
    assert result['status'] == 'INSPECTED_READ_ONLY'
    assert result['scene']['width'] == 1920
    assert result['scene']['height'] == 1080
    assert result['structure']['column_nodes'] == 1
    assert result['structure']['level_nodes'] == 1


def test_rejects_entity_declarations_and_wrong_extension(tmp_path):
    scene = tmp_path / 'bad.tnz'
    scene.write_text('<!DOCTYPE x [<!ENTITY e "bad">]><x>&e;</x>', encoding='utf-8')
    with pytest.raises(OpenToonzSceneError, match='DOCTYPE'):
        inspect_scene(scene)
    wrong = tmp_path / 'scene.xml'
    wrong.write_text('<x/>', encoding='utf-8')
    with pytest.raises(OpenToonzSceneError, match=r'\.tnz'):
        inspect_scene(wrong)


def test_mapping_plan_checks_dimensions_fps_and_does_not_write_scene(tmp_path):
    scene = tmp_path / 'scene.tnz'
    scene.write_text('<project><scene><properties><property name="width" value="1920"/><property name="height" value="1080"/><property name="frame_rate" value="24"/></properties></scene></project>', encoding='utf-8')
    frame = tmp_path / 'frame_0001.png'
    # Valid tiny PNG header is sufficient for the manifest mapping adapter.
    frame.write_bytes(b'png')
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'batch_id':'b1','fps':12,'frames':[{'frame_no':1,'width':64,'height':64,'project_path':str(frame)}]}), encoding='utf-8')
    before = scene.read_bytes()
    out = tmp_path / 'plan.json'
    plan = create_mapping_plan(scene, manifest, 'AI_LEVEL', 2, out)
    assert plan['status'] == 'PLAN_ONLY_REQUIRES_USER_APPROVAL'
    assert plan['exposures'][0]['xsheet_row'] == 1
    assert len(plan['warnings']) == 2
    assert plan['write_performed'] is False
    assert scene.read_bytes() == before
    assert json.loads(out.read_text(encoding='utf-8'))['target']['column_index'] == 2


def test_mapping_rejects_missing_frame_file(tmp_path):
    scene = tmp_path / 'scene.tnz'; scene.write_text('<project/>', encoding='utf-8')
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'fps':24,'frames':[{'frame_no':1,'project_path':str(tmp_path/'missing.png')}]}), encoding='utf-8')
    with pytest.raises(OpenToonzSceneError, match='missing'):
        create_mapping_plan(scene, manifest, 'L')


def test_rejects_dtd_after_large_leading_whitespace(tmp_path):
    scene = tmp_path / "late-doctype.tnz"
    scene.write_bytes((b" " * (1024 * 1024 + 32)) + b'<!DOCTYPE x [<!ENTITY e "expanded">]><x>&e;</x>')
    with pytest.raises(OpenToonzSceneError, match="DOCTYPE/ENTITY"):
        inspect_scene(scene)


@pytest.mark.parametrize("protected_target", ["scene", "manifest", "frame"])
def test_mapping_plan_never_overwrites_its_input_files(tmp_path, protected_target):
    scene = tmp_path / "scene.tnz"
    scene.write_text("<project/>", encoding="utf-8")
    frame = tmp_path / "frame_0001.png"
    frame.write_bytes(b"png")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "batch_id": "b1", "fps": 24,
        "frames": [{"frame_no": 1, "width": 1, "height": 1, "project_path": str(frame)}],
    }), encoding="utf-8")
    targets = {"scene": scene, "manifest": manifest, "frame": frame}
    target = targets[protected_target]
    before = target.read_bytes()
    with pytest.raises(OpenToonzSceneError, match="must not overwrite"):
        create_mapping_plan(scene, manifest, "LEVEL", output_path=target)
    assert target.read_bytes() == before
