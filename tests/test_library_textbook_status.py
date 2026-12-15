"""The work catalogue reports the current textbook attempt without starting it."""

from importlib import import_module
import json
import os

import pytest


@pytest.fixture
def book(tmp_path, monkeypatch):
    from landppt.workspace_hub.assets import scan_books

    routes = import_module("landppt.eduslide.router")
    monkeypatch.setattr(routes, "_ACTIVE_JOBS", set())
    monkeypatch.setattr(routes, "_PARSING_PROJECTS", set())
    monkeypatch.setenv("LANDPPT_EDUSLIDE_ROOT", str(tmp_path))
    folder = tmp_path / "7" / ("a" * 32)
    folder.mkdir(parents=True)
    metadata = {"id": folder.name, "name": "数学教材", "page_count": 30, "parse": {"status": "completed"},
                "jobs": ["b" * 32, "c" * 32], "units": [{"title": "备课资料"}]}

    def save_metadata():
        meta = folder / "project.json"
        meta.write_text(json.dumps(metadata), encoding="utf-8")
        os.utime(meta, (1_760_000_000, 1_760_000_000))

    def save_job(state, index=-1):
        key = metadata["jobs"][index]
        path = folder / key / "job.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(dict(id=key, project_id=folder.name, **state)), encoding="utf-8")
        os.utime(path, (1_760_000_100, 1_760_000_100))
        return path

    def read():
        result = scan_books(7)
        assert len(result) == 1 and not scan_books(8)
        return result[0]

    save_metadata()
    save_job(dict(status="completed", done=2, total=2), index=0)
    return folder, metadata, save_metadata, save_job, read, routes


@pytest.mark.parametrize("job_status,active,expected", [
    ("queued", True, "in_progress"), ("running", True, "in_progress"),
    ("running", False, "interrupted"), ("interrupted", False, "interrupted"),
    ("failed", False, "failed"), ("cancelled", False, "cancelled"),
    ("completed", False, "interrupted"),
])
def test_latest_job_controls_status_progress_and_resume_url(book, job_status, active, expected):
    folder, metadata, _, save_job, read, routes = book
    if active:
        routes._ACTIVE_JOBS.add((7, folder.name))
    job = save_job(dict(status=job_status, done=1, total=4, units=[{}] * 4,
                        results=[{}], message="private error", options={"voice": "private voice"}))
    before = job.read_bytes()
    row = read()
    assert row["status"] == expected and row["mineru_parsed"]
    assert row["updated_at"] == 1_760_000_100
    assert row["finished"] == 1 and row["total"] == 4
    assert row["job_id"] == metadata["jobs"][-1]
    assert row["plan_href"] == f"/eduslide?project={folder.name}"
    assert row["href"] == row["job_href"] == f"/eduslide/jobs?project={folder.name}&job={job.parent.name}"
    if active:
        assert row["progress"] == 25 and "retry_href" not in row
    else:
        assert row["retry_href"] == f"/eduslide?project={folder.name}&retry={job.parent.name}"
    assert "private" not in json.dumps(row)
    assert job.read_bytes() == before


def test_existing_local_recovery_takes_precedence_and_current_plan_remains_reachable(book):
    folder, metadata, save_metadata, save_job, read, routes = book
    job = save_job(dict(status="failed", done=1, total=3, units=[{}] * 3, results=[{}]))
    lesson = job.parent / "lesson-002"
    lesson.mkdir()
    (lesson / "lesson.json").write_text("{}")
    row = read()
    assert row["recoverable_lesson"] == 2 and "retry_href" not in row
    metadata["parse"]["status"] = "running"
    routes._PARSING_PROJECTS.add((7, folder.name))
    save_metadata()
    row = read()
    assert row["href"] == row["plan_href"] and row["status"] == "in_progress"
    assert row["job_href"].endswith("&job=" + job.parent.name)
    assert "retry_href" not in row


def test_last_record_never_falls_back_to_older_success_or_another_book(book):
    folder, metadata, save_metadata, save_job, read, _ = book
    job = save_job(dict(status="completed", done=2, total=2))
    assert read()["status"] == "completed"
    job.write_text(json.dumps(dict(status="completed", done=3, total=3, project_id="another-book")))
    assert read()["job_unavailable"] and "job_href" not in read()
    job.write_text("{")
    assert read()["status"] == "interrupted"
    metadata["jobs"][-1] = "../" + "b" * 32
    save_metadata()
    row = read()
    assert row["job_unavailable"] and row["href"] == row["plan_href"]
    metadata["jobs"] = []
    save_metadata()
    row = read()
    assert row["status"] == "draft" and "job_href" not in row


def test_registration_failure_remains_actionable_until_saved(book):
    _, _, _, save_job, read, _ = book
    save_job(dict(status="completed", done=2, total=2, results=[{}, {"registration_error": "not saved"}]))
    row = read()
    assert row["pending_registration"] == 1 and row["status"] == "interrupted"
    assert "retry_href" not in row
    save_job(dict(status="completed", done=2, total=2, results=[{}, {}]))
    assert read()["status"] == "completed"
