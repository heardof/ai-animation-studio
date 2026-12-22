from __future__ import annotations
import hashlib, json, os, subprocess, uuid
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

def decode_output(data):
    """Return captured command output as text without raising on any code page.

    Native tools do not always write UTF-8: cmd.exe and many installers emit the
    OEM/ANSI code page, and under Python's UTF-8 mode (default from 3.15) a
    ``text=True`` subprocess then fails inside its reader thread and silently
    yields empty output. UTF-8 and plain ASCII are kept as written; anything else
    falls back to the legacy console code page with undecodable bytes replaced.
    """
    if data is None: return ""
    if isinstance(data, str): return data
    try: return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("oem" if os.name == "nt" else "latin-1", errors="replace")

def decoded(result):
    """Convert the captured stdout/stderr of a command result in place."""
    result.stdout = decode_output(result.stdout)
    result.stderr = decode_output(result.stderr)
    return result

def run_text(command, timeout, **kwargs):
    """Run a command, capture its output as bytes and decode it with ``decode_output``."""
    return decoded(subprocess.run(command, capture_output=True, timeout=timeout, **kwargs))
