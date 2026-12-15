"""Local text recognition. Boxes are fractions of the original page, not CSS pixels."""

from functools import lru_cache
from io import BytesIO
from threading import Lock

from PIL import Image

_engine_lock = Lock()


@lru_cache(maxsize=1)
def _engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def recognize(png: bytes) -> list[dict]:
    with Image.open(BytesIO(png)) as image:
        width, height = image.size
        if width * height > 25_000_000:
            raise ValueError("图片尺寸过大，请缩小后再识别")
        # RapidOCR's session and postprocessor are reused by both video and proofreading.
        with _engine_lock:
            result, _ = _engine()(image.convert("RGB"))
    lines = []
    for polygon, text, confidence in result or []:
        if not str(text).strip():
            continue
        xs, ys = zip(*polygon)
        x, y = max(0, min(xs) / width), max(0, min(ys) / height)
        right, bottom = min(1, max(xs) / width), min(1, max(ys) / height)
        if x >= right or y >= bottom:
            continue
        lines.append(dict(text=str(text).strip(), x=float(x), y=float(y),
                          w=float(right - x), h=float(bottom - y), confidence=float(confidence)))
    return lines
