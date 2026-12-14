"""Standalone EduSlide AI (教材工坊) module integrated into LandPPT.

Self-contained PDF textbook -> MinerU OCR -> Course Syllabus Splitting
-> Native PPTX + Narrated Video (MP4 + SRT) workbench.
"""

from .router import router

__all__ = ["router"]
