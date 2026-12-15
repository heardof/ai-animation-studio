"""Read-only release readiness checks for a studio project."""
from __future__ import annotations
from pathlib import Path
import hashlib


def preflight_project(studio, project_id: str) -> dict:
    project=studio.db.one('SELECT * FROM projects WHERE id=?',(project_id,))
    if not project: raise ValueError('Project not found')
    checks=[]
    def add(code,severity,message,entity_id=''):
        checks.append({'code':code,'severity':severity,'message':message,'entity_id':entity_id})
    integrity=studio.db.one('PRAGMA integrity_check')
    if not integrity or integrity.get('integrity_check')!='ok': add('DATABASE_INTEGRITY','ERROR','SQLite integrity check failed')
    for row in studio.db.rows('PRAGMA foreign_key_check'):
        add('DATABASE_FOREIGN_KEY','ERROR','Database contains a broken foreign key')
    if project['status'] in {'PAUSED','USER_OVERRIDE','BLOCKED','FAILED','CANCELLED'}:
        add('PROJECT_STATE','WARNING',f"Project state is {project['status']}",project_id)
    for task in studio.db.rows("SELECT id,title,status FROM tasks WHERE project_id=? AND status IN ('FAILED','BLOCKED','REVISION_REQUIRED')",(project_id,)):
        add('TASK_NEEDS_ATTENTION','WARNING',f"Task '{task['title']}' is {task['status']}",task['id'])
    for asset in studio.db.rows('SELECT id,path,sha256,status FROM assets WHERE project_id=?',(project_id,)):
        path=Path(asset['path']).expanduser()
        if not path.is_file():
            add('ASSET_MISSING','ERROR',f"Asset file is missing: {path.name}",asset['id']); continue
        if asset.get('sha256'):
            digest=hashlib.sha256()
            with path.open('rb') as stream:
                for block in iter(lambda:stream.read(1024*1024),b''): digest.update(block)
            if digest.hexdigest()!=asset['sha256']: add('ASSET_HASH_MISMATCH','ERROR',f"Asset hash mismatch: {path.name}",asset['id'])
    for shot in studio.db.rows('SELECT id,title,frame_start,frame_end FROM shots WHERE project_id=?',(project_id,)):
        frames=studio.db.rows('SELECT frame_no,path,width,height FROM frames WHERE shot_id=? ORDER BY frame_no',(shot['id'],))
        known={row['frame_no'] for row in frames}
        missing=sorted(set(range(shot['frame_start'],shot['frame_end']+1))-known)
        if missing: add('SHOT_MISSING_FRAMES','WARNING',f"Shot '{shot['title']}' is missing {len(missing)} declared frames",shot['id'])
        for frame in frames:
            if not Path(frame['path']).is_file(): add('FRAME_MISSING','ERROR',f"Shot '{shot['title']}' frame {frame['frame_no']} file is missing",shot['id'])
    review_table=studio.db.one("SELECT name FROM sqlite_master WHERE type='table' AND name='quality_review_findings'")
    if review_table:
        for finding in studio.db.rows("SELECT id,category FROM quality_review_findings WHERE project_id=? AND status='OPEN'",(project_id,)):
            add('OPEN_REVIEW','WARNING',f"Unresolved review candidate: {finding['category']}",finding['id'])
    errors=sum(x['severity']=='ERROR' for x in checks)
    warnings=sum(x['severity']=='WARNING' for x in checks)
    return {'project_id':project_id,'project_name':project['name'],'passed':errors==0,
            'error_count':errors,'warning_count':warnings,'checks':checks,'read_only':True}
