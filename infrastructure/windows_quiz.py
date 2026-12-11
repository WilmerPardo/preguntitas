"""Read open-ended quiz fields exposed by Windows accessibility."""

import re

import uiautomation as automation
from comtypes import COMError

from domain.models import ScreenCapture
from premium_protocol import WrittenQuestion


QUIZ_PLACEHOLDERS = {"escribe tu respuesta aquí", "write your answer here"}
POINTS_LABEL = re.compile(r"\d+(?:[.,]\d+)?\s+(?:puntos?|points?)", re.IGNORECASE)
QUESTION_PREFIX = re.compile(r"^\d+[.)]\s+")


def label_text(control: automation.Control) -> str:
    name = control.Name.strip()
    if name:
        return name
    return " ".join(
        child.Name.strip()
        for child, _ in automation.WalkControl(control, maxDepth=3)
        if isinstance(child, automation.TextControl) and child.Name.strip()
    )


def field_question(field: automation.Control, preceding: list[tuple[automation.Rect, str]]) -> str:
    points = field.GetPreviousSiblingControl()
    label = points.GetPreviousSiblingControl() if points is not None else None
    if label is not None and POINTS_LABEL.fullmatch(label_text(points)):
        heading = label_text(label)
        if QUESTION_PREFIX.match(heading):
            return QUESTION_PREFIX.sub("", heading)

    field_bounds = field.BoundingRectangle
    candidates = [
        (bounds.bottom, QUESTION_PREFIX.sub("", text))
        for bounds, text in preceding
        if 0 <= field_bounds.top - bounds.bottom <= 130
        and abs(field_bounds.left - bounds.left) < 42
    ]
    return max(candidates, default=(0, ""))[1]


def locate_written_question(handle: int, capture: ScreenCapture) -> WrittenQuestion | None:
    try:
        with automation.UIAutomationInitializerInThread():
            window = automation.ControlFromHandle(handle)
            if window is None:
                return None
            headings = []
            for field, _ in automation.WalkControl(window, maxDepth=60):
                if isinstance(field, automation.TextControl):
                    heading = field.Name.strip()
                    if QUESTION_PREFIX.match(heading):
                        headings.append((field.BoundingRectangle, heading))
                if not isinstance(field, automation.EditControl) or not field.IsEnabled:
                    continue
                if field.Name.rstrip(". …").casefold() not in QUIZ_PLACEHOLDERS:
                    continue
                if field.IsOffscreen:
                    continue
                value = field.GetValuePattern()
                if value is None or (value.Value or "").strip():
                    continue
                bounds = field.BoundingRectangle
                x = (bounds.left + bounds.right) / 2 - capture.origin_x
                y = (bounds.top + bounds.bottom) / 2 - capture.origin_y
                if not (0 <= x < capture.screen_width and 0 <= y < capture.screen_height):
                    continue
                question = field_question(field, headings)
                if not question or len(question) > 1500:
                    continue
                return WrittenQuestion(
                    question=question,
                    x=round(x * 1000 / capture.screen_width),
                    y=round(y * 1000 / capture.screen_height),
                )
    except (COMError, OSError):
        return None
    return None
