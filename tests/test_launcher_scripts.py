"""Unit tests for Windows LandPPT stop/restart launcher helpers."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_stop_module():
    spec = importlib.util.spec_from_file_location("stop_landppt", ROOT / "scripts" / "stop_landppt.py")
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_parse_listening_pids_matches_exact_port_only():
    mod = _load_stop_module()
    sample = "\n".join([
        "  TCP    127.0.0.1:8000         0.0.0.0:0              LISTENING       1234",
        "  TCP    [::1]:8000             [::]:0                 LISTENING       1234",
        "  TCP    0.0.0.0:8000           0.0.0.0:0              LISTENING       5678",
        "  TCP    127.0.0.1:8000         127.0.0.1:51234        ESTABLISHED     9999",
        "  TCP    127.0.0.1:80000        0.0.0.0:0              LISTENING       4321",
        "  TCP    127.0.0.1:18000        0.0.0.0:0              LISTENING       8888",
    ])
    assert mod.parse_listening_pids(sample, 8000) == [1234, 5678]


def test_is_landppt_process_identifies_workspace_instances_and_ignores_unrelated():
    mod = _load_stop_module()
    venv_py = str(ROOT / ".venv" / "python.exe")

    assert mod.is_landppt_process({
        "executable": venv_py,
        "command_line": f'"{venv_py}" -X utf8 -u "scripts\\start_landppt.py"',
    }, ROOT)
    assert mod.is_landppt_process({
        "executable": venv_py,
        "command_line": f'"{venv_py}" run.py',
    }, ROOT)
    assert mod.is_landppt_process({
        "executable": "C:\\Python311\\python.exe",
        "command_line": f'python -m uvicorn landppt.main:app --port 8000',
    }, ROOT)
    # Must never target stop_landppt itself or unrelated python scripts.
    assert not mod.is_landppt_process({
        "executable": venv_py,
        "command_line": f'"{venv_py}" -X utf8 -u "scripts\\stop_landppt.py"',
    }, ROOT)
    assert not mod.is_landppt_process({
        "executable": "C:\\Python311\\python.exe",
        "command_line": "python C:\\other\\run.py",
    }, ROOT)


def test_stop_landppt_returns_zero_when_not_running(monkeypatch, tmp_path, capsys):
    mod = _load_stop_module()
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(mod, "find_listening_pids", lambda port: [])
    monkeypatch.setattr(mod, "_query_processes_windows", lambda pids=None: {})
    monkeypatch.setattr(mod, "_is_lock_free", lambda path: True)

    code = mod.stop_landppt(host="127.0.0.1", port=18999, root=tmp_path)
    assert code == 0
    assert "未在运行" in capsys.readouterr().out


def test_stop_landppt_refuses_to_kill_foreign_process_on_port(monkeypatch, tmp_path, capsys):
    mod = _load_stop_module()
    (tmp_path / "data").mkdir()
    terminated = []
    monkeypatch.setattr(mod, "find_listening_pids", lambda port: [4242])
    monkeypatch.setattr(mod, "is_landppt_healthy", lambda host, port: False)
    monkeypatch.setattr(
        mod,
        "_query_processes_windows",
        lambda pids=None: {
            4242: {
                "name": "node.exe",
                "executable": "C:\\Program Files\\nodejs\\node.exe",
                "command_line": "node server.js",
                "parent_pid": "100",
            }
        },
    )
    monkeypatch.setattr(mod, "_terminate_pid", lambda pid: terminated.append(pid) or True)

    code = mod.stop_landppt(host="127.0.0.1", port=18999, root=tmp_path)
    assert code == 1
    assert terminated == []
    assert "非 LandPPT" in capsys.readouterr().out


def test_stop_landppt_kills_reloader_parent_before_worker_and_cleans_pid(monkeypatch, tmp_path):
    mod = _load_stop_module()
    (tmp_path / "data").mkdir()
    pid_file = tmp_path / "data" / "landppt-18999.pid"
    pid_file.write_text("2002", encoding="utf-8")

    alive = {1001, 2002}
    terminated = []

    def fake_query(pids=None):
        table = {
            1001: {
                "name": "python.exe",
                "executable": str(tmp_path / ".venv" / "python.exe"),
                "command_line": '".venv\\python.exe" -X utf8 -u "scripts\\start_landppt.py"',
                "parent_pid": "1",
            },
            2002: {
                "name": "python.exe",
                "executable": str(tmp_path / ".venv" / "python.exe"),
                "command_line": '".venv\\python.exe" run.py',
                "parent_pid": "1001",
            },
        }
        return {p: table[p] for p in (pids or table) if p in table}

    def fake_terminate(pid):
        terminated.append(pid)
        alive.discard(pid)
        if pid == 1001:
            alive.discard(2002)
        return True

    monkeypatch.setattr(mod, "find_listening_pids", lambda port: [2002] if 2002 in alive else [])
    monkeypatch.setattr(mod, "is_landppt_healthy", lambda host, port: 2002 in alive)
    monkeypatch.setattr(mod, "_query_processes_windows", fake_query)
    monkeypatch.setattr(mod, "_pid_alive", lambda pid: pid in alive)
    monkeypatch.setattr(mod, "_terminate_pid", fake_terminate)
    monkeypatch.setattr(mod, "_is_lock_free", lambda path: not alive)

    code = mod.stop_landppt(host="127.0.0.1", port=18999, root=tmp_path)
    assert code == 0
    assert terminated == [1001]
    assert not pid_file.exists()


@pytest.mark.parametrize("filename", ["关闭LandPPT.bat", "重启LandPPT.bat"])
def test_batch_scripts_exist_with_crlf_and_no_bom(filename):
    raw = (ROOT / filename).read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in raw
    text = raw.decode("utf-8")
    assert "chcp 65001" in text
    assert "scripts\\stop_landppt.py" in text
    if filename == "重启LandPPT.bat":
        assert "scripts\\start_landppt.py" in text


def test_stop_landppt_also_stops_orphaned_local_pptx_renderer_worker(monkeypatch, tmp_path):
    mod = _load_stop_module()
    (tmp_path / "data").mkdir()
    alive = {3003}
    terminated = []
    worker_info = {
        3003: {
            "name": "python.exe",
            "executable": str(tmp_path / ".venv" / "python.exe"),
            "command_line": f'"{tmp_path / ".venv" / "python.exe"}" -X utf8 -u "{tmp_path / "scripts" / "pptx-renderer" / "worker.py"}"',
            "parent_pid": "1",
        }
    }

    monkeypatch.setattr(mod, "find_listening_pids", lambda port: [])
    monkeypatch.setattr(
        mod,
        "_query_processes_windows",
        lambda pids=None: {p: worker_info[p] for p in (pids or worker_info) if p in worker_info},
    )
    monkeypatch.setattr(mod, "_pid_alive", lambda pid: pid in alive)
    monkeypatch.setattr(mod, "_terminate_pid", lambda pid: terminated.append(pid) or alive.discard(pid) or True)
    monkeypatch.setattr(mod, "_is_lock_free", lambda path: True)

    code = mod.stop_landppt(host="127.0.0.1", port=18999, root=tmp_path)
    assert code == 0
    assert terminated == [3003]
