from __future__ import annotations
import argparse, json
from pathlib import Path
from .core import Studio
from .bootstrap import build_environment_report
from .install_plan import build_install_plan
from .venv_manager import apply_venv_setup
from .supply_chain import verify_artifact
from .approval_gates import evaluate_approval_record
from .install_execution import build_install_execution_plan
from .install_verification import verify_installed_tool
from .alternative_routes import recommend_alternative_routes
from .task_engine import ProductionTaskEngine
from .tools import detect_tools
from .preflight import preflight_project
from .project_export import export_project_archive
from .backup import create_backup, restore_backup
from .rendering import render_shot
from .providers import build_provider, build_image_provider, ProviderError
from .director import DirectorRunner
from .inbetween import (create_inbetween_job, run_inbetween_job, retry_inbetween_job, cancel_inbetween_job, get_inbetween_job, approve_inbetween_frame, reject_inbetween_frame)
from .inbetween_bridge import create_inbetween_frame_batch
from .blender import probe_blender, inspect_blend, render_blend_frames
from .krita import create_ora_template, export_document, probe_krita
from .opentoonz import probe_opentoonz
from .opentoonz_scene import inspect_scene, create_mapping_plan
from .opentoonz_package import (create_opentoonz_import_package, verify_opentoonz_import_package, mark_opentoonz_package_imported, mark_opentoonz_package_detached, rollback_opentoonz_import_package, list_opentoonz_import_packages)
from .frames import inspect_frame_files, import_frame_batch, create_batch_preview, list_frame_batches, rollback_frame_batch
from .frameops import create_verify_job, run_job, resume_job, retry_failed, cancel_job, create_fps_plan, approve_fps_plan, execute_fps_plan, rollback_fps_conversion, diff_batches
from .reference_assets import add_reference_asset, list_reference_assets, set_reference_asset_status, revise_reference_asset, lock_reference_asset
from .shot_references import bind_shot_reference, unbind_shot_reference, set_primary_shot_reference, get_shot_references, build_shot_reference_manifest
from .image_inspection import inspect_images, validate_images
from .quality_checks import audit_image_quality
from .continuity import audit_shot_continuity
from .quality_review import create_quality_review, create_visual_quality_review, list_quality_reviews, review_quality_finding, quality_review_history, create_pose_quality_review
from .pose_audit import audit_shot_pose_continuity
from .continuity_profiles import (
    create_continuity_profile, create_continuity_profile_from_shot,
    add_continuity_profile_reference, remove_continuity_profile_reference,
    delete_continuity_profile, get_continuity_profile, list_continuity_profiles,
    apply_continuity_profile, preview_continuity_profile_application,
    list_continuity_profile_revisions, get_continuity_profile_revision,
    diff_continuity_profile_revisions, restore_continuity_profile_revision,
)
from .asset_library import UnifiedAssetLibrary
from .scene_composition import SceneCompositionSystem
from .storyboard_animatic import StoryboardAnimaticSystem
from .tool_skills import ToolCapabilityCatalog
from .creative_direction import DeepCreativeDirection
from .online_assets import OnlineAssetIntelligence
from .quality_pipeline import QualityPipeline
from .visual_style import VisualStyleSystem
from .review_model import evaluate_script_scores, list_review_perspectives
from .voice_production import VoiceProductionSystem
from .visual_descriptors import HTTPVisualEmbeddingProvider

def dump(obj): print(json.dumps(obj,ensure_ascii=False,indent=2,default=str))
def build_parser():
    p=argparse.ArgumentParser(prog="aianim",description="AI Animation Studio V1.0.0")
    p.add_argument("--version",action="version",version="%(prog)s 1.0.0")
    p.add_argument("--root",default=".",help="Studio workspace root")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("init",help="Initialize studio and run environment/tool checks")
    ec=sub.add_parser("environment-check",help="Run a read-only, unified environment bootstrap check")
    ec.add_argument("--network-target",action="append",default=[],
                    help="Optional host:port to probe using DNS and a TCP handshake only (repeatable, max 5)")
    ec.add_argument("--network-timeout",type=float,default=1.5,
                    help="Per DNS/TCP probe timeout in seconds (capped at 5)")
    ip=sub.add_parser("install-plan",help="Build a read-only dependency installation dry-run plan")
    ip.add_argument("--include-optional",action="store_true",
                    help="Include optional dependencies in the dry-run plan")
    ip.add_argument("--required-only",action="store_true",
                    help="Exclude recommended and optional dependencies")
    vs=sub.add_parser("venv-setup",help="Plan project-local Python dependency isolation; requires --apply to make changes")
    vs.add_argument("--apply",action="store_true",help="Create/reuse .venv and install the project into it")
    vs.add_argument("--with-images",action="store_true",help="Also install the declared optional images extra")
    vs.add_argument("--with-signatures",action="store_true",help="Also install the declared optional cryptography/signature-verification extra")
    vs.add_argument("--timeout",type=float,default=300,help="Maximum timeout per setup command (seconds, capped at 300)")
    va=sub.add_parser("verify-artifact",help="Verify a local artifact against a trusted source allowlist and SHA-256 manifest; performs no download or install")
    va.add_argument("artifact",help="Local artifact file to verify")
    va.add_argument("manifest",help="JSON provenance manifest containing name, version, source_url and sha256")
    va.add_argument("--trusted-source-host",action="append",required=True,help="Explicit trusted HTTPS source hostname (repeatable)")
    va.add_argument("--trusted-ed25519-key",default=None,help="Path to a separately trusted raw 32-byte Ed25519 public key")
    va.add_argument("--signature-required",action="store_true",help="Fail unless a valid Ed25519 signature is present")
    ap=sub.add_parser("approval-check",help="Validate a per-item approval record; never authorizes or executes installation")
    ap.add_argument("item",help="JSON file containing one install-plan item")
    ap.add_argument("record",help="JSON file containing explicit per-gate decisions")
    iep=sub.add_parser("install-execution-plan",help="Build a guarded install execution plan only; never executes commands")
    iep.add_argument("item",help="JSON file containing one install-plan item")
    iep.add_argument("command_file",help="JSON file containing the exact installer argument array")
    iep.add_argument("--rollback-command",default=None,help="Optional JSON file containing an explicit rollback argument array")
    iep.add_argument("--timeout",type=float,default=1800)
    iep.add_argument("--max-attempts",type=int,default=2)
    iep.add_argument("--retryable-exit-code",action="append",type=int,default=None)
    iep.add_argument("--retry-timeouts",action="store_true")
    iep.add_argument("--partial-changes-possible",action="store_true")
    iv=sub.add_parser("verify-installation",help="Read-only post-install version and safest available smoke verification")
    iv.add_argument("dependency_id",choices=["ffmpeg","ffprobe","blender","krita","opentoonz"])
    iv.add_argument("--executable",default=None,help="Optional explicit executable path or PATH command")
    iv.add_argument("--expected-version",default=None,help="Optional literal version substring that must match")
    iv.add_argument("--timeout",type=float,default=30,help="Per-probe timeout in seconds (1–1800)")
    ar=sub.add_parser("alternative-routes",help="Propose explicit fallback production routes without installing or switching tools")
    ar.add_argument("dependency_id",choices=["python","ffmpeg","ffprobe","krita","opentoonz","blender","pillow"])
    ar.add_argument("--available-tool",action="append",default=[],help="Tool id confirmed available in the environment (repeatable); omit to probe local tools")
    ar.add_argument("--required-capability",action="append",default=None,help="Required capability that must not be dropped (repeatable)")
    ar.add_argument("--quality-floor",choices=["preserve","allow_reduced","allow_deferred"],default="preserve")
    sub.add_parser("provider-check",help="Check LLM provider configuration without sending a request")
    op=sub.add_parser("opentoonz-check",help="Detect OpenToonz and perform a non-destructive version probe")
    op.add_argument("--executable",default=None)
    oi=sub.add_parser("opentoonz-scene-inspect",help="Read-only inspect an OpenToonz .tnz scene")
    oi.add_argument("scene")
    mp=sub.add_parser("opentoonz-map-plan",help="Create a non-destructive frame-batch to OpenToonz mapping proposal")
    mp.add_argument("scene"); mp.add_argument("manifest"); mp.add_argument("--level-name",required=True)
    mp.add_argument("--column",type=int,default=1); mp.add_argument("--output")
    opkg=sub.add_parser("opentoonz-package-frames",help="Stage a verified raster sequence under an OpenToonz project's +extras folder; .tnz remains untouched")
    opkg.add_argument("batch_id"); opkg.add_argument("scene"); opkg.add_argument("--project-root",required=True)
    opkg.add_argument("--level-name",required=True); opkg.add_argument("--column",type=int,default=1)
    opkg.add_argument("--start-row",type=int,default=1)
    opv=sub.add_parser("opentoonz-package-verify",help="Verify an OpenToonz import package and all staged frame hashes")
    opv.add_argument("package_id")
    opi=sub.add_parser("opentoonz-package-mark-imported",help="Record that the level was manually loaded and the .tnz scene saved")
    opi.add_argument("package_id"); opi.add_argument("--confirm",action="store_true",required=True)
    opd=sub.add_parser("opentoonz-package-mark-detached",help="Record that the level was removed from the scene and the scene saved")
    opd.add_argument("package_id"); opd.add_argument("--confirm",action="store_true",required=True)
    opr=sub.add_parser("opentoonz-package-rollback",help="Archive an unused/detached OpenToonz import package without deleting it")
    opr.add_argument("package_id"); opr.add_argument("--confirm-unused",action="store_true",required=True)
    opl=sub.add_parser("opentoonz-package-list",help="List OpenToonz import packages")
    opl.add_argument("--project-id")
    kp=sub.add_parser("krita-check",help="Detect Krita and probe its command-line executable")
    kp.add_argument("--executable",default=None)
    kt=sub.add_parser("krita-template",help="Create a layered OpenRaster canvas inside a project")
    kt.add_argument("project_id"); kt.add_argument("--name",default="starter-canvas"); kt.add_argument("--width",type=int,default=1920); kt.add_argument("--height",type=int,default=1080)
    ke=sub.add_parser("krita-export",help="Export a safe project copy of a .kra/.ora document to PNG")
    ke.add_argument("project_id"); ke.add_argument("source"); ke.add_argument("--executable",default=None); ke.add_argument("--timeout",type=int,default=120); ke.add_argument("--overwrite",action="store_true")
    bc=sub.add_parser("blender-check",help="Detect Blender and perform a non-destructive version probe")
    bc.add_argument("--executable",default=None)
    bi_bl=sub.add_parser("blender-inspect",help="Read-only headless inspection of a Blender .blend scene")
    bi_bl.add_argument("blend_file"); bi_bl.add_argument("--executable",default=None); bi_bl.add_argument("--timeout",type=int,default=60)
    br_bl=sub.add_parser("blender-render",help="Safely copy a .blend file and render PNG frames headlessly into project exports")
    br_bl.add_argument("project_id"); br_bl.add_argument("blend_file"); br_bl.add_argument("--frame-start",type=int,default=None); br_bl.add_argument("--frame-end",type=int,default=None)
    br_bl.add_argument("--executable",default=None); br_bl.add_argument("--timeout",type=int,default=600); br_bl.add_argument("--overwrite",action="store_true")
    dr=sub.add_parser("director-run",help="Run sequential AI expert handoff pipeline")
    dr.add_argument("project_id"); dr.add_argument("--goal",required=True); dr.add_argument("--max-tokens",type=int,default=1800)
    sub.add_parser("experts",help="List registered experts")
    c=sub.add_parser("project-create"); c.add_argument("name"); c.add_argument("--description",default="")
    sub.add_parser("projects",help="List projects")
    s=sub.add_parser("project-status"); s.add_argument("project_id"); s.add_argument("status")
    t=sub.add_parser("task-create"); t.add_argument("project_id"); t.add_argument("title"); t.add_argument("role"); t.add_argument("objective"); t.add_argument("--priority",default="NORMAL")
    u=sub.add_parser("task-update"); u.add_argument("task_id"); u.add_argument("status"); u.add_argument("--deliverable",default="")
    ptc=sub.add_parser("production-task-create",help="Create a task in the unified Production Task Engine")
    ptc.add_argument("project_id"); ptc.add_argument("title"); ptc.add_argument("--task-type",default="GENERAL")
    ptc.add_argument("--role",default=""); ptc.add_argument("--objective",default="")
    ptc.add_argument("--priority",default="NORMAL"); ptc.add_argument("--max-attempts",type=int,default=3)
    ptc.add_argument("--inputs",default="{}",help="JSON object")
    ptl=sub.add_parser("production-task-list",help="List one page of unified production tasks")
    ptl.add_argument("--project-id"); ptl.add_argument("--status"); ptl.add_argument("--task-type")
    ptl.add_argument("--limit",type=int,default=200); ptl.add_argument("--offset",type=int,default=0,help="Skip this many tasks; keep paging while a full page returns")
    ptl.add_argument("--lease-owner",help="Only tasks currently held by this worker")
    pts=sub.add_parser("production-task-show",help="Show one task and its append-only event history")
    pts.add_argument("task_id")
    ptcl=sub.add_parser("production-task-claim",help="Claim a READY/QUEUED task with a worker lease")
    ptcl.add_argument("task_id"); ptcl.add_argument("worker_id"); ptcl.add_argument("--lease-seconds",type=int,default=1800)
    ptcn=sub.add_parser("production-task-claim-next",help="Atomically claim the next highest-priority task in a project")
    ptcn.add_argument("project_id"); ptcn.add_argument("worker_id"); ptcn.add_argument("--lease-seconds",type=int,default=1800)
    ptf=sub.add_parser("production-task-finish",help="Finish or advance a running task as its lease owner")
    ptf.add_argument("task_id"); ptf.add_argument("worker_id")
    ptf.add_argument("status",choices=["WAITING_APPROVAL","REVIEWING","REVISION_REQUIRED","COMPLETED","FAILED","BLOCKED"])
    ptf.add_argument("--deliverable",default=None); ptf.add_argument("--error",default=None)
    ptac=sub.add_parser("production-task-ack-cancel",help="Acknowledge a pending cancellation at a safe worker boundary")
    ptac.add_argument("task_id"); ptac.add_argument("worker_id")
    ptcp=sub.add_parser("production-task-checkpoint",help="Save progress/checkpoint for the lease owner")
    ptcp.add_argument("task_id"); ptcp.add_argument("worker_id"); ptcp.add_argument("progress",type=float)
    ptcp.add_argument("--data",default="{}",help="JSON object")
    pth=sub.add_parser("production-task-heartbeat",help="Extend the current worker lease")
    pth.add_argument("task_id"); pth.add_argument("worker_id"); pth.add_argument("--lease-seconds",type=int,default=1800)
    ptr=sub.add_parser("production-task-retry",help="Retry a failed or blocked task within its attempt budget")
    ptr.add_argument("task_id")
    ptca=sub.add_parser("production-task-cancel",help="Request cancellation at a safe worker boundary")
    ptca.add_argument("task_id")
    ptrs=sub.add_parser("production-task-resume-expired",help="Recover a task after its worker lease expires")
    ptrs.add_argument("task_id")
    sh=sub.add_parser("shot-create"); sh.add_argument("project_id"); sh.add_argument("title"); sh.add_argument("--sequence",type=int,default=1); sh.add_argument("--fps",type=int,default=24); sh.add_argument("--start",type=int,default=1); sh.add_argument("--end",type=int,default=1); sh.add_argument("--description",default="")
    a=sub.add_parser("asset-add"); a.add_argument("project_id"); a.add_argument("kind"); a.add_argument("path"); a.add_argument("--shot-id"); a.add_argument("--notes",default="")
    l=sub.add_parser("asset-lock"); l.add_argument("asset_id"); l.add_argument("--unlock",action="store_true")
    r=sub.add_parser("asset-revise"); r.add_argument("asset_id"); r.add_argument("new_file"); r.add_argument("--reason",required=True)
    ar=sub.add_parser("asset-restore",help="Restore a historical asset version as a new audited version")
    ar.add_argument("asset_id"); ar.add_argument("version",type=int); ar.add_argument("--reason",default="")
    ra=sub.add_parser("reference-asset-add",help="Import a versioned character/scene/prop/style reference into the project library")
    ra.add_argument("project_id"); ra.add_argument("category",choices=["character","scene","prop","style"])
    ra.add_argument("name"); ra.add_argument("source_path"); ra.add_argument("--description",default="")
    ra.add_argument("--tag",action="append",default=[]); ra.add_argument("--metadata",default="{}")
    rl=sub.add_parser("reference-asset-list",help="List/search reference assets in a project")
    rl.add_argument("project_id"); rl.add_argument("--category",choices=["character","scene","prop","style"])
    rl.add_argument("--status",choices=["DRAFT","APPROVED","ARCHIVED"]); rl.add_argument("--tag")
    rap=sub.add_parser("reference-asset-approve",help="Approve a draft reference asset")
    rap.add_argument("asset_id"); rap.add_argument("--reason",default="")
    rar=sub.add_parser("reference-asset-archive",help="Archive a reference asset without deleting its files")
    rar.add_argument("asset_id"); rar.add_argument("--reason",default="")
    rrev=sub.add_parser("reference-asset-revise",help="Add a new immutable reference asset version")
    rrev.add_argument("asset_id"); rrev.add_argument("source_path"); rrev.add_argument("--reason",required=True)
    rlock=sub.add_parser("reference-asset-lock",help="Lock or unlock a reference asset")
    rlock.add_argument("asset_id"); rlock.add_argument("--unlock",action="store_true")
    srb=sub.add_parser("shot-reference-bind",help="Bind an approved reference asset to a Shot")
    srb.add_argument("shot_id"); srb.add_argument("asset_id")
    srb.add_argument("--usage",choices=["identity","environment","prop","visual_style"])
    srb.add_argument("--primary",action="store_true"); srb.add_argument("--weight",type=int,default=100)
    srb.add_argument("--notes",default="")
    sru=sub.add_parser("shot-reference-unbind",help="Remove a Shot/reference association without deleting the asset")
    sru.add_argument("shot_id"); sru.add_argument("asset_id")
    srp=sub.add_parser("shot-reference-set-primary",help="Set the primary reference for a Shot usage")
    srp.add_argument("shot_id"); srp.add_argument("asset_id")
    srl=sub.add_parser("shot-reference-list",help="List references bound to a Shot")
    srl.add_argument("shot_id"); srl.add_argument("--include-archived",action="store_true")
    srm=sub.add_parser("shot-reference-manifest",help="Build a deterministic approved-only reference manifest for AI workflows")
    srm.add_argument("shot_id")
    cp=sub.add_parser("continuity-profile-create",help="Create a reusable project-wide reference profile")
    cp.add_argument("project_id"); cp.add_argument("name"); cp.add_argument("--description",default="")
    cpf=sub.add_parser("continuity-profile-from-shot",help="Capture a Shot's approved references as a reusable continuity profile")
    cpf.add_argument("shot_id"); cpf.add_argument("name"); cpf.add_argument("--description",default="")
    cpl=sub.add_parser("continuity-profile-list",help="List reusable continuity profiles in a project")
    cpl.add_argument("project_id")
    cps=sub.add_parser("continuity-profile-show",help="Show a reusable continuity profile and its current reference status")
    cps.add_argument("profile_id")
    cpa=sub.add_parser("continuity-profile-add",help="Add an approved reference asset to a continuity profile")
    cpa.add_argument("profile_id"); cpa.add_argument("asset_id")
    cpa.add_argument("--usage",choices=["identity","environment","prop","visual_style"])
    cpa.add_argument("--primary",action="store_true"); cpa.add_argument("--weight",type=int,default=100)
    cpa.add_argument("--notes",default="")
    cpa.add_argument("--expected-revision",type=int,default=None,
                     help="Apply only if the profile is still at this revision (optimistic concurrency guard)")
    cpr=sub.add_parser("continuity-profile-remove",help="Remove a reference from a continuity profile")
    cpr.add_argument("profile_id"); cpr.add_argument("asset_id")
    cpr.add_argument("--expected-revision",type=int,default=None,
                     help="Apply only if the profile is still at this revision")
    cpd=sub.add_parser("continuity-profile-delete",help="Delete a reusable continuity profile without deleting its assets")
    cpd.add_argument("profile_id")
    cph=sub.add_parser("continuity-profile-history",help="List immutable revisions of a continuity profile")
    cph.add_argument("profile_id")
    cprv=sub.add_parser("continuity-profile-revision",help="Show and verify an immutable continuity profile revision")
    cprv.add_argument("profile_id"); cprv.add_argument("revision",type=int)
    cpdf=sub.add_parser("continuity-profile-diff",help="Compare two verified immutable continuity profile revisions")
    cpdf.add_argument("profile_id"); cpdf.add_argument("from_revision",type=int); cpdf.add_argument("to_revision",type=int)
    cprs=sub.add_parser("continuity-profile-restore",help="Restore a verified profile revision as a new immutable revision")
    cprs.add_argument("profile_id"); cprs.add_argument("revision",type=int)
    cprs.add_argument("--expected-revision",type=int,default=None,
                      help="Refuse restore if the current profile revision has changed")
    cpp=sub.add_parser("continuity-profile-preview",help="Preview profile changes without modifying Shot references")
    cpp.add_argument("profile_id"); cpp.add_argument("shot_id")
    cpp.add_argument("--replace-primary",action="store_true",
                     help="Preview explicit replacement of existing primary references")
    cpx=sub.add_parser("continuity-profile-apply",help="Apply a profile to another Shot; existing bindings are preserved by default")
    cpx.add_argument("profile_id"); cpx.add_argument("shot_id")
    cpx.add_argument("--replace-primary",action="store_true",
                     help="Explicitly replace existing primary references for usages in this profile")
    f=sub.add_parser("frame-add"); f.add_argument("shot_id"); f.add_argument("frame_no",type=int); f.add_argument("path"); f.add_argument("--width",type=int,required=True); f.add_argument("--height",type=int,required=True)
    m=sub.add_parser("frame-check"); m.add_argument("shot_id")
    sca=sub.add_parser("shot-continuity-audit",help="Read-only visual similarity and abrupt-change audit for registered Shot frames")
    sca.add_argument("shot_id"); sca.add_argument("--duplicate-distance",type=int,default=2)
    sca.add_argument("--abrupt-threshold",type=float,default=0.40)
    sca.add_argument("--flicker-threshold",type=float,default=0.20)
    sca.add_argument("--color-drift-threshold",type=float,default=0.18)
    sca.add_argument("--local-flicker-threshold",type=float,default=0.22)
    qrc=sub.add_parser("quality-review-create",help="Create human-review candidates from the read-only Shot continuity audit")
    qrc.add_argument("shot_id"); qrc.add_argument("--duplicate-distance",type=int,default=2)
    qrc.add_argument("--abrupt-threshold",type=float,default=0.40)
    qrc.add_argument("--flicker-threshold",type=float,default=0.20)
    qrc.add_argument("--color-drift-threshold",type=float,default=0.18)
    qrc.add_argument("--local-flicker-threshold",type=float,default=0.22)
    qrviz=sub.add_parser("quality-review-visual-create",help="Create human-review candidates by comparing Shot frames with approved character/scene/prop/style references")
    qrviz.add_argument("shot_id"); qrviz.add_argument("--threshold",type=float,default=0.22)
    qrviz.add_argument("--max-frames",type=int,default=500)
    qrviz.add_argument("--provider",choices=["builtin","http-embedding"],default="builtin")
    qrviz.add_argument("--endpoint",help="HTTP image-embedding endpoint; required for http-embedding")
    qrviz.add_argument("--model",help="Embedding model identifier; required for http-embedding")
    qrviz.add_argument("--api-key-env",default="AIANIM_VISUAL_EMBEDDING_API_KEY",
                       help="Environment variable name holding the optional API key (never the key itself)")
    qrviz.add_argument("--timeout",type=float,default=30)
    qrviz.add_argument("--allow-network-upload",action="store_true",
                       help="Explicitly permit uploading Shot frames and references to the configured endpoint")
    pose=sub.add_parser("pose-continuity-audit",help="Audit externally supplied per-frame pose keypoint sidecars")
    pose.add_argument("shot_id"); pose.add_argument("--jump-threshold",type=float,default=0.25)
    pose.add_argument("--jitter-threshold",type=float,default=0.12)
    pose.add_argument("--min-confidence",type=float,default=0.25)
    pose.add_argument("--min-common-keypoints",type=int,default=4)
    pose.add_argument("--max-frames",type=int,default=500)
    qpose=sub.add_parser("quality-review-pose-create",help="Create human-review findings from pose keypoint sidecars")
    qpose.add_argument("shot_id"); qpose.add_argument("--jump-threshold",type=float,default=0.25)
    qpose.add_argument("--jitter-threshold",type=float,default=0.12)
    qpose.add_argument("--min-confidence",type=float,default=0.25)
    qpose.add_argument("--min-common-keypoints",type=int,default=4)
    qpose.add_argument("--max-frames",type=int,default=500)
    qrl=sub.add_parser("quality-review-list",help="List persistent animation quality review findings")
    qrl.add_argument("--shot-id"); qrl.add_argument("--status",choices=["OPEN","ACCEPTED","REJECTED","RESOLVED","WAIVED"])
    qrv=sub.add_parser("quality-review-decide",help="Record a human decision for an OPEN finding")
    qrv.add_argument("finding_id"); qrv.add_argument("decision",choices=["ACCEPTED","REJECTED","RESOLVED","WAIVED"])
    qrv.add_argument("--reviewer",required=True); qrv.add_argument("--note",default="")
    qrh=sub.add_parser("quality-review-history",help="Show the append-only review decision history")
    qrh.add_argument("finding_id")
    bi=sub.add_parser("frame-batch-inspect",help="Validate a numbered raster image sequence without importing")
    bi.add_argument("files",nargs="+"); bi.add_argument("--start",type=int); bi.add_argument("--end",type=int)
    pfp=sub.add_parser('project-preflight',help='Run read-only release readiness checks for a project')
    pfp.add_argument('project_id')
    pex=sub.add_parser('project-export',help='Create and verify a SHA-256 manifested project ZIP')
    pex.add_argument('project_id'); pex.add_argument('output_path')
    cb=sub.add_parser('backup-create',help='Create a verified portable Studio backup')
    cb.add_argument('output_path')
    rb=sub.add_parser('backup-restore',help='Verify and restore a backup into a new or empty directory')
    rb.add_argument('archive_path'); rb.add_argument('destination')
    rs=sub.add_parser('render-shot',help='Render registered shot frames with FFmpeg and write a verified report')
    rs.add_argument('shot_id'); rs.add_argument('output_path'); rs.add_argument('--ffmpeg-path'); rs.add_argument('--timeout',type=int,default=1800)
    rs.add_argument('--audio',default=None,help='Optional audio track inside the project directory')
    rs.add_argument('--crf',type=int,default=None,help='Optional constant rate factor quality setting')
    fii=sub.add_parser("frame-image-inspect",help="Inspect image dimensions, color mode, bit depth, alpha and ICC profile")
    fii.add_argument("files",nargs="+")
    iqa=sub.add_parser("image-quality-audit",help="Create read-only blank/blur image quality candidates for human review")
    iqa.add_argument("files",nargs="+"); iqa.add_argument("--blank-stddev-threshold",type=float,default=2.0); iqa.add_argument("--blur-edge-threshold",type=float,default=4.0)
    fiv=sub.add_parser("frame-image-validate",help="Validate frame image profile and expected canvas specifications")
    fiv.add_argument("files",nargs="+"); fiv.add_argument("--width",type=int); fiv.add_argument("--height",type=int)
    fiv.add_argument("--color-space",choices=["RGB","GRAYSCALE","CMYK","INDEXED","YCBCR","LAB","OTHER"])
    fiv.add_argument("--bit-depth",type=int); fiv.add_argument("--alpha-policy",choices=["any","required","forbidden"],default="any")
    fiv.add_argument("--require-icc",action="store_true"); fiv.add_argument("--allow-mixed-profile",action="store_true")
    b=sub.add_parser("frame-batch-import",help="Copy and register a numbered PNG sequence into a shot")
    b.add_argument("project_id"); b.add_argument("shot_id"); b.add_argument("files",nargs="+")
    b.add_argument("--fps",type=int); b.add_argument("--start",type=int); b.add_argument("--end",type=int); b.add_argument("--allow-incomplete",action="store_true")
    bp=sub.add_parser("frame-batch-preview",help="Generate a contact sheet and animated GIF for an imported batch")
    bp.add_argument("manifest")
    bl=sub.add_parser("frame-batch-list",help="List imported frame batches for a project")
    bl.add_argument("project_id"); bl.add_argument("--shot-id")
    br=sub.add_parser("frame-batch-rollback",help="Archive a batch and unregister its frames without deleting files")
    br.add_argument("batch_id")
    fv=sub.add_parser("frame-ops-create-verify",help="Create a persistent frame verification job for an imported batch")
    fv.add_argument("batch_id"); fv.add_argument("--batch-size",type=int,default=25)
    fr=sub.add_parser("frame-ops-run",help="Verify the next persisted batch of frames")
    fr.add_argument("job_id"); fr.add_argument("--batch-size",type=int)
    fres=sub.add_parser("frame-ops-resume",help="Resume pending checkpoints after a pause or interruption")
    fres.add_argument("job_id"); fres.add_argument("--batch-size",type=int)
    fretry=sub.add_parser("frame-ops-retry",help="Retry failed frame checkpoints")
    fretry.add_argument("job_id"); fretry.add_argument("--frame-no",type=int)
    fc=sub.add_parser("frame-ops-cancel",help="Request cancellation of a FrameOps job")
    fc.add_argument("job_id")
    fp=sub.add_parser("frame-fps-plan",help="Create a non-destructive FPS conversion plan")
    fp.add_argument("batch_id"); fp.add_argument("target_fps",type=int)
    fp.add_argument("--strategy",choices=["keep-frame-numbers","resample","drop-frames","duplicate-frames"],default="keep-frame-numbers")
    fpa=sub.add_parser("frame-fps-approve",help="Approve an FPS plan for explicit execution")
    fpa.add_argument("plan_id"); fpa.add_argument("--confirm",action="store_true",required=True)
    fpe=sub.add_parser("frame-fps-execute",help="Execute an approved FPS plan and create a reversible output batch")
    fpe.add_argument("plan_id")
    fpr=sub.add_parser("frame-fps-rollback",help="Restore the source batch and archive converted output")
    fpr.add_argument("plan_id")
    fd=sub.add_parser("frame-batch-diff",help="Compare two imported frame batches")
    fd.add_argument("left_batch_id"); fd.add_argument("right_batch_id")
    ip=sub.add_parser("image-provider-check",help="Check image-generation provider configuration without sending a request")
    ibc=sub.add_parser("inbetween-create",help="Create a checkpointed AI in-between job from two registered keyframes")
    ibc.add_argument("shot_id"); ibc.add_argument("start_frame",type=int); ibc.add_argument("end_frame",type=int)
    ibc.add_argument("--prompt",required=True)
    ibr=sub.add_parser("inbetween-run",help="Generate pending in-between frames; outputs remain pending human review")
    ibr.add_argument("job_id"); ibr.add_argument("--max-frames",type=int)
    ibretry=sub.add_parser("inbetween-retry",help="Retry failed in-between frame checkpoints")
    ibretry.add_argument("job_id"); ibretry.add_argument("--frame-no",type=int)
    ibs=sub.add_parser("inbetween-status",help="Show in-between job and per-frame review states")
    ibs.add_argument("job_id")
    ibcancel=sub.add_parser("inbetween-cancel",help="Cancel an in-between job at the next safe frame boundary")
    ibcancel.add_argument("job_id")
    ibapprove=sub.add_parser("inbetween-approve",help="Approve one generated in-between frame into the project frame registry")
    ibapprove.add_argument("job_id"); ibapprove.add_argument("frame_no",type=int)
    ibreject=sub.add_parser("inbetween-reject",help="Reject one generated in-between frame with a reason")
    ibreject.add_argument("job_id"); ibreject.add_argument("frame_no",type=int); ibreject.add_argument("--reason",required=True)
    ibbatch=sub.add_parser("inbetween-batch-create",help="Create a provenance-preserving FrameOps batch from a fully approved in-between job")
    ibbatch.add_argument("job_id"); ibbatch.add_argument("--batch-size",type=int,default=25)
    q=sub.add_parser("quality"); q.add_argument("project_id")
    d=sub.add_parser("defect-add"); d.add_argument("project_id"); d.add_argument("severity"); d.add_argument("category"); d.add_argument("description"); d.add_argument("--shot-id"); d.add_argument("--frame-no",type=int)
    sub.add_parser("logs",help="Show recent audit events")
    ua_add=sub.add_parser("asset-library-add",help="Register an asset in the unified V2 Asset Library")
    ua_add.add_argument("project_id"); ua_add.add_argument("asset_type"); ua_add.add_argument("name"); ua_add.add_argument("path")
    ua_add.add_argument("--shot-id"); ua_add.add_argument("--status",default="DRAFT"); ua_add.add_argument("--source-kind",default="LOCAL_ARTWORK")
    ua_add.add_argument("--license",default=""); ua_add.add_argument("--notes",default="")
    ua_ls=sub.add_parser("asset-library-list",help="List assets in the unified V2 Asset Library")
    ua_ls.add_argument("--project-id"); ua_ls.add_argument("--asset-type"); ua_ls.add_argument("--status")
    ua_ls.add_argument("--limit",type=int,default=200); ua_ls.add_argument("--offset",type=int,default=0)
    ua_sync=sub.add_parser("asset-library-sync-legacy",help="Idempotently import legacy assets/reference_assets")
    ua_sync.add_argument("--project-id")
    ua_lk=sub.add_parser("asset-library-lock",help="Lock or unlock a unified asset")
    ua_lk.add_argument("asset_id"); ua_lk.add_argument("--unlock",action="store_true")
    qp_add=sub.add_parser("quality-pipeline-add",help="Create a three-tier quality finding (TECHNICAL/VISUAL/ARTISTIC)")
    qp_add.add_argument("project_id"); qp_add.add_argument("tier",choices=["TECHNICAL","VISUAL","ARTISTIC"])
    qp_add.add_argument("category"); qp_add.add_argument("severity",choices=["INFO","WARNING","MAJOR","CRITICAL"])
    qp_add.add_argument("description"); qp_add.add_argument("--shot-id")
    qp_ls=sub.add_parser("quality-pipeline-list",help="List unified quality findings")
    qp_ls.add_argument("--project-id"); qp_ls.add_argument("--tier"); qp_ls.add_argument("--status")
    qp_dec=sub.add_parser("quality-pipeline-decide",help="Record a human decision on a unified finding")
    qp_dec.add_argument("finding_id"); qp_dec.add_argument("decision",choices=["ACCEPTED","REJECTED","RESOLVED","WAIVED"])
    qp_dec.add_argument("--reviewer",required=True); qp_dec.add_argument("--note",default="")
    qp_rc=sub.add_parser("quality-pipeline-recheck",help="Record recheck pass/fail on a resolved finding")
    qp_rc.add_argument("finding_id"); qp_rc.add_argument("--actor",required=True); qp_rc.add_argument("--passed",action="store_true"); qp_rc.add_argument("--note",default="")
    qp_gate=sub.add_parser("quality-pipeline-gate",help="Compute three-tier hard-gate summary")
    qp_gate.add_argument("project_id")
    qp_sync=sub.add_parser("quality-pipeline-sync-legacy",help="Idempotently import legacy defects and quality_review_findings")
    qp_sync.add_argument("--project-id")
    vs_add=sub.add_parser("visual-style-create",help="Create a three-axis Visual Style profile")
    vs_add.add_argument("project_id"); vs_add.add_argument("name")
    vs_add.add_argument("--style",default="{}"); vs_add.add_argument("--technique",default="{}"); vs_add.add_argument("--render-recipe",default="{}")
    vs_ls=sub.add_parser("visual-style-list",help="List Visual Style profiles")
    vs_ls.add_argument("--project-id"); vs_ls.add_argument("--status")
    vs_ap=sub.add_parser("visual-style-approve",help="Approve a Visual Style profile")
    vs_ap.add_argument("style_id")
    sub.add_parser("review-perspectives",help="List the four canonical V2 review perspectives")
    sc_ev=sub.add_parser("script-score",help="Evaluate five-dimension script scores (subjective rubric)")
    sc_ev.add_argument("scores_json"); sc_ev.add_argument("--perspective",default="screenwriter")
    vp_add=sub.add_parser("voice-profile-create",help="Design a character voice profile (Voice Design)")
    vp_add.add_argument("project_id"); vp_add.add_argument("character_name")
    vp_add.add_argument("--language",default="zh-CN"); vp_add.add_argument("--mode",default="HUMAN_RECORDING")
    vp_add.add_argument("--license-notes",default="")
    vp_ap=sub.add_parser("voice-profile-approve",help="Approve a character voice profile audition")
    vp_ap.add_argument("profile_id"); vp_ap.add_argument("audition")
    vc_imp=sub.add_parser("voice-clip-import",help="Import a project-scoped voice audio clip into Unified Asset Library")
    vc_imp.add_argument("profile_id"); vc_imp.add_argument("audio_path"); vc_imp.add_argument("line_text")
    vc_imp.add_argument("--shot-id"); vc_imp.add_argument("--duration-ms",type=int,default=None)
    vc_sync=sub.add_parser("voice-clip-sync",help="Attach shot frame range and lip-sync cues to a voice clip")
    vc_sync.add_argument("clip_id"); vc_sync.add_argument("start_frame",type=int); vc_sync.add_argument("end_frame",type=int)
    vc_ls=sub.add_parser("voice-clip-list",help="List voice clips for a project")
    vc_ls.add_argument("project_id"); vc_ls.add_argument("--shot-id")
    scx_add=sub.add_parser("scene-context-create",help="Create a SceneContextSpec (V2-1742)")
    scx_add.add_argument("project_id"); scx_add.add_argument("scene_code"); scx_add.add_argument("location_type")
    scx_add.add_argument("--purpose",default=""); scx_add.add_argument("--time-of-day",default="day")
    scx_add.add_argument("--event-summary",default=""); scx_add.add_argument("--capacity",type=int,default=20)
    scx_add.add_argument("--solitude-required",action="store_true")
    ppl_add=sub.add_parser("population-plan-create",help="Create a PopulationPlan for a scene/shot (V2-1745)")
    ppl_add.add_argument("scene_context_id"); ppl_add.add_argument("--shot-id",default="")
    ppl_add.add_argument("--shot-framing",default="WIDE"); ppl_add.add_argument("--medium",default="2D")
    ppl_add.add_argument("--roster-json",default="[]")
    env_add=sub.add_parser("environment-layout-create",help="Create an EnvironmentLayout (V2-1754)")
    env_add.add_argument("scene_context_id"); env_add.add_argument("--template",default="")
    env_add.add_argument("--anchors-json",default="{}")
    cov_add=sub.add_parser("composition-override-record",help="Record an approved solitude/low-density override (V2-1753)")
    cov_add.add_argument("scene_context_id"); cov_add.add_argument("override_type"); cov_add.add_argument("reason")
    cov_add.add_argument("--approved-by",required=True); cov_add.add_argument("--shot-id",default="")
    sca=sub.add_parser("composition-audit",help="Audit actual shot population and layout coverage (V2-1768..1773)")
    sca.add_argument("scene_context_id"); sca.add_argument("population_plan_id"); sca.add_argument("environment_layout_id")
    sca.add_argument("--actual-roster-json",default="[]"); sca.add_argument("--shot-id",default="")
    sca.add_argument("--reference-layout-id",default=None); sca.add_argument("--push-quality-pipeline",action="store_true")
    sb_add=sub.add_parser("storyboard-create",help="Create a multi-shot Storyboard (Ch 27.5 #8)")
    sb_add.add_argument("project_id"); sb_add.add_argument("title"); sb_add.add_argument("--fps",type=int,default=24); sb_add.add_argument("--aspect-ratio",default="16:9")
    sb_pan=sub.add_parser("storyboard-panel-add",help="Add a panel to a Storyboard")
    sb_pan.add_argument("storyboard_id"); sb_pan.add_argument("duration_frames",type=int); sb_pan.add_argument("action_summary")
    sb_pan.add_argument("--shot-id",default=""); sb_pan.add_argument("--scene-code",default=""); sb_pan.add_argument("--framing",default="MEDIUM")
    sb_pan.add_argument("--camera-move",default="STATIC"); sb_pan.add_argument("--image-path",default="")
    sb_cut=sub.add_parser("animatic-cut-plan",help="Build a deterministic Animatic cut plan")
    sb_cut.add_argument("storyboard_id")
    sub.add_parser("tool-catalog-seed",help="Seed default Chapter 29 ToolCapabilityCatalog entries")
    tc_ls=sub.add_parser("tool-catalog-list",help="List ToolSkillManifest entries")
    tc_ls.add_argument("--category"); tc_ls.add_argument("--min-level"); tc_ls.add_argument("--exchange-format")
    cb_add=sub.add_parser("creative-brief-create",help="Create a DEEP_CREATIVE brief (Ch 30)")
    cb_add.add_argument("project_id"); cb_add.add_argument("title"); cb_add.add_argument("--core-intent",default="")
    cb_gate=sub.add_parser("creative-gate-check",help="Evaluate anti-rush gate on a creative brief")
    cb_gate.add_argument("brief_id")
    oa_add=sub.add_parser("online-asset-register",help="Register an online asset discovery candidate (Ch 31)")
    oa_add.add_argument("project_id"); oa_add.add_argument("provider"); oa_add.add_argument("source_url")
    oa_add.add_argument("title"); oa_add.add_argument("asset_kind")
    oa_add.add_argument("--author",default=""); oa_add.add_argument("--license",default="")
    oa_add.add_argument("--commercial",action="store_true"); oa_add.add_argument("--paid",action="store_true")
    tc_pro=sub.add_parser("tool-catalog-promote",help="Promote a ToolSkillManifest level with evidence gate (Ch 29)")
    tc_pro.add_argument("manifest_id"); tc_pro.add_argument("target_level",choices=["L0","L1","L2","L3","L4"])
    tc_pro.add_argument("--benchmark-ref",default=""); tc_pro.add_argument("--evidence-json",default="{}")
    tc_pro.add_argument("--actor",default="user")
    cd_add=sub.add_parser("creative-direction-add",help="Add a materially distinct creative direction (Ch 30)")
    cd_add.add_argument("brief_id"); cd_add.add_argument("label"); cd_add.add_argument("narrative_angle")
    cd_add.add_argument("visual_motif"); cd_add.add_argument("tone_mood"); cd_add.add_argument("production_route")
    cd_add.add_argument("--risks-notes",default="")
    cd_bib=sub.add_parser("creative-bible-update",help="Update one of the 7 core creative Bibles (Ch 30)")
    cd_bib.add_argument("brief_id"); cd_bib.add_argument("bible_name",choices=["story","world","character","scene","visual","cinematic","sound"])
    cd_bib.add_argument("content_json")
    cd_sel=sub.add_parser("creative-direction-select",help="Explicitly select a creative direction (Ch 30)")
    cd_sel.add_argument("brief_id"); cd_sel.add_argument("direction_id"); cd_sel.add_argument("--actor",default="user")
    oa_lic=sub.add_parser("online-asset-verify-license",help="Verify license and author metadata for an online asset candidate (Ch 31)")
    oa_lic.add_argument("candidate_id"); oa_lic.add_argument("--require-commercial",action="store_true")
    oa_app=sub.add_parser("online-asset-approve",help="Record explicit user download/purchase approval (Ch 31)")
    oa_app.add_argument("candidate_id"); oa_app.add_argument("--approved-by",required=True)
    oa_scn=sub.add_parser("online-asset-scan",help="Record quarantine and security scan result (Ch 31)")
    oa_scn.add_argument("candidate_id"); oa_scn.add_argument("--clean",action="store_true")
    oa_scn.add_argument("--sha256",required=True); oa_scn.add_argument("--scanner",required=True)
    oa_imp=sub.add_parser("online-asset-temp-import",help="Record temp-project import and reopen verification (Ch 31)")
    oa_imp.add_argument("candidate_id"); oa_imp.add_argument("--reopen-ok",action="store_true")
    oa_imp.add_argument("--report-json",default="{}")
    return p

def main(argv=None):
    args=build_parser().parse_args(argv); cmd=args.command
    if cmd == 'backup-restore':
        dump(restore_backup(args.archive_path,args.destination)); return 0
    if cmd == "environment-check":
        dump(build_environment_report(Path(args.root), network_targets=args.network_target, network_timeout=args.network_timeout))
        return 0
    if cmd == "install-plan":
        report = build_environment_report(Path(args.root))
        dump(build_install_plan(
            report,
            include_recommended=not args.required_only,
            include_optional=args.include_optional and not args.required_only,
        ))
        return 0
    if cmd == "venv-setup":
        result = apply_venv_setup(
            Path(args.root), with_images=args.with_images, with_signatures=args.with_signatures, apply=args.apply, timeout=args.timeout
        )
        dump(result)
        return 1 if result.get("status") == "FAILED" else 0
    if cmd == "verify-artifact":
        try:
            manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
            public_key = Path(args.trusted_ed25519_key).read_bytes() if args.trusted_ed25519_key else None
            result = verify_artifact(
                args.artifact, manifest, args.trusted_source_host,
                trusted_public_key=public_key, signature_required=args.signature_required,
            )
        except (OSError, ValueError) as exc:
            result = {
                "status": "FAILED", "error": str(exc),
                "installation_performed": False, "network_accessed": False,
                "artifact_executed": False, "ai_video_generation": "PROHIBITED",
            }
        dump(result)
        return 0 if result.get("status") in {"VERIFIED", "HASH_VERIFIED_UNSIGNED"} else 1
    if cmd == "approval-check":
        try:
            item = json.loads(Path(args.item).read_text(encoding="utf-8"))
            record = json.loads(Path(args.record).read_text(encoding="utf-8"))
            result = evaluate_approval_record(item, record)
        except (OSError, ValueError) as exc:
            result = {
                "status": "INVALID_RECORD", "error": str(exc),
                "installation_authorized": False, "identity_verified": False,
                "external_authorization_required": True,
            }
        dump(result)
        return 0 if result.get("status") == "REVIEW_COMPLETE_NOT_AUTHORIZED" else 1
    if cmd == "install-execution-plan":
        try:
            item = json.loads(Path(args.item).read_text(encoding="utf-8"))
            command = json.loads(Path(args.command_file).read_text(encoding="utf-8"))
            rollback = json.loads(Path(args.rollback_command).read_text(encoding="utf-8")) if args.rollback_command else None
            plan = build_install_execution_plan(
                item, command, rollback_command=rollback,
                timeout_seconds=args.timeout, max_attempts=args.max_attempts,
                retryable_exit_codes=tuple(args.retryable_exit_code or (75, 111, 120)),
                retry_timeouts=args.retry_timeouts,
                partial_changes_possible=args.partial_changes_possible,
            )
            result = plan.to_dict()
        except (OSError, ValueError) as exc:
            result = {
                "status": "INVALID_EXECUTION_PLAN", "error": str(exc),
                "dry_run": True, "installation_performed": False,
                "ai_video_generation": "PROHIBITED",
            }
            dump(result)
            return 1
        dump(result)
        return 0
    if cmd == "verify-installation":
        try:
            result = verify_installed_tool(
                args.dependency_id, executable=args.executable,
                expected_version=args.expected_version, timeout_seconds=args.timeout,
            )
        except ValueError as exc:
            result = {
                "status": "INVALID_VERIFICATION_REQUEST", "error": str(exc),
                "verified": False, "read_only": True,
                "installation_performed": False, "ai_video_generation": "PROHIBITED",
            }
            dump(result)
            return 2
        dump(result)
        return 0 if result.get("verified") else 1
    if cmd == "alternative-routes":
        try:
            result = recommend_alternative_routes(
                args.dependency_id, args.available_tool or detect_tools(timeout=5),
                required_capabilities=args.required_capability,
                quality_floor=args.quality_floor,
            )
        except ValueError as exc:
            result = {
                "status": "INVALID_ROUTE_REQUEST", "error": str(exc),
                "automatic_switch_allowed": False, "installation_performed": False,
                "ai_video_generation": "PROHIBITED",
            }
            dump(result)
            return 2
        dump(result)
        return 0 if result.get("status") == "ALTERNATIVE_AVAILABLE" else 1
    s=Studio(Path(args.root))
    if cmd=="init": out=s.initialize()
    elif cmd=="opentoonz-check": out=probe_opentoonz(args.executable)
    elif cmd=="opentoonz-scene-inspect": out=inspect_scene(args.scene)
    elif cmd=="opentoonz-map-plan": out=create_mapping_plan(args.scene,args.manifest,args.level_name,args.column,args.output)
    elif cmd=="opentoonz-package-frames": out=create_opentoonz_import_package(s,args.batch_id,args.scene,args.project_root,args.level_name,args.column,args.start_row)
    elif cmd=="opentoonz-package-verify": out=verify_opentoonz_import_package(s,args.package_id)
    elif cmd=="opentoonz-package-mark-imported": out=mark_opentoonz_package_imported(s,args.package_id,args.confirm)
    elif cmd=="opentoonz-package-mark-detached": out=mark_opentoonz_package_detached(s,args.package_id,args.confirm)
    elif cmd=="opentoonz-package-rollback": out=rollback_opentoonz_import_package(s,args.package_id,args.confirm_unused)
    elif cmd=="opentoonz-package-list": out=list_opentoonz_import_packages(s,args.project_id)
    elif cmd=="image-quality-audit": out=audit_image_quality(args.files,args.blank_stddev_threshold,args.blur_edge_threshold)
    elif cmd=="project-preflight": out=preflight_project(s,args.project_id)
    elif cmd=="project-export": out=export_project_archive(s,args.project_id,args.output_path)
    elif cmd=="backup-create": out=create_backup(s,args.output_path)
    elif cmd=="render-shot": out=render_shot(s,args.shot_id,args.output_path,args.ffmpeg_path,args.timeout,args.audio,args.crf)
    elif cmd=="frame-image-inspect": out=inspect_images(args.files)
    elif cmd=="frame-image-validate":
        out=validate_images(args.files,args.width,args.height,args.color_space,args.bit_depth,
                            args.alpha_policy,args.require_icc,not args.allow_mixed_profile)
    elif cmd=="frame-batch-inspect": out=inspect_frame_files(args.files,args.start,args.end)
    elif cmd=="frame-batch-import": out=import_frame_batch(s,args.project_id,args.shot_id,args.files,args.fps,args.start,args.end,args.allow_incomplete)
    elif cmd=="frame-batch-preview": out=create_batch_preview(args.manifest)
    elif cmd=="frame-batch-list": out=list_frame_batches(s,args.project_id,args.shot_id)
    elif cmd=="frame-batch-rollback": out=rollback_frame_batch(s,args.batch_id)
    elif cmd=="frame-ops-create-verify": out=create_verify_job(s,args.batch_id,args.batch_size)
    elif cmd=="frame-ops-run": out=run_job(s,args.job_id,args.batch_size)
    elif cmd=="frame-ops-resume": out=resume_job(s,args.job_id,args.batch_size)
    elif cmd=="frame-ops-retry": out=retry_failed(s,args.job_id,args.frame_no)
    elif cmd=="frame-ops-cancel": out=cancel_job(s,args.job_id)
    elif cmd=="frame-fps-plan": out=create_fps_plan(s,args.batch_id,args.target_fps,args.strategy)
    elif cmd=="frame-fps-approve": out=approve_fps_plan(s,args.plan_id,args.confirm)
    elif cmd=="frame-fps-execute": out=execute_fps_plan(s,args.plan_id)
    elif cmd=="frame-fps-rollback": out=rollback_fps_conversion(s,args.plan_id)
    elif cmd=="frame-batch-diff": out=diff_batches(s,args.left_batch_id,args.right_batch_id)
    elif cmd=="image-provider-check":
        try: out=build_image_provider(s.config).health_check()
        except ProviderError as exc: out={"status":"NOT_CONFIGURED","reason":str(exc)}
    elif cmd=="inbetween-create": out=create_inbetween_job(s,args.shot_id,args.start_frame,args.end_frame,args.prompt)
    elif cmd=="inbetween-run": out=run_inbetween_job(s,args.job_id,args.max_frames)
    elif cmd=="inbetween-retry": out=retry_inbetween_job(s,args.job_id,args.frame_no)
    elif cmd=="inbetween-status": out=get_inbetween_job(s,args.job_id)
    elif cmd=="inbetween-cancel": out=cancel_inbetween_job(s,args.job_id)
    elif cmd=="inbetween-approve": out=approve_inbetween_frame(s,args.job_id,args.frame_no)
    elif cmd=="inbetween-reject": out=reject_inbetween_frame(s,args.job_id,args.frame_no,args.reason)
    elif cmd=="inbetween-batch-create": out=create_inbetween_frame_batch(s,args.job_id,args.batch_size)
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
    elif cmd=="blender-check": out=probe_blender(args.executable)
    elif cmd=="blender-inspect": out=inspect_blend(args.blend_file,args.executable,args.timeout)
    elif cmd=="blender-render":
        project=s.db.one("SELECT id FROM projects WHERE id=?",(args.project_id,))
        if not project: raise SystemExit("Project not found")
        folder=s.root/s.config["projects_dir"]/args.project_id
        out=render_blend_frames(args.blend_file,folder,args.frame_start,args.frame_end,args.executable,args.timeout,args.overwrite)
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
    elif cmd=="production-task-create":
        out=ProductionTaskEngine(s).create(
            args.project_id,args.title,task_type=args.task_type,role=args.role,
            objective=args.objective,priority=args.priority,inputs=json.loads(args.inputs),
            max_attempts=args.max_attempts,
        )
    elif cmd=="production-task-list":
        out=ProductionTaskEngine(s).list(args.project_id,args.status,args.task_type,args.limit,args.offset,args.lease_owner)
    elif cmd=="production-task-show":
        out=ProductionTaskEngine(s).get(args.task_id,include_events=True)
    elif cmd=="production-task-claim":
        out=ProductionTaskEngine(s).claim(args.task_id,args.worker_id,args.lease_seconds)
    elif cmd=="production-task-claim-next":
        out=ProductionTaskEngine(s).claim_next(args.project_id,args.worker_id,args.lease_seconds)
    elif cmd=="production-task-finish":
        out=ProductionTaskEngine(s).transition(
            args.task_id,args.status,actor=args.worker_id,
            deliverable=args.deliverable,error=args.error,
        )
    elif cmd=="production-task-ack-cancel":
        out=ProductionTaskEngine(s).acknowledge_cancel(args.task_id,args.worker_id)
    elif cmd=="production-task-checkpoint":
        out=ProductionTaskEngine(s).checkpoint(args.task_id,args.worker_id,args.progress,json.loads(args.data))
    elif cmd=="production-task-heartbeat":
        out=ProductionTaskEngine(s).heartbeat(args.task_id,args.worker_id,args.lease_seconds)
    elif cmd=="production-task-retry":
        out=ProductionTaskEngine(s).retry(args.task_id)
    elif cmd=="production-task-cancel":
        out=ProductionTaskEngine(s).cancel(args.task_id)
    elif cmd=="production-task-resume-expired":
        out=ProductionTaskEngine(s).resume_expired(args.task_id)
    elif cmd=="shot-create": out=s.create_shot(args.project_id,args.title,args.sequence,args.description,args.fps,args.start,args.end)
    elif cmd=="asset-add": out=s.register_asset(args.project_id,args.kind,args.path,args.shot_id,args.notes)
    elif cmd=="asset-lock": out=s.lock_asset(args.asset_id,not args.unlock)
    elif cmd=="asset-revise": out=s.revise_asset(args.asset_id,args.new_file,args.reason)
    elif cmd=="asset-restore": out=s.restore_asset_version(args.asset_id,args.version,args.reason)
    elif cmd=="reference-asset-add":
        try: metadata=json.loads(args.metadata)
        except json.JSONDecodeError as exc: raise SystemExit("Invalid --metadata JSON: %s" % exc)
        out=add_reference_asset(s,args.project_id,args.category,args.name,args.source_path,args.description,args.tag,metadata)
    elif cmd=="reference-asset-list": out=list_reference_assets(s,args.project_id,args.category,args.status,args.tag)
    elif cmd=="reference-asset-approve": out=set_reference_asset_status(s,args.asset_id,"APPROVED",args.reason)
    elif cmd=="reference-asset-archive": out=set_reference_asset_status(s,args.asset_id,"ARCHIVED",args.reason)
    elif cmd=="reference-asset-revise": out=revise_reference_asset(s,args.asset_id,args.source_path,args.reason)
    elif cmd=="reference-asset-lock": out=lock_reference_asset(s,args.asset_id,not args.unlock)
    elif cmd=="shot-reference-bind": out=bind_shot_reference(s,args.shot_id,args.asset_id,args.usage,args.primary,args.weight,args.notes)
    elif cmd=="shot-reference-unbind": out=unbind_shot_reference(s,args.shot_id,args.asset_id)
    elif cmd=="shot-reference-set-primary": out=set_primary_shot_reference(s,args.shot_id,args.asset_id)
    elif cmd=="shot-reference-list": out=get_shot_references(s,args.shot_id,args.include_archived)
    elif cmd=="shot-reference-manifest": out=build_shot_reference_manifest(s,args.shot_id)
    elif cmd=="continuity-profile-create": out=create_continuity_profile(s,args.project_id,args.name,args.description)
    elif cmd=="continuity-profile-from-shot": out=create_continuity_profile_from_shot(s,args.shot_id,args.name,args.description)
    elif cmd=="continuity-profile-list": out=list_continuity_profiles(s,args.project_id)
    elif cmd=="continuity-profile-show": out=get_continuity_profile(s,args.profile_id)
    elif cmd=="continuity-profile-add": out=add_continuity_profile_reference(s,args.profile_id,args.asset_id,args.usage,args.primary,args.weight,args.notes,args.expected_revision)
    elif cmd=="continuity-profile-remove": out=remove_continuity_profile_reference(s,args.profile_id,args.asset_id,args.expected_revision)
    elif cmd=="continuity-profile-delete": out=delete_continuity_profile(s,args.profile_id)
    elif cmd=="continuity-profile-history": out=list_continuity_profile_revisions(s,args.profile_id)
    elif cmd=="continuity-profile-revision": out=get_continuity_profile_revision(s,args.profile_id,args.revision)
    elif cmd=="continuity-profile-diff": out=diff_continuity_profile_revisions(s,args.profile_id,args.from_revision,args.to_revision)
    elif cmd=="continuity-profile-restore": out=restore_continuity_profile_revision(s,args.profile_id,args.revision,args.expected_revision)
    elif cmd=="continuity-profile-preview": out=preview_continuity_profile_application(s,args.profile_id,args.shot_id,args.replace_primary)
    elif cmd=="continuity-profile-apply": out=apply_continuity_profile(s,args.profile_id,args.shot_id,args.replace_primary)
    elif cmd=="frame-add": out=s.add_frame(args.shot_id,args.frame_no,args.path,args.width,args.height)
    elif cmd=="frame-check": out=s.frame_manifest(args.shot_id)
    elif cmd=="shot-continuity-audit":
        out=audit_shot_continuity(s,args.shot_id,args.duplicate_distance,args.abrupt_threshold,args.flicker_threshold,args.color_drift_threshold,args.local_flicker_threshold)
    elif cmd=="quality-review-create":
        out=create_quality_review(s,args.shot_id,args.duplicate_distance,args.abrupt_threshold,args.flicker_threshold,args.color_drift_threshold,args.local_flicker_threshold)
    elif cmd=="quality-review-visual-create":
        descriptor_provider = None
        if args.provider == "http-embedding":
            if not args.endpoint or not args.model:
                raise SystemExit("--endpoint and --model are required for http-embedding")
            descriptor_provider = HTTPVisualEmbeddingProvider(
                args.endpoint, args.model, args.api_key_env, args.timeout,
                allow_network_upload=args.allow_network_upload
            )
        out=create_visual_quality_review(
            s,args.shot_id,args.threshold,args.max_frames,provider=descriptor_provider
        )
    elif cmd=="pose-continuity-audit":
        out=audit_shot_pose_continuity(s,args.shot_id,args.jump_threshold,args.jitter_threshold,args.min_confidence,args.min_common_keypoints,args.max_frames)
    elif cmd=="quality-review-pose-create":
        out=create_pose_quality_review(s,args.shot_id,args.jump_threshold,args.jitter_threshold,args.min_confidence,args.min_common_keypoints,args.max_frames)
    elif cmd=="quality-review-list":
        out=list_quality_reviews(s,args.shot_id,args.status)
    elif cmd=="quality-review-decide":
        out=review_quality_finding(s,args.finding_id,args.decision,args.reviewer,args.note)
    elif cmd=="quality-review-history":
        out=quality_review_history(s,args.finding_id)
    elif cmd=="quality": out=s.quality_report(args.project_id)
    elif cmd=="defect-add": out=s.add_defect(args.project_id,args.severity,args.category,args.description,args.shot_id,args.frame_no)
    elif cmd=="logs": out=s.events()
    elif cmd=="asset-library-add":
        out=UnifiedAssetLibrary(s).register(
            args.project_id,args.asset_type,args.name,args.path,
            shot_id=args.shot_id,status=args.status,source_kind=args.source_kind,
            license_info={"license_name":args.license} if args.license else None,notes=args.notes,
        )
    elif cmd=="asset-library-list":
        out=UnifiedAssetLibrary(s).list(args.project_id,args.asset_type,args.status,args.limit,args.offset)
    elif cmd=="asset-library-sync-legacy":
        out=UnifiedAssetLibrary(s).sync_legacy_assets(args.project_id)
    elif cmd=="asset-library-lock":
        out=UnifiedAssetLibrary(s).set_lock(args.asset_id,not args.unlock)
    elif cmd=="quality-pipeline-add":
        out=QualityPipeline(s).create_finding(args.project_id,args.tier,args.category,args.severity,args.description,shot_id=args.shot_id)
    elif cmd=="quality-pipeline-list":
        out=QualityPipeline(s).list(args.project_id,args.tier,args.status)
    elif cmd=="quality-pipeline-decide":
        out=QualityPipeline(s).decide(args.finding_id,args.decision,args.reviewer,args.note)
    elif cmd=="quality-pipeline-recheck":
        out=QualityPipeline(s).recheck(args.finding_id,args.actor,args.passed,note=args.note)
    elif cmd=="quality-pipeline-gate":
        out=QualityPipeline(s).gate_summary(args.project_id)
    elif cmd=="quality-pipeline-sync-legacy":
        out=QualityPipeline(s).sync_legacy_findings(args.project_id)
    elif cmd=="visual-style-create":
        out=VisualStyleSystem(s).create(args.project_id,args.name,json.loads(args.style),json.loads(args.technique),json.loads(args.render_recipe))
    elif cmd=="visual-style-list":
        out=VisualStyleSystem(s).list(args.project_id,args.status)
    elif cmd=="visual-style-approve":
        out=VisualStyleSystem(s).approve(args.style_id)
    elif cmd=="review-perspectives":
        out=list_review_perspectives()
    elif cmd=="script-score":
        out=evaluate_script_scores(json.loads(args.scores_json),reviewer_perspective=args.perspective)
    elif cmd=="voice-profile-create":
        out=VoiceProductionSystem(s).design_profile(args.project_id,args.character_name,language=args.language,mode=args.mode,license_notes=args.license_notes)
    elif cmd=="voice-profile-approve":
        out=VoiceProductionSystem(s).approve_profile(args.profile_id,args.audition)
    elif cmd=="voice-clip-import":
        out=VoiceProductionSystem(s).import_clip(args.profile_id,args.audio_path,args.line_text,shot_id=args.shot_id,duration_ms=args.duration_ms)
    elif cmd=="voice-clip-sync":
        out=VoiceProductionSystem(s).set_sync(args.clip_id,args.start_frame,args.end_frame)
    elif cmd=="voice-clip-list":
        out=VoiceProductionSystem(s).list_clips(args.project_id,args.shot_id)
    elif cmd=="scene-context-create":
        out=SceneCompositionSystem(s).create_context(args.project_id,args.scene_code,args.location_type,purpose=args.purpose,time_of_day=args.time_of_day,event_summary=args.event_summary,capacity=args.capacity,solitude_required=args.solitude_required)
    elif cmd=="population-plan-create":
        out=SceneCompositionSystem(s).create_population_plan(args.scene_context_id,shot_id=args.shot_id,shot_framing=args.shot_framing,production_medium=args.medium,roster=json.loads(args.roster_json))
    elif cmd=="environment-layout-create":
        out=SceneCompositionSystem(s).create_environment_layout(args.scene_context_id,template_name=(args.template or None),spatial_anchors=json.loads(args.anchors_json))
    elif cmd=="composition-override-record":
        out=SceneCompositionSystem(s).record_override(args.scene_context_id,args.override_type,args.reason,args.approved_by,shot_id=args.shot_id)
    elif cmd=="composition-audit":
        out=SceneCompositionSystem(s).audit_composition(args.scene_context_id,args.population_plan_id,args.environment_layout_id,json.loads(args.actual_roster_json),shot_id=args.shot_id,reference_layout_id=args.reference_layout_id,push_to_quality_pipeline=args.push_quality_pipeline)
    elif cmd=="storyboard-create":
        out=StoryboardAnimaticSystem(s).create_storyboard(args.project_id,args.title,fps=args.fps,aspect_ratio=args.aspect_ratio)
    elif cmd=="storyboard-panel-add":
        out=StoryboardAnimaticSystem(s).add_panel(args.storyboard_id,args.duration_frames,args.action_summary,shot_id=args.shot_id,scene_code=args.scene_code,framing=args.framing,camera_move=args.camera_move,image_path=args.image_path)
    elif cmd=="animatic-cut-plan":
        out=StoryboardAnimaticSystem(s).build_animatic_cut_plan(args.storyboard_id)
    elif cmd=="tool-catalog-seed":
        out=ToolCapabilityCatalog(s).seed_default_catalog()
    elif cmd=="tool-catalog-list":
        out=ToolCapabilityCatalog(s).list_manifests(category=args.category,min_level=args.min_level,exchange_format=args.exchange_format)
    elif cmd=="creative-brief-create":
        out=DeepCreativeDirection(s).create_brief(args.project_id,args.title,core_intent=args.core_intent)
    elif cmd=="creative-gate-check":
        out=DeepCreativeDirection(s).evaluate_anti_rush_gate(args.brief_id)
    elif cmd=="online-asset-register":
        out=OnlineAssetIntelligence(s).register_candidate(args.project_id,args.provider,args.source_url,args.title,args.asset_kind,author=args.author,license_name=args.license,commercial_use_allowed=args.commercial,paid_or_quota=args.paid)
    elif cmd=="tool-catalog-promote":
        out=ToolCapabilityCatalog(s).promote_level(args.manifest_id,args.target_level,benchmark_project_ref=args.benchmark_ref,evidence=json.loads(args.evidence_json),actor=args.actor)
    elif cmd=="creative-direction-add":
        out=DeepCreativeDirection(s).add_direction(args.brief_id,args.label,args.narrative_angle,args.visual_motif,args.tone_mood,args.production_route,risks_notes=args.risks_notes)
    elif cmd=="creative-bible-update":
        out=DeepCreativeDirection(s).update_bible(args.brief_id,args.bible_name,json.loads(args.content_json))
    elif cmd=="creative-direction-select":
        out=DeepCreativeDirection(s).select_direction(args.brief_id,args.direction_id,actor=args.actor)
    elif cmd=="online-asset-verify-license":
        out=OnlineAssetIntelligence(s).verify_license(args.candidate_id,require_commercial=args.require_commercial)
    elif cmd=="online-asset-approve":
        out=OnlineAssetIntelligence(s).approve_download(args.candidate_id,args.approved_by)
    elif cmd=="online-asset-scan":
        out=OnlineAssetIntelligence(s).record_quarantine_scan(args.candidate_id,clean=args.clean,sha256=args.sha256,scanner=args.scanner)
    elif cmd=="online-asset-temp-import":
        out=OnlineAssetIntelligence(s).record_temp_import_verification(args.candidate_id,reopen_ok=args.reopen_ok,report=json.loads(args.report_json))
    else: raise SystemExit("Unknown command")
    dump(out)
    if cmd == "frame-image-validate" and not out.get("passed", False):
        return 2
    return 0

if __name__=="__main__": raise SystemExit(main())
