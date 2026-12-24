from __future__ import annotations
import json, shutil
from pathlib import Path
from .config import load_config
from .db import Database
from .bootstrap import build_environment_report
from .experts import register_defaults
from .util import uid, now, log_event, sha256_file
from .task_engine import ProductionTaskEngine

class Studio:
    def __init__(self, root: str | Path):
        self.root=Path(root).expanduser().resolve(); self.root.mkdir(parents=True,exist_ok=True)
        self.config=load_config(self.root)
        self.db=Database(self.root/self.config["database"])
        for key in ("projects_dir","logs_dir"):
            (self.root/self.config[key]).mkdir(parents=True,exist_ok=True)

    def initialize(self):
        report=build_environment_report(self.root,self.config.get("tool_detection_timeout_seconds",5))
        added=register_defaults(self.db)
        report.update({"studio":"AI Animation Studio","version":"1.0.0","root":str(self.root),
                "experts_registered":added,
                "capabilities":{"project_database":"IMPLEMENTED","expert_registry":"IMPLEMENTED",
                "task_queue":"IMPLEMENTED","asset_locking":"IMPLEMENTED","asset_version_records":"IMPLEMENTED","asset_version_restore":"IMPLEMENTED_HASH_VERIFIED_APPEND_ONLY",
                "reference_asset_library":"IMPLEMENTED_VERSIONED_CHARACTER_SCENE_PROP_STYLE_WITH_APPROVAL_AND_HASHED_STORAGE",
                "shot_reference_bindings":"IMPLEMENTED_APPROVED_ONLY_SHOT_SCOPED_REFERENCE_MANIFEST_WITH_PRIMARY_USAGE_AND_AUDIT",
                "cross_shot_continuity_profiles":"IMPLEMENTED_PROJECT_SCOPED_APPROVED_REFERENCE_PROFILE_CAPTURE_AND_IDEMPOTENT_SHOT_APPLICATION",
                "continuity_profile_revisions":"IMPLEMENTED_IMMUTABLE_HISTORY_DIFF_RESTORE_AND_OPTIMISTIC_CONCURRENCY",
                "shot_reference_provider_conditioning":"IMPLEMENTED_HASH_VERIFIED_APPROVED_SNAPSHOT_IN_OPENAI_COMPATIBLE_IMAGE_EDIT_REQUESTS",
                "shot_continuity_audit":"IMPLEMENTED_PHASH_PIXEL_CHANGE_GLOBAL_AND_LOCAL_LUMINANCE_FLICKER_AND_CHROMA_DRIFT_CANDIDATES",
                "visual_reference_descriptors":"IMPLEMENTED_BUILTIN_AND_OPT_IN_HTTP_EMBEDDING",
                "pose_continuity_audit":"IMPLEMENTED_EXTERNAL_SIDECAR_JUMP_AND_JITTER_AUDIT",
                "image_quality_audit":"IMPLEMENTED_READ_ONLY_BLANK_AND_BLUR_CANDIDATES",
                "quality_review":"IMPLEMENTED_PERSISTENT_HUMAN_DECISIONS_WITH_APPEND_ONLY_AUDIT_HISTORY",
                "image_spec_validation":"IMPLEMENTED_CANVAS_COLOR_MODE_BIT_DEPTH_ALPHA_AND_ICC_PROFILE_CHECKS",
                "pause_resume":"IMPLEMENTED","frame_manifest":"IMPLEMENTED","quality_reports":"IMPLEMENTED",
                "llm_provider":"IMPLEMENTED_OPENAI_COMPATIBLE_ADAPTER_CONFIG_REQUIRED",
                "image_generation_provider":"IMPLEMENTED_OPENAI_COMPATIBLE_IMAGE_EDIT_ADAPTER_CONFIG_REQUIRED",
                "automatic_inbetweening":"IMPLEMENTED_PROVIDER_BACKED_FRAME_JOBS_WITH_CHECKPOINTS_AND_HUMAN_REVIEW",
                "ai_inbetween_frameops_bridge":"IMPLEMENTED_APPROVAL_GATED_PROVENANCE_FRAME_BATCH_FRAMEOPS_AND_OPENTOONZ_PLUS_EXTRAS","krita_adapter":"IMPLEMENTED_SAFE_CLI_AND_OPENRASTER_TEMPLATE",
                "krita_live_export":"VERIFIED_ON_WINDOWS_KRITA_5_3_5",
                "blender_adapter":"IMPLEMENTED_SAFE_CLI_INSPECT_AND_HEADLESS_RENDER",
                "blender_live_render":"VERIFIED_ON_WINDOWS_BLENDER_5_3_1",
                "ai_video_generation":"PROHIBITED_ENFORCED_BY_POLICY",
                "unified_asset_library":"IMPLEMENTED_WITH_LICENSE_PROVENANCE_AND_LEGACY_ADAPTER",
                "unified_quality_pipeline":"IMPLEMENTED_THREE_TIER_TECHNICAL_VISUAL_ARTISTIC_WITH_RECHECK",
                "visual_style_system":"IMPLEMENTED_THREE_AXIS_STYLE_TECHNIQUE_RENDER_RECIPE",
                "review_model":"IMPLEMENTED_FOUR_PERSPECTIVES_FIVE_DIMENSION_SCRIPT_RUBRIC",
                "voice_production":"IMPLEMENTED_FOUR_MODULES_DESIGN_IMPORT_EDIT_SYNC_OFFLINE_FIRST",
                "scene_composition_intelligence":"IMPLEMENTED_CONTEXT_POPULATION_LAYOUT_OVERRIDE_AND_ANTI_SIMPLIFICATION_AUDIT",
                "storyboard_animatic":"IMPLEMENTED_MINIMAL_MULTI_SHOT_TIMELINE_AND_CUT_PLAN",
                "tool_skill_catalog":"IMPLEMENTED_L0_L4_EVIDENCE_GATED_MANIFESTS_AI_VIDEO_BANNED",
                "deep_creative_direction":"IMPLEMENTED_DEEP_CREATIVE_MULTI_DIRECTION_BIBLES_AND_ANTI_RUSH_GATE",
                "online_asset_intelligence":"IMPLEMENTED_OFFLINE_GOVERNANCE_LICENSE_APPROVAL_QUARANTINE_AND_IMPORT_STAGES",
                "opentoonz_discovery":"IMPLEMENTED_NON_DESTRUCTIVE_PROBE",
                "opentoonz_scene_inspection":"IMPLEMENTED_READ_ONLY_GENERIC_TNZ_XML",
                "opentoonz_exposure_mapping":"IMPLEMENTED_PLAN_ONLY_NO_SCENE_WRITE","opentoonz_raster_import_package":"IMPLEMENTED_PLUS_EXTRAS_STAGING_WITH_VERIFIED_ARCHIVE_LIFECYCLE","opentoonz_tnz_scene_write":"NOT_IMPLEMENTED_MANUAL_OPEN_TOONZ_SAVE_REQUIRED",
                "opentoonz_scene_automation":"NOT_IMPLEMENTED",
                "frame_batch_import":"IMPLEMENTED_COMMON_RASTER_COPY_HASH_AND_IDEMPOTENCY",
                "frame_batch_preview":"IMPLEMENTED_CONTACT_SHEET_AND_GIF_WHEN_PILLOW_AVAILABLE",
                "frame_batch_lifecycle":"IMPLEMENTED_LIFO_ARCHIVE_ROLLBACK_WITH_SHOT_METADATA_RESTORE",
                "frameops_checkpoints":"IMPLEMENTED_PERSISTENT_PER_FRAME_CHECKPOINTS",
                "frameops_verification":"IMPLEMENTED_SHA256_AND_DIMENSION_CHECKS",
                "frameops_resume_retry_cancel":"IMPLEMENTED_WITH_PROJECT_PAUSE_GUARD",
                "frameops_batch_diff":"IMPLEMENTED_ADDED_REMOVED_HASH_AND_DIMENSION_DIFF",
                "frameops_fps_conversion":"IMPLEMENTED_NEAREST_FRAME_RETIMING_WITH_ARCHIVE_AND_ROLLBACK",
                "desktop_workbench":"IMPLEMENTED_TKINTER_PROJECT_SHOT_ASSET_FRAME_AND_REVIEW_GUI",
                "project_preflight":"IMPLEMENTED_READ_ONLY_RELEASE_READINESS_CHECK",
                "project_archive_export":"IMPLEMENTED_VERIFIED_SHA256_MANIFEST_ZIP",
                "ffmpeg_shot_rendering":"IMPLEMENTED_PARAMETERIZED_FFMPEG_EXPORT_WITH_FFPROBE_AND_SHA256_REPORT",
                "backup_restore":"IMPLEMENTED_SQLITE_SNAPSHOT_AND_VERIFIED_ARCHIVE_RESTORE",
                "native_drawing_automation":"PARTIAL_KRITA_EXPORT_ONLY",
                "multi_agent_parallel_execution":"NOT_IMPLEMENTED"}})
        path=self.root/"logs"/"environment-report.json"
        path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        log_event(self.db,"SYSTEM","system","initialize",details={"report":str(path)})
        return report

    def create_project(self,name,description="",settings=None):
        pid=uid("prj"); ts=now(); settings=settings or self.config["default_canvas"]
        with self.db.connect() as con:
            con.execute("INSERT INTO projects(id,name,description,status,settings_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                (pid,name,description,"CREATED",json.dumps(settings,ensure_ascii=False),ts,ts))
        folder=self.root/self.config["projects_dir"]/pid
        (folder/"assets").mkdir(parents=True); (folder/"shots").mkdir(); (folder/"exports").mkdir()
        log_event(self.db,"DIRECTOR","user","project_created","project",pid,{"name":name})
        return self.db.one("SELECT * FROM projects WHERE id=?",(pid,))

    def list_projects(self): return self.db.rows("SELECT * FROM projects ORDER BY created_at DESC")

    def set_project_status(self,project_id,status):
        allowed={"CREATED","INITIALIZING","PLANNING","PRODUCTION","REVIEWING","REVISION","APPROVED","COMPLETED","PAUSED","USER_OVERRIDE","BLOCKED","FAILED","CANCELLED"}
        if status not in allowed: raise ValueError(f"Invalid project status: {status}")
        with self.db.connect() as con:
            cur=con.execute("UPDATE projects SET status=?,updated_at=? WHERE id=?",(status,now(),project_id))
            if not cur.rowcount: raise ValueError("Project not found")
        log_event(self.db,"USER","user","project_status_changed","project",project_id,{"status":status})
        return self.db.one("SELECT * FROM projects WHERE id=?",(project_id,))

    def create_task(self,project_id,title,role,objective,priority="NORMAL",inputs=None):
        if not self.db.one("SELECT id FROM projects WHERE id=?",(project_id,)): raise ValueError("Project not found")
        expert=self.db.one("SELECT id FROM experts WHERE role=? AND enabled=1",(role,))
        if not expert: raise ValueError(f"No enabled expert for role: {role}")
        tid=uid("tsk"); ts=now()
        with self.db.connect() as con:
            con.execute("INSERT INTO tasks(id,project_id,expert_id,title,role,objective,status,priority,input_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (tid,project_id,expert["id"],title,role,objective,"READY",priority,json.dumps(inputs or {},ensure_ascii=False),ts,ts))
        log_event(self.db,"DIRECTOR","director","task_created","task",tid,{"role":role,"title":title})
        ProductionTaskEngine(self).sync_legacy_task(tid)
        return self.db.one("SELECT * FROM tasks WHERE id=?",(tid,))

    def update_task(self,task_id,status,deliverable=""):
        task=self.db.one("SELECT * FROM tasks WHERE id=?",(task_id,))
        if not task: raise ValueError("Task not found")
        engine=ProductionTaskEngine(self)
        engine.sync_legacy_task(task_id)
        engine.transition(task_id,status,actor="system",deliverable=deliverable)
        return self.db.one("SELECT * FROM tasks WHERE id=?",(task_id,))

    def create_shot(self,project_id,title,sequence_no,description="",fps=24,frame_start=1,frame_end=1):
        if not self.db.one("SELECT id FROM projects WHERE id=?",(project_id,)): raise ValueError("Project not found")
        if fps<=0 or frame_start<1 or frame_end<frame_start: raise ValueError("Invalid frame range or FPS")
        sid=uid("sht"); ts=now()
        with self.db.connect() as con:
            con.execute("INSERT INTO shots(id,project_id,title,sequence_no,description,fps,frame_start,frame_end,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
              (sid,project_id,title,sequence_no,description,fps,frame_start,frame_end,ts))
        return self.db.one("SELECT * FROM shots WHERE id=?",(sid,))

    def register_asset(self,project_id,kind,path,shot_id=None,notes=""):
        p=Path(path).expanduser().resolve()
        if not p.exists() or not p.is_file(): raise FileNotFoundError(p)
        if not self.db.one("SELECT id FROM projects WHERE id=?",(project_id,)): raise ValueError("Project not found")
        aid=uid("ast"); ts=now(); digest=sha256_file(p)
        with self.db.connect() as con:
            con.execute("INSERT INTO assets(id,project_id,shot_id,kind,path,version,status,locked,sha256,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
              (aid,project_id,shot_id,kind,str(p),1,"AI_DRAFT",0,digest,notes,ts,ts))
            con.execute("INSERT INTO asset_versions(asset_id,version,path,sha256,change_reason,created_at) VALUES(?,?,?,?,?,?)",
              (aid,1,str(p),digest,"initial registration",ts))
        log_event(self.db,"SYSTEM","user","asset_registered","asset",aid,{"path":str(p),"sha256":digest})
        return self.db.one("SELECT * FROM assets WHERE id=?",(aid,))

    def lock_asset(self,asset_id,locked=True):
        asset=self.db.one("SELECT * FROM assets WHERE id=?",(asset_id,))
        if not asset: raise ValueError("Asset not found")
        with self.db.connect() as con:
            con.execute("UPDATE assets SET locked=?,status=?,updated_at=? WHERE id=?",
              (1 if locked else 0,"USER_LOCKED" if locked else "AI_DRAFT",now(),asset_id))
        log_event(self.db,"USER","user","asset_locked" if locked else "asset_unlocked","asset",asset_id,{})
        return self.db.one("SELECT * FROM assets WHERE id=?",(asset_id,))

    def revise_asset(self,asset_id,new_file,reason):
        asset=self.db.one("SELECT * FROM assets WHERE id=?",(asset_id,))
        if not asset: raise ValueError("Asset not found")
        if asset["locked"]: raise PermissionError("USER_LOCKED asset cannot be modified; unlock explicitly first")
        source=Path(new_file).expanduser().resolve()
        if not source.is_file(): raise FileNotFoundError(source)
        version=asset["version"]+1; digest=sha256_file(source); ts=now()
        with self.db.connect() as con:
            con.execute("UPDATE assets SET path=?,version=?,sha256=?,status='REVIEWING',updated_at=? WHERE id=?",
              (str(source),version,digest,ts,asset_id))
            con.execute("INSERT INTO asset_versions(asset_id,version,path,sha256,change_reason,created_at) VALUES(?,?,?,?,?,?)",
              (asset_id,version,str(source),digest,reason,ts))
        log_event(self.db,"SYSTEM","user","asset_version_created","asset",asset_id,{"version":version,"reason":reason})
        return self.db.one("SELECT * FROM assets WHERE id=?",(asset_id,))

    def restore_asset_version(self, asset_id, version, reason=None):
        """Restore a historical asset file as a new, auditable version."""
        asset = self.db.one("SELECT * FROM assets WHERE id=?", (asset_id,))
        if not asset:
            raise ValueError("Asset not found")
        if asset["locked"]:
            raise PermissionError("USER_LOCKED asset cannot be restored; unlock explicitly first")
        try:
            requested_version = int(version)
        except (TypeError, ValueError):
            raise ValueError("Asset version must be a positive integer")
        if requested_version < 1:
            raise ValueError("Asset version must be a positive integer")
        if requested_version == asset["version"]:
            raise ValueError("Asset is already at the requested version")
        historical = self.db.one(
            "SELECT * FROM asset_versions WHERE asset_id=? AND version=?",
            (asset_id, requested_version),
        )
        if not historical:
            raise ValueError(f"Asset version {requested_version} does not exist")
        source = Path(historical["path"]).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        digest = sha256_file(source)
        if historical["sha256"] and digest != historical["sha256"]:
            raise ValueError("Historical asset file hash does not match its version record")
        timestamp = now()
        change_reason = (reason or "").strip() or f"Restored from historical version {requested_version}"
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current_asset = con.execute(
                "SELECT version,locked FROM assets WHERE id=?", (asset_id,)
            ).fetchone()
            current_history = con.execute(
                "SELECT path,sha256 FROM asset_versions WHERE asset_id=? AND version=?",
                (asset_id, requested_version),
            ).fetchone()
            if not current_asset:
                raise ValueError("Asset not found")
            if current_asset["locked"]:
                raise PermissionError("USER_LOCKED asset cannot be restored; unlock explicitly first")
            if current_asset["version"] != asset["version"]:
                raise ValueError("Asset version changed during restore; reload the asset and retry")
            if (not current_history or current_history["path"] != historical["path"]
                    or current_history["sha256"] != historical["sha256"]):
                raise ValueError("Historical version record changed during restore; reload and retry")
            restored_version = current_asset["version"] + 1
            con.execute(
                "UPDATE assets SET path=?,version=?,sha256=?,status='REVIEWING',updated_at=? WHERE id=?",
                (str(source), restored_version, digest, timestamp, asset_id),
            )
            con.execute(
                """INSERT INTO asset_versions
                (asset_id,version,path,sha256,change_reason,created_at)
                VALUES(?,?,?,?,?,?)""",
                (asset_id, restored_version, str(source), digest, change_reason, timestamp),
            )
        log_event(
            self.db, "ASSET", "user", "asset_version_restored", "asset", asset_id,
            {"restored_from_version": requested_version, "new_version": restored_version,
             "sha256": digest, "reason": change_reason},
        )
        return self.db.one("SELECT * FROM assets WHERE id=?", (asset_id,))

    def add_frame(self,shot_id,frame_no,path,width,height):
        shot=self.db.one("SELECT * FROM shots WHERE id=?",(shot_id,))
        if not shot: raise ValueError("Shot not found")
        if frame_no<shot["frame_start"] or frame_no>shot["frame_end"]: raise ValueError("Frame outside declared shot range")
        p=Path(path).expanduser().resolve()
        if not p.is_file(): raise FileNotFoundError(p)
        fid=uid("frm")
        with self.db.connect() as con:
            con.execute("INSERT INTO frames(id,shot_id,frame_no,path,width,height,created_at) VALUES(?,?,?,?,?,?,?)",
              (fid,shot_id,frame_no,str(p),width,height,now()))
        return self.db.one("SELECT * FROM frames WHERE id=?",(fid,))

    def frame_manifest(self,shot_id):
        shot=self.db.one("SELECT * FROM shots WHERE id=?",(shot_id,))
        if not shot: raise ValueError("Shot not found")
        frames=self.db.rows("SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no",(shot_id,))
        present={x["frame_no"] for x in frames}
        missing=[n for n in range(shot["frame_start"],shot["frame_end"]+1) if n not in present]
        sizes={(x["width"],x["height"]) for x in frames}
        return {"shot_id":shot_id,"declared_range":[shot["frame_start"],shot["frame_end"]],"registered_frames":len(frames),
                "missing_frame_numbers":missing,"dimensions_consistent":len(sizes)<=1,"frames":frames,
                "passed":not missing and len(sizes)<=1}

    def quality_report(self,project_id,scores=None):
        weights=self.config["quality_weights"]
        scores=scores or {}
        normalized={k:max(0,min(100,float(scores.get(k,0)))) for k in weights}
        total=sum(weights.values())
        weighted=sum(normalized[k]*weights[k] for k in weights)/total
        defects=self.db.rows("SELECT * FROM defects WHERE project_id=? AND status='OPEN'",(project_id,))
        grade="卓越" if weighted>=95 else "优秀" if weighted>=90 else "需要优化" if weighted>=80 else "不合格"
        hard_block=any(d["severity"] in {"CRITICAL","MAJOR"} for d in defects)
        return {"project_id":project_id,"weighted_score":round(weighted,2),"grade":grade,
                "open_defects":len(defects),"hard_gate_blocked":hard_block,"release_recommended":weighted>=80 and not hard_block,
                "scores":normalized,"weights":weights,"note":"分数为调用方提供的评分；未提供项按 0 分。AI 主观评分不等于客观检测。"}

    def add_defect(self,project_id,severity,category,description,shot_id=None,frame_no=None):
        if severity not in {"CRITICAL","MAJOR","MINOR","SUGGESTION"}: raise ValueError("Invalid severity")
        did=uid("def")
        with self.db.connect() as con:
            con.execute("INSERT INTO defects(id,project_id,shot_id,frame_no,severity,category,description,created_at) VALUES(?,?,?,?,?,?,?,?)",
              (did,project_id,shot_id,frame_no,severity,category,description,now()))
        return self.db.one("SELECT * FROM defects WHERE id=?",(did,))

    def events(self,limit=100): return self.db.rows("SELECT * FROM events ORDER BY id DESC LIMIT ?",(limit,))
