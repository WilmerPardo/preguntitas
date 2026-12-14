"""Locate answer labels in the same screenshot sent for analysis."""

import io
import re
import unicodedata

from PIL import Image
from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

from domain.models import ScreenCapture


OPTION_PREFIX = re.compile(r"^\s*(?:[a-z]|\d+)[.)]\s+", re.IGNORECASE)


def normalized_words(text: str) -> list[str]:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.findall(r"\w+", plain)


def matching_option(answer: str, labels: list[str]) -> int | None:
    """Usa una coincidencia inequívoca dentro de la pregunta actual."""
    for strip_prefix in (False, True):
        def clean(text: str) -> list[str]:
            return normalized_words(OPTION_PREFIX.sub("", text) if strip_prefix else text)

        expected = clean(answer)
        matches = [index for index, label in enumerate(labels) if expected and clean(label) == expected]
        if len(matches) == 1:
            return matches[0]
    return None


def locate_answer(capture: ScreenCapture, answer: str, x: int, y: int) -> tuple[int, int]:
    expected = normalized_words(answer)
    if not expected:
        return x, y
    expected_label = normalized_words(OPTION_PREFIX.sub("", answer))

    init_apartment(ApartmentType.MULTI_THREADED)
    try:
        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None or max(capture.sent_width, capture.sent_height) > OcrEngine.max_image_dimension:
            return x, y
        with Image.open(io.BytesIO(capture.image_bytes)) as image, DataWriter() as writer:
            writer.write_bytes(image.convert("RGBA").tobytes("raw", "BGRA"))
            buffer = writer.detach_buffer()
        with SoftwareBitmap.create_copy_from_buffer(
            buffer, BitmapPixelFormat.BGRA8, capture.sent_width, capture.sent_height,
        ) as bitmap:
            result = engine.recognize_async(bitmap).get()

        candidates = []
        for line in result.lines:
            exact = normalized_words(line.text) == expected
            label_matches = expected_label and normalized_words(OPTION_PREFIX.sub("", line.text)) == expected_label
            words = list(line.words)
            if not words or not (exact or label_matches):
                continue
            first = words[0].bounding_rect
            label_left = round(first.x * 1000 / capture.sent_width)
            label_center = round((first.x + first.width / 2) * 1000 / capture.sent_width)
            center_y = round((first.y + first.height / 2) * 1000 / capture.sent_height)
            # Keep the model's control position when it's immediately beside this label.
            click_x = x if label_left - 60 <= x <= label_center else label_center
            candidates.append((abs(center_y - y), not exact, click_x, center_y))
        if not candidates:
            return x, y
        _, _, click_x, click_y = min(candidates)
        return click_x, click_y
    except OSError:
        return x, y
    finally:
        uninit_apartment()
