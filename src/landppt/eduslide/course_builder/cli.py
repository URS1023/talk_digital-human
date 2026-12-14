"""Command-line interface for the course builder."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Sequence

import requests

from landppt.eduslide.course_builder.pipeline import run

DEFAULT_VOICE_PROMPT = (
    "Professional Chinese university lecturer, clear Mandarin, calm, natural pace, "
    "and precise emphasis on technical terms."
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="PDF or MinerU Markdown -> lesson PPTs and narrated videos"
    )
    parser.add_argument("--input", required=True, help="PDF textbook or MinerU generated .md file")
    parser.add_argument("--output", required=True, help="Course output directory")
    parser.add_argument("--video", action="store_true", help="Synthesize narration and compose MP4 videos")
    parser.add_argument("--draft", action="store_true", help="Create offline heuristic plans without LongCat")
    parser.add_argument("--resume", action="store_true", help="Reuse complete existing artifacts")
    parser.add_argument("--max-lessons", type=int)
    parser.add_argument(
        "--pages-per-lesson",
        type=int,
        default=20,
        help="Pages per lesson; use 0 for one lesson per chapter",
    )
    parser.add_argument(
        "--mineru-command",
        default=os.getenv("MINERU_COMMAND", "mineru"),
        help="MinerU CLI command used when input is a PDF",
    )
    parser.add_argument(
        "--longcat-model",
        default=os.getenv("LONGCAT_MODEL", "LongCat-2.0"),
    )
    parser.add_argument(
        "--mimo-model",
        default=os.getenv("MIMO_TTS_MODEL", "mimo-v2.5-tts"),
    )
    parser.add_argument("--voice", default=os.getenv("MIMO_TTS_VOICE", "Chloe"))
    parser.add_argument(
        "--voice-prompt",
        default=os.getenv("MIMO_TTS_PROMPT", DEFAULT_VOICE_PROMPT),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        run(args)
    except (
        requests.RequestException,
        RuntimeError,
        ValueError,
        FileNotFoundError,
        subprocess.CalledProcessError,
    ) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1) from error


__all__ = ["build_parser", "main"]
