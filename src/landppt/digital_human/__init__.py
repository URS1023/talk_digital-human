"""Standalone Digital Human Studio module for LandPPT.

Connects to LAN Digital Human Studio (http://192.168.1.229:8600) with
Qwen 3 TTS, QuickTalk HD, and MiMo TTS for Model Center, Avatar Library,
Voice Workshop, and 1080p PPT + Digital Human video generation.
"""

from .router import router

__all__ = ["router"]
