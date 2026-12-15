import json
from zipfile import ZipFile
from studio.core import Studio
from studio.project_export import export_project_archive
from studio.cli import build_parser


def test_project_export_contains_verified_hash_manifest(tmp_path):
    studio=Studio(tmp_path); project=studio.create_project('Film project')
    project_root=tmp_path/studio.config['projects_dir']/project['id']
    payload=b'frame-data'; (project_root/'shots'/'frame.bin').write_bytes(payload)
    output=tmp_path/'release.zip'; result=export_project_archive(studio,project['id'],output)
    assert result['verified'] is True and result['file_count']==1
    with ZipFile(output) as archive:
        manifest=json.loads(archive.read('project/release-manifest.json'))
        assert manifest['project']['id']==project['id']
        assert manifest['files'][0]['sha256']
        assert archive.read('project/shots/frame.bin')==payload


def test_project_export_rejects_missing_project_and_cli_parses(tmp_path):
    studio=Studio(tmp_path)
    with __import__('pytest').raises(ValueError,match='Project not found'):
        export_project_archive(studio,'missing',tmp_path/'bad.zip')
    args=build_parser().parse_args(['--root','workspace','project-export','prj_1','release.zip'])
    assert args.command=='project-export' and args.output_path=='release.zip'
