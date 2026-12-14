"""SQLAlchemy database models for the standalone Banana Slides module.

All tables are prefixed with `banana_` and strictly scoped by `user_id`,
so they live cleanly alongside LandPPT's existing tables with zero schema
conflict or coupling.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database.models import Base


def _new_uuid() -> str:
    return str(uuid.uuid4())


class BananaProject(Base):
    """A standalone image-native PPT project."""

    __tablename__ = "banana_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="未命名图像 PPT")
    creation_type: Mapped[str] = mapped_column(String(32), nullable=False, default="idea")  # idea | outline | descriptions
    idea_prompt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    outline_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    target_page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    style_preset_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, default="business-simple")
    style_prompt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    style_ref_image_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    aspect_ratio: Mapped[str] = mapped_column(String(16), nullable=False, default="16:9")
    resolution: Mapped[str] = mapped_column(String(16), nullable=False, default="2K")
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="zh")
    detail_level: Mapped[str] = mapped_column(String(32), nullable=False, default="default")
    extra_requirements: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")
    created_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time, onupdate=time.time)

    pages: Mapped[List["BananaPage"]] = relationship(
        "BananaPage",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="BananaPage.order_index",
    )
    materials: Mapped[List["BananaMaterial"]] = relationship(
        "BananaMaterial",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="BananaMaterial.created_at.desc()",
    )

    def to_dict(self, *, include_pages: bool = False, include_materials: bool = False) -> Dict[str, Any]:
        pages_loaded = self.__dict__.get("pages")
        completed_count = 0
        total_pages = 0
        cover_image_url: Optional[str] = None
        if pages_loaded is not None:
            total_pages = len(pages_loaded)
            for p in pages_loaded:
                if p.current_image_path:
                    completed_count += 1
                    if cover_image_url is None:
                        cover_image_url = p.image_url(self.id)

        payload: Dict[str, Any] = {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "creation_type": self.creation_type,
            "idea_prompt": self.idea_prompt or "",
            "outline_text": self.outline_text or "",
            "description_text": self.description_text or "",
            "target_page_count": self.target_page_count,
            "style_preset_id": self.style_preset_id,
            "style_prompt": self.style_prompt or "",
            "style_ref_image_url": (
                f"/api/banana-slides/files/{self.id}/{self.style_ref_image_path}"
                if self.style_ref_image_path
                else None
            ),
            "aspect_ratio": self.aspect_ratio,
            "resolution": self.resolution,
            "language": self.language,
            "detail_level": self.detail_level,
            "extra_requirements": self.extra_requirements or "",
            "status": self.status,
            "page_count": total_pages,
            "completed_image_count": completed_count,
            "cover_image_url": cover_image_url,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        if include_pages and pages_loaded is not None:
            payload["pages"] = [p.to_dict(self.id) for p in pages_loaded]
        if include_materials:
            mats = self.__dict__.get("materials") or []
            payload["materials"] = [m.to_dict(self.id) for m in mats]
        return payload


class BananaPage(Base):
    """One slide in a Banana Slides project."""

    __tablename__ = "banana_pages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("banana_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    part: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False, default="未命名页面")
    outline_points_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    visual_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    layout_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")
    current_image_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    current_version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time, onupdate=time.time)

    project: Mapped["BananaProject"] = relationship("BananaProject", back_populates="pages")
    versions: Mapped[List["BananaPageVersion"]] = relationship(
        "BananaPageVersion",
        back_populates="page",
        cascade="all, delete-orphan",
        order_by="BananaPageVersion.version_number.desc()",
    )

    def get_outline_points(self) -> List[str]:
        if not self.outline_points_json:
            return []
        try:
            data = json.loads(self.outline_points_json)
            if isinstance(data, list):
                return [str(x) for x in data if str(x).strip()]
        except Exception:
            pass
        return []

    def set_outline_points(self, points: List[str]) -> None:
        cleaned = [str(x).strip() for x in (points or []) if str(x).strip()]
        self.outline_points_json = json.dumps(cleaned, ensure_ascii=False)

    def image_url(self, project_id: str) -> Optional[str]:
        if not self.current_image_path:
            return None
        return f"/api/banana-slides/files/{project_id}/{self.current_image_path}"

    def compose_full_description(self) -> str:
        """Assemble the structured description block fed into GPT-Image."""
        sections: List[str] = []
        title = (self.title or "").strip()
        body = (self.description_text or "").strip()
        if title and (not body or title not in body.splitlines()[0]):
            sections.append(f"页面标题：{title}")
        if body:
            sections.append(f"--- 页面文字 ---\n{body}\n--- 页面文字结束 ---")
        else:
            pts = self.get_outline_points()
            if pts:
                bullet_lines = "\n".join(f"- {p}" for p in pts)
                sections.append(f"--- 页面文字 ---\n{bullet_lines}\n--- 页面文字结束 ---")
        if self.visual_notes and self.visual_notes.strip():
            sections.append(f"配图与素材：{self.visual_notes.strip()}")
        if self.layout_notes and self.layout_notes.strip():
            sections.append(f"版式与重点：{self.layout_notes.strip()}")
        return "\n\n".join(sections).strip()

    def to_dict(self, project_id: Optional[str] = None) -> Dict[str, Any]:
        pid = project_id or self.project_id
        return {
            "id": self.id,
            "project_id": pid,
            "order_index": self.order_index,
            "part": self.part or "",
            "title": self.title,
            "outline_points": self.get_outline_points(),
            "description_text": self.description_text or "",
            "visual_notes": self.visual_notes or "",
            "layout_notes": self.layout_notes or "",
            "status": self.status,
            "image_url": self.image_url(pid),
            "current_version_number": self.current_version_number,
            "error_message": self.error_message,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class BananaPageVersion(Base):
    """Version history for each generated / edited slide image."""

    __tablename__ = "banana_page_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    page_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("banana_pages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    image_path: Mapped[str] = mapped_column(String(500), nullable=False)
    prompt_used: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    edit_instruction: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    mask_bbox_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time)

    page: Mapped["BananaPage"] = relationship("BananaPage", back_populates="versions")

    def to_dict(self) -> Dict[str, Any]:
        mask_bboxes = None
        if self.mask_bbox_json:
            try:
                mask_bboxes = json.loads(self.mask_bbox_json)
            except Exception:
                mask_bboxes = None
        return {
            "id": self.id,
            "page_id": self.page_id,
            "project_id": self.project_id,
            "version_number": self.version_number,
            "image_url": f"/api/banana-slides/files/{self.project_id}/{self.image_path}",
            "edit_instruction": self.edit_instruction or "",
            "mask_bboxes": mask_bboxes,
            "is_current": self.is_current,
            "created_at": self.created_at,
        }


class BananaMaterial(Base):
    """Uploaded visual material attached to a Banana Slides project."""

    __tablename__ = "banana_materials"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("banana_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time)

    project: Mapped["BananaProject"] = relationship("BananaProject", back_populates="materials")

    def to_dict(self, project_id: Optional[str] = None) -> Dict[str, Any]:
        pid = project_id or self.project_id
        return {
            "id": self.id,
            "project_id": pid,
            "filename": self.filename,
            "url": f"/api/banana-slides/files/{pid}/{self.file_path}",
            "note": self.note or "",
            "created_at": self.created_at,
        }
