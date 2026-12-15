"""SQLAlchemy models for the standalone Digital Human module in LandPPT."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database.models import Base


def _new_job_id() -> str:
    return uuid.uuid4().hex


class _LocalMedia:
    """Durable source files. A NULL owner denotes a site-wide, administrator-managed asset."""

    id: Mapped[str] = mapped_column(String(100), primary_key=True, default=_new_job_id)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    gender: Mapped[str] = mapped_column(String(10), default="")
    description: Mapped[str] = mapped_column(String(240), default="")
    media_type: Mapped[str] = mapped_column(String(12))
    file_path: Mapped[str] = mapped_column(String(255))
    preview_path: Mapped[str] = mapped_column(String(255))
    remote_asset_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    remote_synced_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    remote_node_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    deleted_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)


class LocalAvatar(_LocalMedia, Base):
    __tablename__ = "dh_local_avatars"

    default_voice_id: Mapped[str] = mapped_column(String(100), default="")
    green_screen: Mapped[bool] = mapped_column(Boolean, default=False)


class LocalVoice(_LocalMedia, Base):
    __tablename__ = "dh_local_voices"

    tts_provider: Mapped[str] = mapped_column(String(64), default="qwen3_tts_local")
    sample_audio_path: Mapped[str] = mapped_column(String(255))
    reference_text: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str] = mapped_column(String(24), default="")
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)


class DigitalHumanAsset(Base):
    """Tracks user-uploaded avatars and voices owned by each LandPPT user."""

    __tablename__ = "digital_human_assets"
    __table_args__ = (UniqueConstraint("user_id", "kind", "asset_id", name="uq_dh_asset_owner"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # avatars | voices
    asset_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    created_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time)


class DigitalHumanAvatarSetting(Base):
    """Per-user avatar configuration overrides and workspace soft-deletion."""

    __tablename__ = "digital_human_avatar_settings"
    __table_args__ = (UniqueConstraint("user_id", "asset_id", name="uq_dh_avatar_setting"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    asset_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    config_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    deleted_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time, onupdate=time.time)

    def get_config(self) -> Dict[str, Any]:
        if not self.config_json:
            return {}
        try:
            data = json.loads(self.config_json)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}


class DigitalHumanJob(Base):
    """Persistent digital human video / narrated PPT video generation job."""

    __tablename__ = "digital_human_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_job_id)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False, default="custom")  # landppt | banana | custom
    source_project_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="数字人讲解视频")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    avatar_id: Mapped[str] = mapped_column(String(128), nullable=False)
    voice_id: Mapped[str] = mapped_column(String(128), nullable=False)
    tts_model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    options_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    pages_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    finished_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    output_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time, onupdate=time.time)

    def get_options(self) -> Dict[str, Any]:
        try:
            val = json.loads(self.options_json or "{}")
            return val if isinstance(val, dict) else {}
        except Exception:
            return {}

    def get_pages(self) -> List[Dict[str, Any]]:
        try:
            val = json.loads(self.pages_json or "[]")
            return val if isinstance(val, list) else []
        except Exception:
            return []

    def to_dict(self) -> Dict[str, Any]:
        pages = self.get_pages()
        public_pages = [
            {
                "position": p.get("position"),
                "slide_index": p.get("slide_index"),
                "title": p.get("title", ""),
                "status": p.get("status", "queued"),
                "detail": p.get("detail"),
                "duration": p.get("duration"),
                "video_url": (
                    f"/api/digital-human/jobs/{self.id}/pages/{p.get('position')}/video"
                    if p.get("status") == "completed"
                    else None
                ),
            }
            for p in pages
        ]
        return {
            "id": self.id,
            "user_id": self.user_id,
            "source_type": self.source_type,
            "source_project_id": self.source_project_id,
            "title": self.title,
            "status": self.status,
            "avatar_id": self.avatar_id,
            "voice_id": self.voice_id,
            "tts_model_id": self.tts_model_id,
            "options": {k: v for k, v in self.get_options().items() if k != "remote_ids"},
            "pages": public_pages,
            "finished": self.finished_count,
            "total": self.total_count,
            "output_filename": self.output_filename,
            "video_url": (
                f"/api/digital-human/jobs/{self.id}/video"
                if self.status == "completed" and self.output_path
                else None
            ),
            "error": self.error_message,
            "cancel_requested": self.cancel_requested,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
