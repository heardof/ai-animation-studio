"""Safe project archive export with a verifiable SHA-256 manifest."""
from __future__ import annotations
import hashlib, json, os, tempfile, zipfile
from pathlib import Path

MAX_FILES=100_000
MAX_TOTAL_BYTES=10*1024*1024*1024

class ProjectExportError(ValueError): pass

def export_project_archive(studio, project_id: str, output_path: str|Path) -> dict:
    project=studio.db.one('SELECT * FROM projects WHERE id=?',(project_id,))
    if not project: raise ProjectExportError('Project not found')
    root=(studio.root/studio.config['projects_dir']/project_id).resolve()
    if not root.is_dir() or not root.is_relative_to((studio.root/studio.config['projects_dir']).resolve()):
        raise ProjectExportError('Project directory is missing or escapes project storage')
    output=Path(output_path).expanduser().resolve(); output.parent.mkdir(parents=True,exist_ok=True)
    files=[]; total=0
    for path in sorted(root.rglob('*')):
        if path.is_symlink(): raise ProjectExportError(f'Symlink is not allowed: {path.relative_to(root)}')
        if not path.is_file(): continue
        resolved=path.resolve()
        if not resolved.is_relative_to(root): raise ProjectExportError(f'File escapes project storage: {path}')
        size=path.stat().st_size; total+=size
        if len(files)>=MAX_FILES or total>MAX_TOTAL_BYTES: raise ProjectExportError('Project archive exceeds file/size limits')
        digest=hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(1024*1024),b''): digest.update(block)
        files.append({'path':path.relative_to(root).as_posix(),'size':size,'sha256':digest.hexdigest()})
    meta={key:project[key] for key in ('id','name','description','status','settings_json','created_at','updated_at')}
    manifest={'schema_version':1,'project':meta,'file_count':len(files),'total_bytes':total,'files':files}
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp_name=tempfile.mkstemp(prefix='.project-export-',suffix='.zip',dir=output.parent); os.close(fd); temp=Path(tmp_name)
    try:
        with zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
            for item in files: archive.write(root/item['path'],f'project/{item["path"]}')
            archive.writestr('project/project.json',json.dumps(meta,ensure_ascii=False,sort_keys=True,indent=2))
            archive.writestr('project/release-manifest.json',json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2))
        with zipfile.ZipFile(temp,'r') as archive:
            bad=archive.testzip()
            if bad: raise ProjectExportError(f'Archive CRC verification failed: {bad}')
            stored=json.loads(archive.read('project/release-manifest.json'))
            for item in stored['files']:
                payload=archive.read('project/'+item['path'])
                if hashlib.sha256(payload).hexdigest()!=item['sha256']:
                    raise ProjectExportError(f'Archive hash verification failed: {item["path"]}')
        os.replace(temp,output)
    finally:
        try: temp.unlink()
        except FileNotFoundError: pass
    return {'project_id':project_id,'archive':str(output),'file_count':len(files),'total_bytes':total,
            'verified':True,'manifest':'project/release-manifest.json'}
