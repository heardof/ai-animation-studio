from __future__ import annotations
import hashlib, json, uuid
from datetime import datetime, timezone

def now(): return datetime.now(timezone.utc).isoformat()
def uid(prefix): return f"{prefix}_{uuid.uuid4().hex[:12]}"
def sha256_file(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()
def log_event(db, category, actor, action, entity_type="", entity_id="", details=None):
    with db.connect() as con:
        con.execute("INSERT INTO events(category,actor,action,entity_type,entity_id,details_json,created_at) VALUES(?,?,?,?,?,?,?)",
          (category,actor,action,entity_type,entity_id,json.dumps(details or {},ensure_ascii=False),now()))
