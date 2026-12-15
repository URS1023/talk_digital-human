"""SQLAlchemy ORM model for courseware watermark & dual read-only share policies."""

from __future__ import annotations

import secrets
import time
import uuid
from typing import Any, Dict, Optional

from sqlalchemy import JSON, LargeBinary, Boolean, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database.models import Base


def _new_policy_id() -> str:
    return str(uuid.uuid4())


def generate_share_token() -> str:
    return secrets.token_urlsafe(24)


class CoursewareSharePolicy(Base):
    """Per-project brand watermark configuration and independent PPT / Video read-only share links."""

    __tablename__ = "courseware_share_policies"
    __table_args__ = (
        UniqueConstraint("user_id", "target_kind", "target_id", name="uq_share_policy_owner_target"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_policy_id)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # target_kind: "landppt" | "banana" | "video"
    target_kind: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    # Brand watermark settings (unified across slide preview, interactive share, and MP4 stream)
    watermark_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    watermark_text: Mapped[str] = mapped_column(String(32), nullable=False, default="云天智慧")
    watermark_opacity: Mapped[float] = mapped_column(Float, nullable=False, default=0.09)
    watermark_spacing: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    watermark_size: Mapped[int] = mapped_column(Integer, nullable=False, default=24)

    # Dual split read-only share switches & independent high-entropy tokens
    share_ppt_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    share_ppt_token: Mapped[Optional[str]] = mapped_column(String(48), nullable=True, unique=True, index=True)

    share_video_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    share_video_token: Mapped[Optional[str]] = mapped_column(String(48), nullable=True, unique=True, index=True)

    # Interactive Smart Hand Pointer preference for /s/ppt/{token}
    pointer_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    pointer_shape: Mapped[str] = mapped_column(String(20), nullable=False, default="hand")

    updated_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time, onupdate=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "target_kind": self.target_kind,
            "target_id": self.target_id,
            "watermark_enabled": bool(self.watermark_enabled),
            "watermark_text": self.watermark_text or "云天智慧",
            "watermark_opacity": round(float(self.watermark_opacity), 3),
            "watermark_spacing": int(self.watermark_spacing or 100),
            "watermark_size": int(self.watermark_size or 24),
            "share_ppt_enabled": bool(self.share_ppt_enabled),
            "share_ppt_token": self.share_ppt_token,
            "share_ppt_url": f"/s/ppt/{self.share_ppt_token}" if (self.share_ppt_enabled and self.share_ppt_token) else None,
            "share_video_enabled": bool(self.share_video_enabled),
            "share_video_token": self.share_video_token,
            "share_video_url": (
                f"/s/video/{self.share_video_token}" if (self.share_video_enabled and self.share_video_token) else None
            ),
            "pointer_enabled": bool(self.pointer_enabled),
            "pointer_shape": self.pointer_shape or "hand",
            "updated_at": self.updated_at,
        }


class PublishedEdition(Base):
    """Freeze each public channel independently. Its token can rotate without changing content."""

    __tablename__ = "courseware_published_editions"

    policy_id: Mapped[str] = mapped_column(
        ForeignKey("courseware_share_policies.id", ondelete="CASCADE"), primary_key=True
    )
    channel: Mapped[str] = mapped_column(String(8), primary_key=True)
    published_at: Mapped[float] = mapped_column(Float, default=time.time, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    content: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, deferred=True)


class PublishedMedia(Base):
    """Selected assets only. Addressed by public page order, never by original file path."""

    __tablename__ = "courseware_published_media"

    policy_id: Mapped[str] = mapped_column(
        ForeignKey("courseware_share_policies.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), primary_key=True)
    mime: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
