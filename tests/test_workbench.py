from studio.core import Studio
from studio.frames import list_frame_batches
from studio.workbench import Workbench


def test_workbench_data_sources_and_project_controls(tmp_path):
    studio = Studio(tmp_path)
    project = studio.create_project("Workbench project")
    shot = studio.create_shot(project["id"], "Opening", 1)
    assert studio.list_projects()[0]["id"] == project["id"]
    assert studio.db.rows("SELECT id FROM shots WHERE project_id=?", (project["id"],))[0]["id"] == shot["id"]
    assert list_frame_batches(studio, project["id"], shot["id"]) == []
    studio.set_project_status(project["id"], "USER_OVERRIDE")
    assert studio.db.one("SELECT status FROM projects WHERE id=?", (project["id"],))["status"] == "USER_OVERRIDE"
    assert studio.db.one("SELECT action FROM events ORDER BY id DESC LIMIT 1")["action"] == "project_status_changed"
    assert callable(Workbench.decide_finding)
    assert callable(Workbench._load_assets)
