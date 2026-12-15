"""Apply the linked project's current delivery policy without changing any lesson source."""

from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from fastapi.responses import FileResponse, Response
from starlette.background import BackgroundTask

from ..distribution.delivery import saved_style, watermark_pptx, watermark_video


def branded_lesson(root: Path, name: str, user_id: int, results: list[dict]) -> Response | Path | None:
    linked = {f"lesson-{i:03}": result["project_id"] for i, result in enumerate(results, 1) if result.get("project_id")}
    headers = {"Cache-Control": "private, no-store"}
    if name != "course.zip":
        pid = linked.get(name.split("/")[0])
        if not pid:
            return None
        path = root / name
        if path.suffix == ".mp4":
            return watermark_video(path, user_id, "landppt", pid)
        if path.suffix == ".pptx":
            data = watermark_pptx(path.read_bytes(), user_id, "landppt", pid)
            return Response(data, media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                            headers={**headers, "Content-Disposition": 'attachment; filename="lesson.pptx"'})
        return None

    enabled = {key: pid for key, pid in linked.items()
               if (style := saved_style(user_id, "landppt", pid)) and style.enabled}
    if not enabled:
        return None
    temp = tempfile.TemporaryDirectory(prefix="course-delivery-")
    target = Path(temp.name) / "course.zip"
    try:
        with zipfile.ZipFile(root / name) as original, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
            for info in original.infolist():
                member = info.filename
                match = re.fullmatch(r"(lesson-\d{3})/lesson\.(pptx|mp4)", member)
                pid = enabled.get(match[1]) if match else None
                if pid and member.endswith(".pptx"):
                    out.writestr(member, watermark_pptx(original.read(info), user_id, "landppt", pid))
                elif pid:
                    out.write(watermark_video(root / member, user_id, "landppt", pid), member)
                else:
                    with original.open(info) as src, out.open(member, "w", force_zip64=True) as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
        return FileResponse(target, filename="course.zip", headers=headers, background=BackgroundTask(temp.cleanup))
    except BaseException:
        temp.cleanup()
        raise
