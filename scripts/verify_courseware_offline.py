"""Run the C1–C4 suites or all tests against a disposable working copy.

Build the browser bundle before running from the project root:
    npm run build --prefix frontend -- --outDir ../temp/verify-frontend-codex
    python -X utf8 scripts/verify_courseware_offline.py
    python -X utf8 scripts/verify_courseware_offline.py --track C2 --track C4
    python -X utf8 scripts/verify_courseware_offline.py --full

The snapshot includes the working contents of Git-tracked files. Stage new
source and test files first. No changes are made to the index or service.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = Path("temp/verify-frontend-codex")
STATIC = Path("src/landppt/web/static/antd")
TRACKS = ("C1", "C2", "C3", "C4")
PRIVATE = {"data", "uploads", "temp", ".venv", "截图", "landppt.db"}


def copy_snapshot(root: Path, work: Path) -> None:
    bundle = root / BUNDLE
    if not (bundle / "manifest.json").is_file():
        raise SystemExit("缺少前端隔离构建，请先执行 npm run build --prefix frontend -- --outDir ../temp/verify-frontend-codex")
    names = subprocess.check_output(["git", "ls-files", "--cached", "-z"], cwd=root)
    for name in names.decode("utf-8").split("\0"):
        if not name:
            continue
        relative = Path(name)
        if (relative.parts[0] in PRIVATE or relative.name.startswith(".env")
                or relative.suffix.lower() in {".db", ".sqlite", ".sqlite3"}
                or relative.is_relative_to(STATIC)):
            continue
        source = root / relative
        if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(root):
            continue
        target = work / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    shutil.copytree(bundle, work / STATIC)


def child_environment(work: Path) -> dict[str, str]:
    scratch = work / "isolated_tmp"
    scratch.mkdir()
    env = os.environ.copy()
    # Do not inherit pytest options that could redirect the run into the live checkout.
    for key in list(env):
        if key in {"PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTEST_DEBUG_TEMPROOT"} or key.endswith(
            ("_API_KEY", "_API_TOKEN", "_ACCESS_TOKEN")
        ):
            del env[key]
    env.update(
        PYTHONPATH=str(work / "src"),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
        PYTHONUNBUFFERED="1",
        DATABASE_URL="sqlite:///" + (work / "test.sqlite3").as_posix(),
        LANDPPT_EDUSLIDE_ROOT=str(work / "edu"),
        LANDPPT_BANANA_SLIDES_DIR=str(work / "banana"),
        LANDPPT_DIGITAL_HUMAN_DIR=str(work / "digital"),
        LANDPPT_DIGITAL_HUMAN_LIBRARY_DIR=str(work / "library"),
        LANDPPT_TEST_ANTD_DIR=str(work / STATIC),
        LANDPPT_AVATAR_URL="http://127.0.0.1:1",
        EDUSLIDE_MINERU_URL="http://127.0.0.1:1",
        LANDPPT_CACHE_ENABLED="false",
        NO_PROXY="127.0.0.1,localhost",
        TMPDIR=str(scratch),
        TMP=str(scratch),
        TEMP=str(scratch),
    )
    return env


def test_targets(work: Path, tracks: list[str]) -> list[str]:
    targets = []
    for track in dict.fromkeys(tracks):
        files = sorted((work / "tests").glob(f"test_{track.lower()}_*.py"))
        if not files:
            raise SystemExit(f"{track} 缺少已纳入 Git 的测试文件")
        targets.extend(path.relative_to(work).as_posix() for path in files)
    return targets


def main() -> int:
    parser = argparse.ArgumentParser(description="离线隔离库回归，默认运行 C1 到 C4")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--track", action="append", choices=TRACKS, help="指定任务，可重复")
    selection.add_argument("--full", action="store_true", help="运行仓库全部测试")
    parser.add_argument("-v", "--verbose", action="store_true", help="逐项显示测试进度")
    args = parser.parse_args()
    if Path(tempfile.gettempdir()).resolve().is_relative_to(ROOT):
        raise SystemExit("系统临时目录位于仓库内，请将 TMPDIR 指向仓库外再运行")
    with tempfile.TemporaryDirectory(prefix="landppt-offline-") as directory:
        work = Path(directory).resolve()
        copy_snapshot(ROOT, work)
        targets = ["tests"] if args.full else test_targets(work, args.track or list(TRACKS))
        print(f"临时副本已就绪，正在验证 {'全部测试' if args.full else str(len(targets)) + ' 个测试文件'}", flush=True)
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "pytest", "-vv" if args.verbose else "-q",
             "--tb=short", *targets],
            cwd=work,
            env=child_environment(work),
            check=False,
        )
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
