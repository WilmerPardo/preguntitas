"""Adaptador PyAutoGUI para acciones reales sobre escritorio Windows."""

import ctypes
import math
import sys

import pyautogui
import pyperclip
from pyautogui import easeInOutQuad

from domain.models import ClickRequest, WriteRequest


class PyAutoGUIDesktopActions:
    def __init__(self, max_text_length: int = 100, *, smooth_cursor: bool = True) -> None:
        self.max_text_length = max_text_length
        self.smooth_cursor = smooth_cursor
        if hasattr(ctypes, "windll"):
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
        pyautogui.FAILSAFE = True
        pyautogui.MINIMUM_SLEEP = 0.012

    def _move_smoothly(self, x: int, y: int) -> None:
        if not self.smooth_cursor:
            return
        start_x, start_y = pyautogui.position()
        distance = math.hypot(x - start_x, y - start_y)
        if distance > 4:
            duration = min(0.45, max(0.24, distance / 3000))
            pyautogui.moveTo(
                x,
                y,
                duration=duration,
                tween=easeInOutQuad,
                _pause=False,
            )

    def _validate_point(self, x: int, y: int) -> str | None:
        screen_width, screen_height = pyautogui.size()
        if not (0 <= x < screen_width and 0 <= y < screen_height):
            return (
                f"Coordenadas ({x}, {y}) fuera de los límites de pantalla "
                f"({screen_width}x{screen_height})."
            )
        return None

    def click(self, request: ClickRequest) -> str:
        x, y = request.point.x, request.point.y
        validation = self._validate_point(x, y)
        if validation:
            return validation
        try:
            print(f"[MCP-Server] Razonamiento: {request.reasoning}", file=sys.stderr, flush=True)
            self._move_smoothly(x, y)
            print(f"[MCP-Server] Moviendo cursor a ({x}, {y}) y ejecutando clic izquierdo...", file=sys.stderr, flush=True)
            pyautogui.click(x=x, y=y, button="left", _pause=False)
        except pyautogui.FailSafeException:
            return "Acción abortada por el Failsafe de PyAutoGUI (cursor en esquina superior izquierda)."
        except Exception as exc:
            print(f"Error al ejecutar clic en ({x}, {y}): {exc}", file=sys.stderr)
            return f"Error al ejecutar clic en ({x}, {y}): {exc}"
        return f"Clic izquierdo ejecutado en ({x}, {y}). Razonamiento: {request.reasoning}"

    def write(self, request: WriteRequest) -> str:
        text = request.text.strip()[:self.max_text_length].rstrip()
        if not text:
            return "No se proporcionó texto para escribir."

        x, y = request.point.x, request.point.y
        validation = self._validate_point(x, y)
        if validation:
            return validation

        try:
            self._move_smoothly(x, y)
            pyautogui.click(x=x, y=y, button="left", _pause=False)
            pyperclip.copy(text)
            pyautogui.hotkey("ctrl", "v", _pause=False)
        except pyautogui.FailSafeException:
            return "Acción abortada por el Failsafe de PyAutoGUI (cursor en esquina superior izquierda)."
        except Exception as exc:
            print(f"Error al escribir la respuesta en ({x}, {y}): {exc}", file=sys.stderr)
            return f"Error al escribir la respuesta en ({x}, {y}): {exc}"
        return f"Respuesta escrita en ({x}, {y}). Razonamiento: {request.reasoning}"
