"""Encuentra la primera pregunta pendiente en la ventana activa de Windows."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, replace
from queue import Empty, SimpleQueue
from threading import Lock, Thread
from time import monotonic
from typing import Literal

import comtypes.client
from PIL import Image

from domain.answers import same_option
from domain.models import ScreenCapture
from premium_protocol import Mode


QUIZ_PLACEHOLDERS = {"escribe tu respuesta aquí", "write your answer here", "tu respuesta", "your answer"}
QUESTION_PREFIX = re.compile(r"^(?:(?:pregunta|question)\s+\d+\b[.):\-]?|\d+[.)](?!\d))\s*", re.I)
POINTS_LABEL = re.compile(r"\d+(?:[.,]\d+)?\s+(?:puntos?|points?)", re.I)
VISUAL_REFERENCE = re.compile(r"\b(?:figura|imagen|gráfic[oa]|tabla|diagrama|figure|chart|table)s?\b", re.I)
SCAN_TIMEOUT = 0.25
scan_in_progress = Lock()


@dataclass(frozen=True)
class Control:
    kind: str
    name: str
    left: int
    top: int
    right: int
    bottom: int
    answered: bool | None = False

    def center(self, capture: ScreenCapture) -> tuple[int, int]:
        return (
            round((self.left + self.right) * 500 / capture.screen_width),
            round((self.top + self.bottom) * 500 / capture.screen_height),
        )


@dataclass(frozen=True)
class Question:
    top: int
    bottom: int
    text: str
    targets: tuple[Control, ...]

    def crop(self, capture: ScreenCapture) -> ScreenCapture:
        scale = capture.sent_height / capture.screen_height
        top = round(self.top * scale)
        bottom = round(self.bottom * scale)
        with Image.open(io.BytesIO(capture.image_bytes)) as image, io.BytesIO() as buffer:
            image.crop((0, top, capture.sent_width, bottom)).save(buffer, "JPEG", quality=90)
            return replace(
                capture, image_bytes=buffer.getvalue(), origin_y=capture.origin_y + self.top,
                screen_height=self.bottom - self.top, sent_height=bottom - top,
            )


def first_pending(controls: list[Control], height: int, mode: Mode) -> Question | Literal["complete"] | None:
    """Ordena por posición, independientemente del orden del árbol de accesibilidad."""
    ordered = sorted(controls, key=lambda item: (item.top, item.left))
    headings = [c for c in ordered if c.kind == "text" and QUESTION_PREFIX.match(c.name)]
    if not headings:
        headings = [c for c in ordered if c.kind == "text" and c.name.startswith("¿")]
    if not headings:
        return None
    if any(c.kind == mode and c.top < headings[0].top for c in ordered):
        return None  # Hay controles anteriores sin un enunciado identificable.
    for index, heading in enumerate(headings):
        end = headings[index + 1].top if index + 1 < len(headings) else height
        block = [c for c in ordered if heading.top <= c.top < end]
        targets = [c for c in block if c.kind == mode]
        if not targets:
            if any(c.kind in ("select", "write") for c in block):
                continue
            return None  # No saltar una pregunta cuyos controles no expone Windows.
        if mode == "select":
            if any(c.answered for c in targets):
                continue
            if len(targets) < 2:
                return None
        else:
            targets = [c for c in targets if not c.answered]
            if not targets:
                continue
            targets = targets[:1]

        last = max(c.bottom for c in targets)
        if heading.top < 0 or last > end or last <= heading.top:
            return None
        text = QUESTION_PREFIX.sub("", heading.name).strip()
        # Enunciados partidos, imágenes y estados desconocidos requieren análisis visual.
        if (len(text) > 1500 or VISUAL_REFERENCE.search(text) or targets[0].answered is None or any(
            c.kind == "text" and c is not heading and c.top < targets[0].top
            and not POINTS_LABEL.fullmatch(c.name) for c in block
        )):
            text = ""
        return Question(max(0, heading.top - 4), min(last + 6, end), text, tuple(targets))
    return "complete" if any(c.kind == mode for c in ordered) else None


def read_controls(handle: int, capture: ScreenCapture, deadline: float) -> list[Control]:
    # Una consulta con caché evita un viaje entre procesos por cada propiedad de cada nodo.
    ui = comtypes.client.GetModule("UIAutomationCore.dll")
    client = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)
    window = client.ElementFromHandle(handle)
    kinds = {
        ui.UIA_TextControlTypeId: "text", ui.UIA_EditControlTypeId: "write",
        ui.UIA_RadioButtonControlTypeId: "select", ui.UIA_CheckBoxControlTypeId: "select",
    }
    condition = None
    for control_type in kinds:
        matches = client.CreatePropertyCondition(ui.UIA_ControlTypePropertyId, control_type)
        condition = matches if condition is None else client.CreateOrCondition(condition, matches)
    cache = client.CreateCacheRequest()
    for prop in (
        ui.UIA_ControlTypePropertyId, ui.UIA_NamePropertyId, ui.UIA_BoundingRectanglePropertyId,
        ui.UIA_IsEnabledPropertyId, ui.UIA_IsOffscreenPropertyId, ui.UIA_IsPasswordPropertyId,
        ui.UIA_IsValuePatternAvailablePropertyId, ui.UIA_ValueValuePropertyId, ui.UIA_ValueIsReadOnlyPropertyId,
        ui.UIA_IsSelectionItemPatternAvailablePropertyId, ui.UIA_SelectionItemIsSelectedPropertyId,
        ui.UIA_IsTogglePatternAvailablePropertyId, ui.UIA_ToggleToggleStatePropertyId,
    ):
        cache.AddProperty(prop)
    elements = window.FindAllBuildCache(ui.TreeScope_Descendants, condition, cache)
    controls = []
    for index in range(elements.Length):
        if monotonic() >= deadline:
            return []  # Nunca tomar una decisión con un árbol parcial.
        element = elements.GetElement(index)
        if element.CachedIsOffscreen or element.CachedIsPassword:
            continue
        kind = kinds[element.CachedControlType]
        name = (element.CachedName or "").strip()
        rect = element.CachedBoundingRectangle
        left, right = rect.left - capture.origin_x, rect.right - capture.origin_x
        top, bottom = rect.top - capture.origin_y, rect.bottom - capture.origin_y
        if right <= left or bottom <= top or not (
            0 <= (left + right) / 2 < capture.screen_width and 0 <= (top + bottom) / 2 < capture.screen_height
        ):
            continue
        get = element.GetCachedPropertyValue
        answered = None
        if kind == "text":
            if not name:
                continue
        elif kind == "write":
            if name.rstrip(". …").casefold() not in QUIZ_PLACEHOLDERS:
                continue
            if get(ui.UIA_IsValuePatternAvailablePropertyId):
                answered = bool((get(ui.UIA_ValueValuePropertyId) or "").strip() or get(ui.UIA_ValueIsReadOnlyPropertyId))
        elif get(ui.UIA_IsSelectionItemPatternAvailablePropertyId):
            answered = bool(get(ui.UIA_SelectionItemIsSelectedPropertyId))
        elif get(ui.UIA_IsTogglePatternAvailablePropertyId):
            answered = bool(get(ui.UIA_ToggleToggleStatePropertyId))
        if kind != "text" and not element.CachedIsEnabled and not answered:
            continue
        controls.append(Control(kind, name, left, top, right, bottom, answered))
    return controls


def scan_controls(handle: int, capture: ScreenCapture) -> list[Control] | None:
    if not scan_in_progress.acquire(blocking=False):
        return None
    result = SimpleQueue()
    deadline = monotonic() + SCAN_TIMEOUT

    def scan() -> None:
        controls = None
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            try:
                controls = read_controls(handle, capture, deadline)
            finally:
                comtypes.CoUninitialize()
        except (comtypes.COMError, OSError, LookupError, ValueError, AttributeError):
            pass  # El análisis de imagen sigue disponible sin accesibilidad.
        finally:
            scan_in_progress.release()
            result.put(controls)

    try:
        Thread(target=scan, daemon=True).start()
    except RuntimeError:
        scan_in_progress.release()
        return None
    try:
        return result.get(timeout=max(0, deadline - monotonic()))
    except Empty:
        return None


def selection_state(handle: int, capture: ScreenCapture, answer: str, x: int, y: int) -> bool | None:
    """Leer la selección real cuando Windows expone el control tras el clic."""
    px, py = x * capture.screen_width / 1000, y * capture.screen_height / 1000
    targets = [
        item for item in scan_controls(handle, capture) or []
        if item.kind == "select" and item.left <= px <= item.right and item.top <= py <= item.bottom
    ]
    if len(targets) != 1:
        return None
    control = targets[0]
    if control.name and not same_option(answer, control.name):
        return False
    return control.answered


def locate_question(handle: int, capture: ScreenCapture, mode: Mode) -> Question | None:
    question = first_pending(scan_controls(handle, capture) or [], capture.screen_height, mode)
    if question == "complete":
        raise ValueError("Ya respondiste las preguntas visibles de este tipo. Desplázate para ver más.")
    return question
