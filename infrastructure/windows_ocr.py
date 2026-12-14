"""Locate answer labels in the same screenshot sent for analysis."""

import io

from PIL import Image
from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

from domain.answers import same_option
from domain.models import ScreenCapture


def confirmed_line(lines, capture: ScreenCapture, answer: str, x: int, y: int) -> tuple[int, int] | None:
    """Exigir una etiqueta única y en la misma fila que el botón indicado."""
    matches = []
    for line in lines:
        if not same_option(answer, line.text.lstrip("○◯◉☐ ")):
            continue
        words = list(line.words)
        if not words:
            continue
        box = words[0].bounding_rect
        center = box.y + box.height / 2
        if abs(center - y * capture.sent_height / 1000) > max(8, box.height):
            continue
        dx = box.x - x * capture.sent_width / 1000
        if not -box.width <= dx <= max(65, box.height * 5):
            continue
        matches.append((x, round(center * 1000 / capture.sent_height)))
    return matches[0] if len(matches) == 1 else None


def locate_answer(capture: ScreenCapture, answer: str, x: int, y: int) -> tuple[int, int] | None:
    init_apartment(ApartmentType.MULTI_THREADED)
    try:
        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None or max(capture.sent_width, capture.sent_height) > OcrEngine.max_image_dimension:
            return None
        with Image.open(io.BytesIO(capture.image_bytes)) as image, DataWriter() as writer:
            writer.write_bytes(image.convert("RGBA").tobytes("raw", "BGRA"))
            buffer = writer.detach_buffer()
        with SoftwareBitmap.create_copy_from_buffer(
            buffer, BitmapPixelFormat.BGRA8, capture.sent_width, capture.sent_height,
        ) as bitmap:
            result = engine.recognize_async(bitmap).get()

        return confirmed_line(result.lines, capture, answer, x, y)
    except OSError:
        return None
    finally:
        uninit_apartment()
