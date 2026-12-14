from __future__ import annotations
import argparse, json
from pathlib import Path
from .core import Studio
from .providers import build_provider, ProviderError
from .director import DirectorRunner
from .krita import create_ora_template, export_document, probe_krita
from .opentoonz import probe_opentoonz
from .opentoonz_scene import inspect_scene, create_mapping_plan
from .frames import inspect_frame_files, import_frame_batch, create_batch_preview, list_frame_batches, rollback_frame_batch

def dump(obj): print(json.dumps(obj,ensure_ascii=False,indent=2,default=str))
def build_parser():
    p=argparse.ArgumentParser(prog="aianim",description="AI Animation Studio V0.2.0")
    p.add_argument("--root",default=".",help="Studio workspace root")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("init",help="Initialize studio and run environment/tool checks")
    sub.add_parser("provider-check",help="Check LLM provider configuration without sending a request")
    op=sub.add_parser("opentoonz-check",help="Detect OpenToonz and perform a non-destructive version probe")
    op.add_argument("--executable",default=None)
    oi=sub.add_parser("opentoonz-scene-inspect",help="Read-only inspect an OpenToonz .tnz scene")
    oi.add_argument("scene")
    mp=sub.add_parser("opentoonz-map-plan",help="Create a non-destructive frame-batch to OpenToonz mapping proposal")
    mp.add_argument("scene"); mp.add_argument("manifest"); mp.add_argument("--level-name",required=True)
    mp.add_argument("--column",type=int,default=1); mp.add_argument("--output")
    kp=sub.add_parser("krita-check",help="Detect Krita and probe its command-line executable")
    kp.add_argument("--executable",default=None)
    kt=sub.add_parser("krita-template",help="Create a layered OpenRaster canvas inside a project")
    kt.add_argument("project_id"); kt.add_argument("--name",default="starter-canvas"); kt.add_argument("--width",type=int,default=1920); kt.add_argument("--height",type=int,default=1080)
    ke=sub.add_parser("krita-export",help="Export a safe project copy of a .kra/.ora document to PNG")
    ke.add_argument("project_id"); ke.add_argument("source"); ke.add_argument("--executable",default=None); ke.add_argument("--timeout",type=int,default=120); ke.add_argument("--overwrite",action="store_true")
    dr=sub.add_parser("director-run",help="Run sequential AI expert handoff pipeline")
    dr.add_argument("project_id"); dr.add_argument("--goal",required=True); dr.add_argument("--max-tokens",type=int,default=1800)
    sub.add_parser("experts",help="List registered experts")
    c=sub.add_parser("project-create"); c.add_argument("name"); c.add_argument("--description",default="")
    sub.add_parser("projects",help="List projects")
    s=sub.add_parser("project-status"); s.add_argument("project_id"); s.add_argument("status")
    t=sub.add_parser("task-create"); t.add_argument("project_id"); t.add_argument("title"); t.add_argument("role"); t.add_argument("objective"); t.add_argument("--priority",default="NORMAL")
    u=sub.add_parser("task-update"); u.add_argument("task_id"); u.add_argument("status"); u.add_argument("--deliverable",default="")
    sh=sub.add_parser("shot-create"); sh.add_argument("project_id"); sh.add_argument("title"); sh.add_argument("--sequence",type=int,default=1); sh.add_argument("--fps",type=int,default=24); sh.add_argument("--start",type=int,default=1); sh.add_argument("--end",type=int,default=1); sh.add_argument("--description",default="")
    a=sub.add_parser("asset-add"); a.add_argument("project_id"); a.add_argument("kind"); a.add_argument("path"); a.add_argument("--shot-id"); a.add_argument("--notes",default="")
    l=sub.add_parser("asset-lock"); l.add_argument("asset_id"); l.add_argument("--unlock",action="store_true")
    r=sub.add_parser("asset-revise"); r.add_argument("asset_id"); r.add_argument("new_file"); r.add_argument("--reason",required=True)
    f=sub.add_parser("frame-add"); f.add_argument("shot_id"); f.add_argument("frame_no",type=int); f.add_argument("path"); f.add_argument("--width",type=int,required=True); f.add_argument("--height",type=int,required=True)
    m=sub.add_parser("frame-check"); m.add_argument("shot_id")
    bi=sub.add_parser("frame-batch-inspect",help="Validate a numbered raster image sequence without importing")
    bi.add_argument("files",nargs="+"); bi.add_argument("--start",type=int); bi.add_argument("--end",type=int)
    b=sub.add_parser("frame-batch-import",help="Copy and register a numbered PNG sequence into a shot")
    b.add_argument("project_id"); b.add_argument("shot_id"); b.add_argument("files",nargs="+")
    b.add_argument("--fps",type=int); b.add_argument("--start",type=int); b.add_argument("--end",type=int); b.add_argument("--allow-incomplete",action="store_true")
    bp=sub.add_parser("frame-batch-preview",help="Generate a contact sheet and animated GIF for an imported batch")
    bp.add_argument("manifest")
    bl=sub.add_parser("frame-batch-list",help="List imported frame batches for a project")
    bl.add_argument("project_id"); bl.add_argument("--shot-id")
    br=sub.add_parser("frame-batch-rollback",help="Archive a batch and unregister its frames without deleting files")
    br.add_argument("batch_id")
    q=sub.add_parser("quality"); q.add_argument("project_id")
    d=sub.add_parser("defect-add"); d.add_argument("project_id"); d.add_argument("severity"); d.add_argument("category"); d.add_argument("description"); d.add_argument("--shot-id"); d.add_argument("--frame-no",type=int)
    sub.add_parser("logs",help="Show recent audit events")
    return p

def main(argv=None):
    args=build_parser().parse_args(argv); s=Studio(Path(args.root))
    cmd=args.command
    if cmd=="init": out=s.initialize()
    elif cmd=="opentoonz-check": out=probe_opentoonz(args.executable)
    elif cmd=="opentoonz-scene-inspect": out=inspect_scene(args.scene)
    elif cmd=="opentoonz-map-plan": out=create_mapping_plan(args.scene,args.manifest,args.level_name,args.column,args.output)
    elif cmd=="frame-batch-inspect": out=inspect_frame_files(args.files,args.start,args.end)
    elif cmd=="frame-batch-import": out=import_frame_batch(s,args.project_id,args.shot_id,args.files,args.fps,args.start,args.end,args.allow_incomplete)
    elif cmd=="frame-batch-preview": out=create_batch_preview(args.manifest)
    elif cmd=="frame-batch-list": out=list_frame_batches(s,args.project_id,args.shot_id)
    elif cmd=="frame-batch-rollback": out=rollback_frame_batch(s,args.batch_id)
    elif cmd=="krita-check": out=probe_krita(args.executable)
    elif cmd=="krita-template":
        project=s.db.one("SELECT id FROM projects WHERE id=?",(args.project_id,))
        if not project: raise SystemExit("Project not found")
        folder=s.root/s.config["projects_dir"]/args.project_id/"assets"
        out=create_ora_template(folder/f"{args.name}.ora",args.width,args.height)
    elif cmd=="krita-export":
        project=s.db.one("SELECT id FROM projects WHERE id=?",(args.project_id,))
        if not project: raise SystemExit("Project not found")
        folder=s.root/s.config["projects_dir"]/args.project_id
        out=export_document(args.source,folder,args.executable,args.timeout,args.overwrite)
    elif cmd=="provider-check":
        try: out=build_provider(s.config).health_check()
        except ProviderError as exc: out={"status":"NOT_CONFIGURED","reason":str(exc)}
    elif cmd=="director-run": out=DirectorRunner(s).run(args.project_id,args.goal,args.max_tokens)
    elif cmd=="experts": out=s.db.rows("SELECT * FROM experts ORDER BY role")
    elif cmd=="project-create": out=s.create_project(args.name,args.description)
    elif cmd=="projects": out=s.list_projects()
    elif cmd=="project-status": out=s.set_project_status(args.project_id,args.status)
    elif cmd=="task-create": out=s.create_task(args.project_id,args.title,args.role,args.objective,args.priority)
    elif cmd=="task-update": out=s.update_task(args.task_id,args.status,args.deliverable)
    elif cmd=="shot-create": out=s.create_shot(args.project_id,args.title,args.sequence,args.description,args.fps,args.start,args.end)
    elif cmd=="asset-add": out=s.register_asset(args.project_id,args.kind,args.path,args.shot_id,args.notes)
    elif cmd=="asset-lock": out=s.lock_asset(args.asset_id,not args.unlock)
    elif cmd=="asset-revise": out=s.revise_asset(args.asset_id,args.new_file,args.reason)
    elif cmd=="frame-add": out=s.add_frame(args.shot_id,args.frame_no,args.path,args.width,args.height)
    elif cmd=="frame-check": out=s.frame_manifest(args.shot_id)
    elif cmd=="quality": out=s.quality_report(args.project_id)
    elif cmd=="defect-add": out=s.add_defect(args.project_id,args.severity,args.category,args.description,args.shot_id,args.frame_no)
    elif cmd=="logs": out=s.events()
    else: raise SystemExit("Unknown command")
    dump(out)
    return 0

if __name__=="__main__": raise SystemExit(main())
