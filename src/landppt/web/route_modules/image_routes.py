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
