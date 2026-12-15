from studio.core import Studio
from studio.preflight import preflight_project
from studio.cli import build_parser


def test_preflight_is_read_only_and_reports_missing_shot_frames(tmp_path):
    studio=Studio(tmp_path); project=studio.create_project('Release candidate')
    shot=studio.create_shot(project['id'],'Opening',1,frame_start=1,frame_end=3)
    before=studio.db.one('SELECT COUNT(*) AS n FROM events')['n']
    report=preflight_project(studio,project['id'])
    after=studio.db.one('SELECT COUNT(*) AS n FROM events')['n']
    assert report['passed'] is True and report['read_only'] is True
    assert report['warning_count']==1
    assert report['checks'][0]['code']=='SHOT_MISSING_FRAMES'
    assert report['checks'][0]['entity_id']==shot['id']
    assert before==after


def test_preflight_cli_parser():
    args=build_parser().parse_args(['--root','workspace','project-preflight','project-1'])
    assert args.command=='project-preflight' and args.project_id=='project-1'
