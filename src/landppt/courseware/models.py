"""Page history belongs to the project and is never loaded with the slide list."""
import time

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database.models import Base


class PageRevision(Base):
    __tablename__ = "courseware_page_revisions"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_courseware_revision"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    slide_id: Mapped[str] = mapped_column(String(100), index=True)
    label: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    snapshot: Mapped[dict] = mapped_column(JSON)
