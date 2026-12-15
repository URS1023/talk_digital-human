"""The verification entry point must never run pytest in the live checkout."""

import os
from pathlib import Path

import pytest

from scripts import verify_courseware_offline as offline


def test_offline_snapshot_and_pytest_child_cannot_inherit_live_paths(tmp_path, monkeypatch):
    root = (tmp_path / "checkout").resolve()
    bundle = root / offline.BUNDLE
    bundle.mkdir(parents=True)
    (bundle / "manifest.json").write_text("{}", encoding="utf-8")
    paths = [
        "tests/test_c1_admin.py", "tests/test_c2_chat.py", "tests/test_c4_image.py",
        "src/landppt/main.py", "src/landppt/web/static/antd/old.js",
        "landppt.db", ".env", ".env.bak", "temp/digital_human/voice.wav",
        "data/digital_human/library/avatar.png", "uploads/test.png", "截图/1.png",
        "fixture.sqlite3", "config/.env",
    ]
    for name in paths:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"unchanged")
    monkeypatch.setattr(offline, "ROOT", root)
    monkeypatch.setattr(offline.subprocess, "check_output", lambda *args, **kwargs: "\0".join(paths).encode())
    monkeypatch.setenv("DATABASE_URL", "sqlite:///live.db")
    monkeypatch.setenv("PYTEST_ADDOPTS", "--basetemp=uploads")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    monkeypatch.setattr(offline.sys, "argv", ["verify", "--track", "C2", "--track", "C4"])
    children = []

    def run(command, *, cwd, env, check):
        children.append(cwd)
        assert not cwd.is_relative_to(root) and cwd != Path.cwd()
        assert command[:5] == [offline.sys.executable, "-X", "utf8", "-m", "pytest"]
        assert command[-2:] == paths[1:3] and not check
        assert (cwd / "src/landppt/main.py").read_bytes() == b"unchanged"
        assert (cwd / offline.STATIC / "manifest.json").is_file()
        assert not any((cwd / name).exists() for name in paths[4:])
        assert env["DATABASE_URL"] == "sqlite:///" + (cwd / "test.sqlite3").as_posix()
        assert env["LANDPPT_AVATAR_URL"] == env["EDUSLIDE_MINERU_URL"] == "http://127.0.0.1:1"
        for key in (
            "LANDPPT_EDUSLIDE_ROOT", "LANDPPT_BANANA_SLIDES_DIR", "LANDPPT_DIGITAL_HUMAN_DIR",
            "LANDPPT_DIGITAL_HUMAN_LIBRARY_DIR", "LANDPPT_TEST_ANTD_DIR", "TEMP", "TMP", "TMPDIR",
        ):
            assert Path(env[key]).is_relative_to(cwd)
        assert "PYTEST_ADDOPTS" not in env and "OPENAI_API_KEY" not in env
        return offline.subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(offline.subprocess, "run", run)
    assert offline.main() == 1
    assert len(children) == 1 and not children[0].exists()
    assert os.environ["DATABASE_URL"] == "sqlite:///live.db"
    assert all((root / name).read_bytes() == b"unchanged" for name in paths)


def test_missing_bundle_or_track_never_falls_back_to_daily_files(tmp_path):
    with pytest.raises(SystemExit, match="前端隔离构建"):
        offline.copy_snapshot(tmp_path, tmp_path / "work")
    with pytest.raises(SystemExit, match="C1"):
        offline.test_targets(tmp_path, ["C1"])
