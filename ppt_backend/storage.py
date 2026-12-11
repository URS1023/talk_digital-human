"""SQLite persistence for workspace-scoped documents, jobs, and credits."""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ppt_backend.models import Project, ProjectContent, new_id

INITIAL_CREDITS = 1000
LEASE_SECONDS = 30
TERMINAL = {"completed", "partial", "failed", "cancelled"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, revision INTEGER NOT NULL,
    content TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    deleted_at TEXT
);
CREATE INDEX IF NOT EXISTS projects_workspace ON projects(workspace, updated_at);
CREATE TABLE IF NOT EXISTS revisions (
    project_id TEXT NOT NULL REFERENCES projects(id), revision INTEGER NOT NULL,
    content TEXT NOT NULL, created_at TEXT NOT NULL, reason TEXT NOT NULL,
    PRIMARY KEY (project_id, revision)
);
CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, filename TEXT NOT NULL,
    kind TEXT NOT NULL, content_type TEXT NOT NULL, size INTEGER NOT NULL,
    data TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS approved_skills (workspace TEXT NOT NULL, id TEXT NOT NULL, PRIMARY KEY(workspace,id));
CREATE TABLE IF NOT EXISTS templates (
    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quotes (
    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, project_id TEXT NOT NULL,
    revision INTEGER NOT NULL, options TEXT NOT NULL, units INTEGER NOT NULL,
    expires REAL NOT NULL, job_id TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, project_id TEXT NOT NULL,
    revision INTEGER NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
    options TEXT NOT NULL, result TEXT NOT NULL DEFAULT '{}', error TEXT,
    total INTEGER NOT NULL, finished INTEGER NOT NULL DEFAULT 0,
    reserved INTEGER NOT NULL DEFAULT 0, charged INTEGER NOT NULL DEFAULT 0,
    cancel_requested INTEGER NOT NULL DEFAULT 0, lease TEXT, lease_until REAL,
    idem_key TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    UNIQUE(workspace, project_id, kind, idem_key)
);
CREATE INDEX IF NOT EXISTS jobs_queue ON jobs(status, created_at);
CREATE INDEX IF NOT EXISTS jobs_workspace ON jobs(workspace, project_id, created_at);
CREATE TABLE IF NOT EXISTS job_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL REFERENCES jobs(id),
    event TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_job ON job_events(job_id, seq);
CREATE TABLE IF NOT EXISTS video_pages (
    job_id TEXT NOT NULL REFERENCES jobs(id),
    page_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    attempt INTEGER NOT NULL DEFAULT 0,
    remote_id TEXT,
    detail TEXT,
    duration REAL,
    PRIMARY KEY (job_id, page_id)
);
CREATE TABLE IF NOT EXISTS avatar_library_assets (
    kind TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    workspace TEXT NOT NULL,
    PRIMARY KEY (kind, asset_id)
);
CREATE TABLE IF NOT EXISTS avatar_library_settings (
    workspace TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    configuration TEXT NOT NULL DEFAULT '{}',
    deleted_at TEXT,
    PRIMARY KEY (workspace, asset_id)
);
CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT, workspace TEXT NOT NULL,
    job_id TEXT NOT NULL, delta INTEGER NOT NULL, event TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE(job_id, event)
);
CREATE INDEX IF NOT EXISTS ledger_workspace ON ledger(workspace, id);
"""


class Problem(Exception):
    """An expected API or job failure with a stable public code."""

    def __init__(self, status: int, code: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.status = status
        self.payload = {"code": code, "message": message, **details}


def timestamp() -> str:
    """Return a UTC timestamp suitable for transport and ordering."""
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def encode(data: Any) -> str:
    """Encode JSON without escaping author content."""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


class Store:
    """Open short-lived database connections and serializable write transactions."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        for folder in ("assets", "exports"):
            (root / folder).mkdir(exist_ok=True)
        self.database = root / "ppt.sqlite3"
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def connection(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.database, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        except BaseException:
            if write:
                db.rollback()
            raise
        finally:
            db.close()

    def project(self, db: sqlite3.Connection, workspace: str, project_id: str, *, deleted: bool = False) -> Project:
        row = db.execute("SELECT * FROM projects WHERE id=? AND workspace=?", (project_id, workspace)).fetchone()
        if row is None or (row["deleted_at"] and not deleted):
            raise Problem(404, "project_not_found", "Project not found")
        return Project(
            **json.loads(row["content"]), id=row["id"], revision=row["revision"],
            created_at=row["created_at"], updated_at=row["updated_at"],
        )

    def create_project(self, db: sqlite3.Connection, workspace: str, content: ProjectContent) -> Project:
        project_id, now = new_id(), timestamp()
        body = content.model_dump_json()
        db.execute(
            "INSERT INTO projects VALUES(?,?,1,?,?,?,NULL)", (project_id, workspace, body, now, now),
        )
        db.execute("INSERT INTO revisions VALUES(?,1,?,?,?)", (project_id, body, now, "created"))
        return self.project(db, workspace, project_id)

    @staticmethod
    def check_revision(project: Project, revision: int) -> None:
        if project.revision != revision:
            raise Problem(409, "revision_conflict", "Reload the latest project revision", revision=project.revision)

    def save_project(
        self, db: sqlite3.Connection, workspace: str, project: Project,
        content: ProjectContent, reason: str,
    ) -> Project:
        now, body, revision = timestamp(), content.model_dump_json(), project.revision + 1
        db.execute(
            "UPDATE projects SET revision=?,content=?,updated_at=? WHERE id=? AND workspace=?",
            (revision, body, now, project.id, workspace),
        )
        db.execute("INSERT INTO revisions VALUES(?,?,?,?,?)", (project.id, revision, body, now, reason))
        return self.project(db, workspace, project.id)

    def revision(self, db: sqlite3.Connection, project_id: str, version: int) -> ProjectContent:
        row = db.execute(
            "SELECT content FROM revisions WHERE project_id=? AND revision=?", (project_id, version),
        ).fetchone()
        if not row:
            raise Problem(404, "revision_not_found", "Project revision not found")
        return ProjectContent.model_validate_json(row["content"])

    def asset(self, db: sqlite3.Connection, workspace: str, asset_id: str) -> dict:
        row = db.execute("SELECT * FROM assets WHERE id=? AND workspace=?", (asset_id, workspace)).fetchone()
        if not row:
            raise Problem(404, "asset_not_found", "Asset not found")
        result = dict(row)
        result["data"] = json.loads(result["data"])
        return result

    def balance(self, db: sqlite3.Connection, workspace: str) -> int:
        delta = db.execute("SELECT COALESCE(SUM(delta),0) FROM ledger WHERE workspace=?", (workspace,)).fetchone()[0]
        return INITIAL_CREDITS + delta

    @staticmethod
    def event(db: sqlite3.Connection, job_id: str, event: str, data: dict) -> None:
        db.execute("INSERT INTO job_events(job_id,event,data,created_at) VALUES(?,?,?,?)",
                   (job_id, event, encode(data), timestamp()))

    @staticmethod
    def job(db: sqlite3.Connection, workspace: str, job_id: str) -> sqlite3.Row:
        row = db.execute("SELECT * FROM jobs WHERE id=? AND workspace=?", (job_id, workspace)).fetchone()
        if row is None:
            raise Problem(404, "job_not_found", "Job not found")
        return row

    def add_job(
        self, db: sqlite3.Connection, workspace: str, project: Project, kind: str, options: dict,
        total: int, reserved: int = 0, idem_key: str | None = None,
    ) -> sqlite3.Row:
        job_id, now = new_id(), timestamp()
        db.execute(
            """INSERT INTO jobs(id,workspace,project_id,revision,kind,status,options,total,reserved,idem_key,created_at,updated_at)
               VALUES(?,?,?,?,?,'queued',?,?,?,?,?,?)""",
            (job_id, workspace, project.id, project.revision, kind, encode(options), total, reserved, idem_key, now, now),
        )
        if reserved:
            db.execute("INSERT INTO ledger(workspace,job_id,delta,event,created_at) VALUES(?,?,?,?,?)",
                       (workspace, job_id, -reserved, "reserved", now))
        self.event(db, job_id, "queued", {"total": total})
        return self.job(db, workspace, job_id)

    def claim(self, video: bool = False, exports: bool = False) -> sqlite3.Row | None:
        with self.connection(write=True) as db:
            now = time.time()
            if video and db.execute("SELECT 1 FROM jobs WHERE kind='video' AND status='running' AND lease_until>=?",
                                    (now,)).fetchone():
                return None
            row = db.execute(
                """SELECT * FROM jobs WHERE (kind='video')=? AND (kind='export')=?
                   AND (status='queued' OR (status='running' AND lease_until<?))
                   ORDER BY created_at LIMIT 1""", (video, exports, now),
            ).fetchone()
            if row is None:
                return None
            if row["cancel_requested"]:
                self.finish(db, row, "cancelled", {}, None, 0)
                return None
            lease = new_id()
            db.execute(
                "UPDATE jobs SET status='running',lease=?,lease_until=?,updated_at=? WHERE id=?",
                (lease, now + LEASE_SECONDS, timestamp(), row["id"]),
            )
            self.event(db, row["id"], "running", {"resumed": row["status"] == "running"})
            return self.job(db, row["workspace"], row["id"])

    def heartbeat(self, job: sqlite3.Row) -> None:
        with self.connection(write=True) as db:
            db.execute(
                "UPDATE jobs SET lease_until=? WHERE id=? AND lease=? AND status='running'",
                (time.time() + LEASE_SECONDS, job["id"], job["lease"]),
            )

    @staticmethod
    def guard(current: sqlite3.Row, job: sqlite3.Row) -> None:
        if current["lease"] != job["lease"] or current["status"] != "running":
            raise Problem(409, "lease_lost", "Job has been picked up by another worker")
        if current["cancel_requested"]:
            raise Problem(409, "job_cancelled", "Job was cancelled")

    def finish(
        self, db: sqlite3.Connection, job: sqlite3.Row, status: str, result: dict,
        error: dict | None, charged: int,
    ) -> None:
        now = timestamp()
        if (released := job["reserved"] - charged) > 0:
            db.execute("INSERT INTO ledger(workspace,job_id,delta,event,created_at) VALUES(?,?,?,?,?)",
                       (job["workspace"], job["id"], released, "released", now))
        db.execute(
            """UPDATE jobs SET status=?,result=?,error=?,charged=?,lease=NULL,lease_until=NULL,updated_at=?
               WHERE id=?""",
            (status, encode(result), encode(error) if error else None, charged, now, job["id"]),
        )
        self.event(db, job["id"], status, {"result": result, "error": error, "charged": charged})


def job_result(row: sqlite3.Row) -> dict:
    """Expose business status without the worker lease or filesystem path."""
    data = {key: row[key] for key in (
        "id", "project_id", "revision", "kind", "status", "total", "finished",
        "reserved", "charged", "created_at", "updated_at",
    )}
    result = json.loads(row["result"])
    data["result"] = {key: value for key, value in result.items() if key not in {"artifact", "units"}}
    data["error"] = json.loads(row["error"]) if row["error"] else None
    data["cancel_requested"] = bool(row["cancel_requested"])
    if row["kind"] in {"export", "video"} and row["status"] == "completed":
        data["result"]["download_url"] = f"/api/v1/jobs/{row['id']}/download"
    return data
