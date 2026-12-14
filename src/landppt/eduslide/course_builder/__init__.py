"""Build presentation-based courses from textbooks."""

from landppt.eduslide.course_builder.models import Lesson, Slide
from landppt.eduslide.course_builder.pipeline import run

__all__ = ["Lesson", "Slide", "run"]

__version__ = "0.1.0"
