"""Standalone Banana Slides (Vibe Image PPT) module for LandPPT.

Self-contained module implementing an end-to-end image-native PPT workflow:
Idea / Outline / Descriptions -> Outline -> Visual Page Descriptions
-> Concurrent GPT-Image Full-Slide Generation -> Vibe / Box-Mask Editing
-> Version History -> Fullscreen Slideshow & PPTX / PDF Export.
"""

from .router import router

__all__ = ["router"]
