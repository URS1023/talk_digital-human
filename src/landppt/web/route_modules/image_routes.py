"""Creator image endpoints. All provider settings come from the shared backend."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ...auth.middleware import get_current_user_required
from ...banana_slides.gpt_image_client import GPTImageClientError, generate_icon_sheet
from ...database.models import User

router = APIRouter()


class IconItem(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    key: str = Field(min_length=1, max_length=80)
    prompt: str = Field(min_length=1, max_length=1200)


class IconSheetRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    items: list[IconItem] | None = Field(None, min_length=1, max_length=16)
    prompt: str | None = Field(None, min_length=1, max_length=1200)
    key: str = Field(default="image", min_length=1, max_length=80)
    style_hint: str = Field(default="", max_length=600)
    grid: Literal[2, 4, "2x2", "4x4", "2×2", "4×4"] | None = None

    @model_validator(mode="after")
    def valid_sheet(self):
        if bool(self.items) == bool(self.prompt):
            raise ValueError("请选择单张描述或批量图标列表")
        if self.prompt and self.grid:
            raise ValueError("单张模式无需指定网格")
        return self


@router.post("/api/ai/icons/generate-sheet")
async def create_icon_sheet(body: IconSheetRequest, user: User = Depends(get_current_user_required)):
    cells = ([item.model_dump() for item in body.items] if body.items
             else [{"key": body.key, "prompt": body.prompt}])
    try:
        return await generate_icon_sheet(user.id, cells, style_hint=body.style_hint,
                                         grid=int(str(body.grid)[0]) if body.grid else None)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except GPTImageClientError as exc:
        raise HTTPException(503, "GPT-Image 尚未配置或暂时不可用，请联系管理员或稍后重试") from exc
    except Exception as exc:
        raise HTTPException(503, "图标生成或保存未完成，请稍后重试") from exc


class RegionRect(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    x: float = Field(ge=0, lt=1)
    y: float = Field(ge=0, lt=1)
    w: float = Field(ge=.0099, le=1)
    h: float = Field(ge=.0099, le=1)

    @model_validator(mode="after")
    def in_bounds(self):
        if self.x + self.w > 1.000001 or self.y + self.h > 1.000001:
            raise ValueError("选区超出页面")
        return self


class RegionEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    rect: RegionRect
    image: str = Field(min_length=1, max_length=23_000_000)


@router.patch("/api/courseware/projects/{pid}/slides/{sid}/region")
def save_region(pid: str, sid: str, body: RegionEdit, user: User = Depends(get_current_user_required)):
    """Add only the approved crop, inside the SVG root when the page uses the SVG export pipeline."""
    from ...courseware import editing
    from ...courseware.models import PageRevision
    from ...courseware.service import artwork
    from ...database.database import SessionLocal
    from ...services.slide.svg_page.shell import is_svg_page_html

    rect = body.rect
    with SessionLocal() as db:
        project = editing.project(db, user.id, pid, body.version)
        row = editing.page(db, pid, sid)
        if editing.digest(row) != body.digest:
            raise HTTPException(409, "本页已更新，请重新载入后再框选")
        image = editing.decode_image(body.image)
        metadata = dict(row.slide_metadata or {})
        previous = row.html_content
        if is_svg_page_html(previous):
            # Preserve the original shell, vector nodes, and coordinates for vector export and quick editing.
            end = previous.lower().rfind("</svg>")
            if end < 0:
                raise HTTPException(422, "本页 SVG 结构不完整，请先修复后再试")
            mime, b64 = artwork(image)
            layer = (
                f'<image x="{rect.x * 1280:.3f}" y="{rect.y * 720:.3f}" '
                f'width="{rect.w * 1280:.3f}" height="{rect.h * 720:.3f}" '
                f'preserveAspectRatio="xMidYMid meet" href="data:{mime};base64,{b64}"/>'
            )
            revised = previous[:end] + layer + previous[end:]
        else:
            revised = editing.layer(previous, rect.model_dump(), image=image)
        notes = editing.scripts(db, pid).get(row.slide_index)
        db.add(PageRevision(
            project_id=pid, slide_id=sid, version=body.version, label="选区修改",
            snapshot={"html": previous, "metadata": metadata, "script": notes.script_content if notes else ""},
        ))
        row.html_content = revised
        row.slide_metadata = {**metadata, "ocr_regions": [], "slide_kind": "mixed"}
        row.is_user_edited = True
        editing.sync(db, project)
        db.commit()
    return {"version": body.version + 1, "slide_id": sid, "html": revised, "digest": editing.hash_markup(revised)}
