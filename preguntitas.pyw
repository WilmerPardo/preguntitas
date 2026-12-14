"""Aplicación Windows de EvaDestroyer."""

from __future__ import annotations

import argparse
import ctypes
import io
import json
import os
import tkinter as tk
import webbrowser
from base64 import b64decode
from concurrent.futures import Future
from ctypes import wintypes
from dataclasses import dataclass, replace
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
from tkinter import messagebox, ttk

import pystray
import win32api
import win32event
import winerror
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from PIL import Image, ImageChops

from ai_analysis import GeminiAnalysis, OpenAIAnalysis, analysis_for_token, provider_error_message
from application.review import abstain, review_exercise
from domain.answers import matching_option
from domain.models import ClickRequest, Point, ScreenCapture, WriteRequest
from eva_dashboard import (
    BACKGROUND, BORDER, DESIGN_HEIGHT, DESIGN_WIDTH, FOREGROUND, PAGE_WIDTH, WARNING,
    Dashboard, NavigationRail, SlidingPages,
)
from infrastructure.desktop_actions import PyAutoGUIDesktopActions
from infrastructure.screen_capture import MSSScreenCapture
from infrastructure.windows_clipboard import clear_matching_credentials
from infrastructure.windows_local_license import LocalLicense, WindowsLocalLicense
from infrastructure.windows_ocr import locate_answer
from infrastructure.windows_quiz import Question, locate_question, selection_state
from local_license import ACTIVATION_USES, RECHARGE_USES, verify_code
from premium_protocol import APP_NAME, MAX_ANSWER_LENGTH, Analysis, Mode


SHORTCUTS: dict[Mode, tuple[str, str, str]] = {
    "select": ("Opción múltiple", "X", "F9"),
    "write": ("Respuesta escrita", "C", "F10"),
}
SHORTCUT_KEYS = {key: ord(key) for key in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"}
SHORTCUT_KEYS.update({f"F{number}": 0x6F + number for number in range(1, 12)})
WM_HOTKEY = 0x0312
DISPATCH_INTERVAL_MS = 20
PIXEL_DIFFERENCE = [0 if value <= 16 else 255 for value in range(256)] * 3

SURFACE = "#101010"
CONTROL = "#202020"
MUTED = "#B6B6B6"
ACCENT = "#7624EC"
FOCUS = "#B67DFF"
SUPPORT_HANDLE = "@evadestroyer_"
SUPPORT_URL = f"https://www.instagram.com/{SUPPORT_HANDLE[1:]}/"


def apply_dark_theme(root: tk.Tk) -> None:
    root.configure(background=BACKGROUND)
    root.option_add("*TCombobox*Listbox.background", CONTROL)
    root.option_add("*TCombobox*Listbox.foreground", FOREGROUND)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", FOREGROUND)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame", background=BACKGROUND)
    style.configure("Divider.TFrame", background="#272727")
    style.configure("Card.TFrame", background=SURFACE, bordercolor=BORDER, relief="solid", borderwidth=1)
    style.configure("TLabel", background=BACKGROUND, foreground=FOREGROUND, font=("Segoe UI", 11))
    style.configure("Heading.TLabel", font=("Segoe UI", 19, "bold"))
    style.configure("Status.TLabel", foreground=MUTED, font=("Segoe UI", 10))
    style.configure("Card.TLabel", background=SURFACE, font=("Segoe UI", 10))
    style.configure("CardMuted.TLabel", background=SURFACE, foreground=MUTED, font=("Segoe UI", 10))
    style.configure("Success.TLabel", foreground="#A2E6B2", font=("Segoe UI", 10))
    style.configure("Error.TLabel", foreground=WARNING, font=("Segoe UI", 10))
    style.configure(
        "TEntry", fieldbackground=CONTROL, foreground=FOREGROUND, insertcolor=FOREGROUND,
        selectbackground=ACCENT, selectforeground=FOREGROUND, bordercolor=BORDER,
        lightcolor=CONTROL, darkcolor=CONTROL, padding=(9, 7), font=("Segoe UI", 11),
    )
    style.map("TEntry", fieldbackground=[("readonly", CONTROL)], bordercolor=[("focus", FOCUS)])
    style.configure(
        "TCombobox", fieldbackground=CONTROL, foreground=FOREGROUND, background=CONTROL,
        selectbackground=CONTROL, selectforeground=FOREGROUND, arrowcolor=FOCUS,
        bordercolor=BORDER, lightcolor=CONTROL, darkcolor=CONTROL, padding=(7, 5),
    )
    style.map(
        "TCombobox", fieldbackground=[("readonly", CONTROL)], background=[("active", "#343434")],
        bordercolor=[("focus", FOCUS)],
    )
    style.configure(
        "TButton", padding=(13, 9), background=CONTROL, foreground=FOREGROUND,
        bordercolor=BORDER, lightcolor=CONTROL, darkcolor=CONTROL, font=("Segoe UI", 10, "bold"),
    )
    style.map("TButton", background=[("pressed", "#3A3A3A"), ("active", "#2C2C2C")], bordercolor=[("focus", FOCUS)])
    style.configure(
        "Primary.TButton", background=ACCENT, foreground=FOREGROUND,
        bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT,
    )
    style.map(
        "Primary.TButton", background=[("disabled", "#342549"), ("pressed", "#5F17CB"), ("active", "#8735FF")],
        bordercolor=[("focus", FOCUS)],
    )
    style.configure(
        "Support.TButton", background=BACKGROUND, foreground=FOCUS, bordercolor=BACKGROUND,
        lightcolor=BACKGROUND, darkcolor=BACKGROUND, padding=(6, 2),
        font=("Segoe UI", 9, "underline"),
    )
    style.map(
        "Support.TButton", background=[("pressed", SURFACE), ("active", SURFACE)],
        foreground=[("active", FOREGROUND)], bordercolor=[("focus", FOCUS)],
    )


@dataclass(frozen=True)
class Window:
    handle: int
    bounds: tuple[int, int, int, int]

    @classmethod
    def foreground(cls) -> Window:
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        handle = user32.GetForegroundWindow()
        bounds = wintypes.RECT()
        if not handle or not user32.GetWindowRect(handle, ctypes.byref(bounds)):
            raise ValueError("Abre primero la ventana del ejercicio.")
        return cls(handle, (bounds.left, bounds.top, bounds.right, bounds.bottom))

    def belongs_to_app(self) -> bool:
        process = wintypes.DWORD()
        user32 = ctypes.windll.user32
        user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        user32.GetWindowThreadProcessId(self.handle, ctypes.byref(process))
        return process.value == os.getpid()


def load_shortcuts(path: Path) -> dict[Mode, str]:
    defaults = {mode: key for mode, (_, key, _) in SHORTCUTS.items()}
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults
    if not isinstance(stored, dict):
        return defaults
    keys = {mode: stored.get(mode, default) for mode, default in defaults.items()}
    if all(isinstance(key, str) and key in SHORTCUT_KEYS for key in keys.values()) and len(set(keys.values())) == len(keys):
        return keys
    return defaults


def prepare_provider(token: str) -> Future[GeminiAnalysis | OpenAIAnalysis]:
    """El primer atajo puede capturar la pregunta mientras se carga el cliente de IA."""
    pending = Future()

    def prepare() -> None:
        try:
            pending.set_result(analysis_for_token(token))
        except Exception as exc:
            pending.set_exception(exc)

    Thread(target=prepare, daemon=True).start()
    return pending


def register_shortcuts(
    user32, previous: dict[Mode, str], preferred: dict[Mode, str], required: set[Mode], path: Path | None,
) -> dict[Mode, str]:
    held = set(previous.values())
    newly_registered = set()
    registered = {}
    modifiers = 0x0002 | 0x0004 | 0x4000  # Ctrl, Shift, MOD_NOREPEAT

    def acquire(key: str) -> bool:
        if key in held:
            return True
        virtual_key = SHORTCUT_KEYS[key]
        if user32.RegisterHotKey(None, virtual_key, modifiers, virtual_key):
            newly_registered.add(key)
            return True
        return False

    try:
        for mode, key in preferred.items():
            if acquire(key):
                registered[mode] = key
            elif mode in required:
                raise ValueError(f"Ctrl + Shift + {key} no está disponible. Elige otra tecla.")
        for mode, (_, _, fallback) in SHORTCUTS.items():
            if mode not in registered and fallback not in preferred.values() and acquire(fallback):
                registered[mode] = fallback
        if path is not None:
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(preferred), encoding="utf-8")
            temporary.replace(path)
    except (OSError, ValueError):
        for key in newly_registered:
            user32.UnregisterHotKey(None, SHORTCUT_KEYS[key])
        raise

    for key in held - set(registered.values()):
        user32.UnregisterHotKey(None, SHORTCUT_KEYS[key])
    return registered


def listen_for_hotkeys(
    events: SimpleQueue, stop: Event, updates: SimpleQueue, wake, preferred: dict[Mode, str], path: Path,
) -> None:
    user32 = ctypes.windll.user32
    message = wintypes.MSG()
    registered = {}
    modes_by_id = {}
    try:
        while not stop.is_set():
            while not updates.empty():
                requested = updates.get_nowait()
                if requested != "resume":
                    while user32.PeekMessageW(ctypes.byref(message), None, WM_HOTKEY, WM_HOTKEY, 1):
                        pass  # Descarta pulsaciones de la configuración anterior.
                if requested == "suspend":
                    for key in registered.values():
                        user32.UnregisterHotKey(None, SHORTCUT_KEYS[key])
                    registered = {}
                    modes_by_id = {}
                    continue
                try:
                    if requested == "resume":
                        registered = register_shortcuts(user32, registered, preferred, set(), None)
                    else:
                        changed = {mode for mode in SHORTCUTS if requested[mode] != preferred[mode]}
                        registered = register_shortcuts(user32, registered, requested, changed, path)
                        preferred = requested
                except ValueError as exc:
                    events.put(("error", exc))
                except OSError:
                    events.put(("error", "Windows no pudo guardar los atajos. Vuelve a intentarlo."))
                else:
                    modes_by_id = {SHORTCUT_KEYS[key]: mode for mode, key in registered.items()}
                    events.put(("shortcuts" if requested == "resume" else "shortcuts_saved", (preferred, registered)))
            while user32.PeekMessageW(ctypes.byref(message), None, WM_HOTKEY, WM_HOTKEY, 1):
                mode = modes_by_id.get(message.wParam)
                if mode is not None:
                    events.put(("hotkey", mode))
            win32event.MsgWaitForMultipleObjects((wake,), False, win32event.INFINITE, win32event.QS_HOTKEY)
    finally:
        for key in registered.values():
            user32.UnregisterHotKey(None, SHORTCUT_KEYS[key])


def target_pixel(capture: ScreenCapture, x: int, y: int) -> Point:
    dx = min(capture.screen_width - 1, round(capture.screen_width * x / 1000))
    dy = min(capture.screen_height - 1, round(capture.screen_height * y / 1000))
    return Point(capture.origin_x + dx, capture.origin_y + dy)


def analyze_question(
    provider: GeminiAnalysis | OpenAIAnalysis, capture: ScreenCapture, mode: Mode, question: Question | None,
) -> Analysis:
    text = question.text if question else ""
    labels = tuple(c.name for c in question.targets) if question and mode == "select" else ()
    text_only = mode == "write" and bool(text)
    view = question.crop(capture) if question and not text_only else capture
    result = review_exercise(
        provider, mode, image=None if text_only else view.image_bytes, text=text, anchored=question is not None,
        labels=labels,
    )
    if result.action == "none":
        return result
    if result.action != mode:
        raise ValueError("Acción inesperada.")

    if mode == "write":
        if not question:
            return result
        x, y = question.targets[0].center(capture)
    else:
        match = matching_option(result.answer, labels)
        if match is not None:
            x, y = question.targets[match].center(capture)
        else:
            missing = "No pude confirmar la opción en pantalla. Acerca el ejercicio y vuelve a intentarlo."
            if labels and all(labels):
                return abstain(missing)
            position = locate_answer(view, result.answer, result.x, result.y)
            if position is None:
                return abstain(missing)
            x, y = position
            if question:
                px = x * capture.screen_width / 1000
                py = question.top + y * view.screen_height / 1000
                controls = [
                    c for c in question.targets if not c.name
                    and c.top - 3 <= py <= c.bottom + 3 and c.left - 8 <= px <= c.right + 8
                ]
                if len(controls) != 1:
                    return abstain(missing)
                x, y = controls[0].center(capture)
    return result.model_copy(update={"x": x, "y": y})


def target_unchanged(before: ScreenCapture, after: ScreenCapture, x: int, y: int, mode: Mode) -> bool:
    if (before.sent_width, before.sent_height) != (after.sent_width, after.sent_height):
        return False
    px = min(before.sent_width - 1, round(before.sent_width * x / 1000))
    py = min(before.sent_height - 1, round(before.sent_height * y / 1000))
    area = (max(px - 20, 0), max(py - 12, 0), min(px + 21, before.sent_width), min(py + 13, before.sent_height))
    with Image.open(io.BytesIO(before.image_bytes)) as a, Image.open(io.BytesIO(after.image_bytes)) as b:
        changes = ImageChops.difference(a.crop(area), b.crop(area)).point(PIXEL_DIFFERENCE).getbbox()
    # El cursor de texto intermitente puede cambiar solo una franja vertical del campo.
    return changes is None or (mode == "write" and changes[2] - changes[0] <= 3 and changes[3] - changes[1] >= 8)


class EvaDestroyer:
    def __init__(self, root: tk.Tk, verifier: Ed25519PublicKey, show_event, exit_event, *, background=False) -> None:
        self.root = root
        self.verifier = verifier
        self.show_event = show_event
        self.exit_event = exit_event
        self.vault = WindowsLocalLicense()
        self.license = self.vault.load()
        self.provider = prepare_provider(self.license.token) if self.license.token else None
        self.events = SimpleQueue()
        self.stop = Event()
        self.hotkeys_enabled = False
        self.hotkey_updates = SimpleQueue()
        self.hotkey_wake = win32event.CreateEvent(None, False, False, None)
        self.shortcuts_path = self.vault.path.with_name("atajos.json")
        self.preferred_shortcuts = load_shortcuts(self.shortcuts_path)
        self.active_shortcuts: dict[Mode, str] | None = None
        self.set_hotkeys_enabled(self.provider is not None)
        Thread(
            target=listen_for_hotkeys,
            args=(
                self.events, self.stop, self.hotkey_updates, self.hotkey_wake,
                self.preferred_shortcuts, self.shortcuts_path,
            ),
            daemon=True,
        ).start()
        self.busy = False
        self.capture = MSSScreenCapture()
        self.actions = PyAutoGUIDesktopActions(max_text_length=MAX_ANSWER_LENGTH, smooth_cursor=False)

        root.title(APP_NAME)
        width, height = 620, 430
        scale = min(1, (root.winfo_screenwidth() - 48) / width, (root.winfo_screenheight() - 90) / height)
        root.geometry(f"{round(width * scale)}x{round(height * scale)}")
        root.minsize(540, 375)
        root.protocol("WM_DELETE_WINDOW", self.hide)
        apply_dark_theme(root)
        icon_path = Path(__file__).with_name("assets") / "EvaDestroyer.ico"
        root.iconbitmap(default=str(icon_path))
        with Image.open(icon_path) as source:
            self.skull = source.copy()
        panel = ttk.Frame(root)
        panel.pack(fill="both", expand=True)
        ttk.Frame(panel, height=1, style="Divider.TFrame").pack(fill="x")
        ttk.Button(
            panel, text=f"Dudas y recargas en Instagram · {SUPPORT_HANDLE}",
            style="Support.TButton", cursor="hand2", command=self.open_support,
        ).pack(side="bottom", pady=(0, 6))
        self.content = ttk.Frame(panel)
        self.content.pack(fill="both", expand=True)
        self.pages = SlidingPages(self.content)
        self.rail = NavigationRail(self.content, self.show_status, self.show_recharge, self.show_settings, self.show_active_shortcuts)
        self.content.bind("<Configure>", self.layout_pages)
        self.route = ""
        self.dashboard: Dashboard | None = None
        self.status = tk.StringVar(master=root)
        self.feedback_label: ttk.Label | None = None
        self.tray = pystray.Icon(
            APP_NAME, self.skull, APP_NAME,
            pystray.Menu(
                pystray.MenuItem("Abrir panel", lambda: self.events.put(("show", None)), default=True),
                pystray.MenuItem("Abrir carpeta de apuntes", lambda: self.events.put(("notes", None))),
                pystray.MenuItem("Salir", lambda: self.events.put(("exit", None))),
            ),
        )
        if self.provider is None:
            self.show_activation()
        elif not background:
            self.show_status()
        else:
            self.clear()
        Thread(target=self.tray.run, daemon=True).start()
        self.dispatch_timer = root.after(DISPATCH_INTERVAL_MS, self.dispatch)

    def close(self) -> None:
        self.stop.set()
        win32event.SetEvent(self.hotkey_wake)
        self.tray.stop()
        self.root.after_cancel(self.dispatch_timer)
        self.root.destroy()

    def show(self) -> None:
        if not self.route:
            self.show_status()
        self.root.deiconify()
        if self.route in ("settings", "recharge"):
            self.set_hotkeys_enabled(False)
        self.root.lift()
        self.root.focus_force()
        self.root.update_idletasks()
        frame = wintypes.HWND(int(str(self.root.wm_frame()), 0))
        for attribute, value in (
            (20, 1), (33, 2), (34, 0x363636), (35, 0x090909), (36, 0xF7F7F7),
        ):  # Tema oscuro, esquinas redondas, borde, barra de título y texto.
            data = wintypes.DWORD(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(frame, attribute, ctypes.byref(data), ctypes.sizeof(data))

    def hide(self) -> None:
        self.root.withdraw()
        if self.provider is not None:
            self.set_hotkeys_enabled(True)

    def update_hotkeys(self, request: str | dict[Mode, str]) -> None:
        self.hotkey_updates.put(request)
        win32event.SetEvent(self.hotkey_wake)

    def set_hotkeys_enabled(self, enabled: bool) -> None:
        if enabled != self.hotkeys_enabled:
            self.hotkeys_enabled = enabled
            self.update_hotkeys("resume" if enabled else "suspend")

    def layout_pages(self, _event=None) -> None:
        width, height = self.content.winfo_width(), self.content.winfo_height()
        if self.provider is None:
            self.pages.place(x=0, y=0, relwidth=1, relheight=1)
            return
        if min(width, height) < 160:
            return
        scale = min(width / DESIGN_WIDTH, height / DESIGN_HEIGHT)
        left = (width - DESIGN_WIDTH * scale) / 2
        top = (height - DESIGN_HEIGHT * scale) / 2
        self.pages.place(
            x=round(left), y=round(top), width=round(PAGE_WIDTH * scale), height=round(DESIGN_HEIGHT * scale),
            relwidth=0, relheight=0,
        )
        self.rail.place(x=round(left + 637 * scale), y=round(top + 38 * scale), width=round(50 * scale), height=round(322 * scale))

    def open_page(self, page: tk.Widget, route: str) -> None:
        order = {"activation": 0, "home": 0, "recharge": 1, "settings": 2}
        direction = 1 if order[route] >= order.get(self.route, 0) else -1
        self.route = route
        self.layout_pages()
        self.rail.select(route)
        self.pages.show(page, direction)

    def clear(self) -> None:
        self.dashboard = None
        self.form = None
        self.feedback_label = None
        self.code: ttk.Entry | None = None
        self.token: ttk.Entry | None = None
        self.submit_button: ttk.Button | None = None
        self.shortcut_fields: dict[Mode, ttk.Combobox] = {}
        self.feedback("")

    def show_form(self, route: str) -> None:
        self.clear()
        page = ttk.Frame(self.pages)
        self.form = ttk.Frame(page)
        self.form.place(relx=0.5, rely=0.1, anchor="n", relwidth=0.88)
        self.open_page(page, route)

    def form_action(self, command):
        form = self.form

        def invoke():
            if self.form is form:
                command()

        return invoke

    def heading(self, text: str) -> None:
        ttk.Label(self.form, text=text, style="Heading.TLabel").pack(anchor="w", pady=(0, 6))

    def feedback(self, message: str, style: str = "Status.TLabel") -> None:
        self.status.set(message)
        if self.feedback_label is not None:
            self.feedback_label.configure(style=style)
        if self.dashboard is not None:
            self.dashboard.set_feedback(message, ttk.Style(self.root).lookup(style, "foreground"))

    def report_hotkey_issue(self, message: str, style: str = "Error.TLabel") -> None:
        self.feedback(message, style)
        if self.root.state() == "withdrawn" and self.tray.visible:
            # Windows limita el cuerpo de la notificación a 255 unidades UTF-16.
            preview = message.encode("utf-16-le")[:500].decode("utf-16-le", errors="ignore")
            self.tray.notify(preview)

    def copy_request(self) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(self.license.request)
        self.feedback(f"ID copiado. Envíalo a {SUPPORT_HANDLE} con tu comprobante.", "Success.TLabel")

    def open_support(self) -> None:
        if not webbrowser.open_new_tab(SUPPORT_URL):
            self.feedback(f"Abre Instagram y busca {SUPPORT_HANDLE}.", "Error.TLabel")

    def open_notes(self) -> None:
        folder = self.vault.path.parent / "apuntes"
        try:
            folder.mkdir(exist_ok=True)
            os.startfile(folder)
        except OSError:
            self.report_hotkey_issue("No se pudo abrir la carpeta de apuntes.")

    def credential(self, title: str) -> ttk.Entry:
        ttk.Label(self.form, text=title).pack(anchor="w")
        entry = ttk.Entry(self.form, show="•", exportselection=False)
        entry.pack(fill="x", pady=(4, 12))
        submit = self.form_action(self.apply_credentials)
        entry.bind("<Return>", lambda _event: submit())
        entry.bind("<<Copy>>", lambda _event: "break")
        entry.bind("<<Cut>>", lambda _event: "break")
        return entry

    def form_buttons(self, label: str, command, *, back: bool = True) -> None:
        buttons = ttk.Frame(self.form)
        buttons.pack(fill="x")
        self.submit_button = ttk.Button(buttons, text=label, style="Primary.TButton", command=self.form_action(command))
        self.submit_button.pack(side="left", fill="x", expand=not back)
        if back:
            ttk.Button(buttons, text="Volver", command=self.form_action(self.show_status)).pack(side="right")
        self.feedback_label = ttk.Label(self.form, textvariable=self.status, wraplength=478, style="Status.TLabel")
        self.feedback_label.pack(anchor="w", pady=(12, 0))

    def show_activation(self) -> None:
        self.set_hotkeys_enabled(False)
        self.show_form("activation")
        self.heading("Activa tu licencia")
        ttk.Label(self.form, text=f"Incluye {ACTIVATION_USES} consultas.", style="Status.TLabel").pack(
            anchor="w", pady=(0, 14),
        )
        self.code = self.credential("Código de activación")
        self.token = self.credential("Token de IA (Gemini u OpenAI)")
        self.form_buttons("Activar", self.apply_credentials, back=False)
        self.code.focus_set()

    def show_recharge(self) -> None:
        if self.busy or self.route == "recharge":
            return
        self.set_hotkeys_enabled(False)
        self.show_form("recharge")
        self.heading("Recarga consultas")
        ttk.Label(
            self.form,
            text=f"Envía tu ID y comprobante por Instagram. Pega aquí el código que recibas para sumar {RECHARGE_USES} consultas.",
            justify="left", wraplength=410, style="Status.TLabel",
        ).pack(anchor="w", pady=(0, 14))
        ttk.Label(self.form, text="ID de recarga").pack(anchor="w")
        id_row = ttk.Frame(self.form)
        id_row.pack(fill="x", pady=(4, 12))
        request = ttk.Entry(id_row)
        request.insert(0, self.license.request)
        request.configure(state="readonly")
        request.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Button(id_row, text="Copiar ID", command=self.form_action(self.copy_request)).pack(side="right")
        self.code = self.credential("Código de recarga")
        self.form_buttons("Aplicar código", self.apply_credentials)
        self.code.focus_set()

    def show_settings(self) -> None:
        if self.busy or self.route == "settings":
            return
        self.set_hotkeys_enabled(False)
        self.show_form("settings")
        self.heading("Configura tus atajos")
        ttk.Label(self.form, text="Elige la última tecla de cada atajo.", style="Status.TLabel").pack(
            anchor="w", pady=(0, 14),
        )
        rows = ttk.Frame(self.form, padding=(14, 8), style="Card.TFrame")
        rows.pack(fill="x", pady=(0, 14))
        rows.columnconfigure(0, weight=1)
        for row, (mode, (description, _, _)) in enumerate(SHORTCUTS.items()):
            ttk.Label(rows, text=description, style="Card.TLabel").grid(row=row, column=0, sticky="w", pady=5)
            ttk.Label(rows, text="Ctrl + Shift +", style="CardMuted.TLabel").grid(row=row, column=1, padx=(8, 6))
            field = ttk.Combobox(rows, values=tuple(SHORTCUT_KEYS), width=5, height=10, state="readonly")
            field.set(self.preferred_shortcuts[mode])
            field.grid(row=row, column=2, pady=5)
            self.shortcut_fields[mode] = field
        self.form_buttons("Guardar atajos", self.save_shortcuts)
        self.shortcut_fields["select"].focus_set()

    def save_shortcuts(self) -> None:
        if self.busy or self.submit_button is None:
            return
        requested = {mode: field.get() for mode, field in self.shortcut_fields.items()}
        if len(set(requested.values())) != len(requested):
            self.feedback("Elige una tecla distinta para cada atajo.", "Error.TLabel")
            return
        self.busy = True
        self.submit_button.configure(state="disabled")
        self.update_hotkeys(requested)

    def apply_credentials(self) -> None:
        if self.busy or self.submit_button is None:
            return
        code = self.code.get().strip() if self.code is not None else ""
        token = self.token.get().strip() if self.token is not None else ""
        clear_matching_credentials(self.root.winfo_id(), code, token)
        state = self.license
        first_activation = state.sequence == 0
        provider = self.provider
        added = 0
        try:
            if self.code is not None:
                added = verify_code(code, self.verifier, state.device, state.sequence + 1)
                state = replace(state, sequence=state.sequence + 1, remaining=state.remaining + added)
            if self.token is not None:
                provider = prepare_provider(token)
                state = replace(state, token=token)
        except ValueError as exc:
            self.feedback(str(exc), "Error.TLabel")
            return

        self.submit_button.configure(state="disabled")
        if self.token is not None:
            self.token.delete(0, "end")
        self.feedback("Guardando…")

        def register() -> tuple[LocalLicense, Future]:
            if token:
                client = provider.result()
                try:
                    client.verify_token()
                except Exception as exc:
                    raise ValueError(provider_error_message(client.name, exc)) from exc
            self.vault.save(state)
            return state, provider

        def finished(result: tuple[LocalLicense, Future]) -> None:
            self.license, self.provider = result
            self.show_status()
            if first_activation:
                self.feedback("Activación exitosa.", "Success.TLabel")
                self.root.withdraw()
            else:
                self.feedback(f"Recarga exitosa. Se sumaron {added} consultas.", "Success.TLabel")

        self.run(register, finished)

    def show_status(self) -> None:
        if self.busy and self.route:
            return
        if self.route == "home":
            self.rail.select("home")
            return
        self.clear()
        self.dashboard = Dashboard(
            self.pages, self.skull, self.license.remaining, SHORTCUTS, RECHARGE_USES, self.show_recharge, self.show_settings,
        )
        self.open_page(self.dashboard, "home")
        self.dashboard.set_shortcuts(self.active_shortcuts)
        self.set_hotkeys_enabled(True)

    def show_active_shortcuts(self) -> None:
        self.show_status()
        if self.dashboard is not None:
            self.rail.select("shortcuts")
            self.dashboard.emphasize_shortcuts()

    def run(self, work, done) -> None:
        if self.busy:
            return
        self.busy = True

        def worker() -> None:
            try:
                self.events.put(("done", (done, work())))
            except Exception as exc:
                self.events.put(("error", exc))

        Thread(target=worker, daemon=True).start()

    def dispatch(self) -> None:
        if win32event.WaitForSingleObject(self.exit_event, 0) == win32event.WAIT_OBJECT_0:
            self.close()
            return
        if win32event.WaitForSingleObject(self.show_event, 0) == win32event.WAIT_OBJECT_0:
            self.show()
        try:
            while True:
                event, value = self.events.get_nowait()
                if event == "exit":
                    self.close()
                    return
                if event == "show":
                    self.show()
                elif event == "notes":
                    self.open_notes()
                elif event == "hotkey":
                    self.on_hotkey(value)
                elif event in ("shortcuts", "shortcuts_saved"):
                    self.preferred_shortcuts, self.active_shortcuts = value
                    if event == "shortcuts_saved":
                        self.busy = False
                        self.show_status()
                        self.feedback("Atajos guardados.", "Success.TLabel")
                    elif self.dashboard is not None:
                        self.dashboard.set_shortcuts(self.active_shortcuts)
                elif event == "done":
                    self.busy = False
                    callback, result = value
                    callback(result)
                elif event == "error":
                    self.busy = False
                    self.tray.title = APP_NAME
                    self.report_hotkey_issue(str(value))
                    if self.submit_button is not None:
                        self.submit_button.configure(state="normal")
        except Empty:
            pass
        self.dispatch_timer = self.root.after(DISPATCH_INTERVAL_MS, self.dispatch)

    def on_hotkey(self, mode: Mode) -> None:
        state = self.license
        pending = self.provider
        if self.busy or not self.hotkeys_enabled or pending is None:
            return
        if state.remaining == 0:
            self.report_hotkey_issue(f"Se agotaron tus consultas. Pide una recarga en Instagram a {SUPPORT_HANDLE}.")
            return
        try:
            window = Window.foreground()
            if window.belongs_to_app():
                raise ValueError("Abre primero la ventana del ejercicio.")
        except ValueError as exc:
            self.report_hotkey_issue(str(exc))
            return
        self.feedback("Resolviendo y verificando el ejercicio…")
        self.tray.title = f"{APP_NAME} · Verificando el ejercicio…"

        def analyze_and_apply() -> tuple[LocalLicense, str, bool]:
            if self.stop.is_set() or Window.foreground() != window:
                raise ValueError("La ventana cambió. Vuelve a pulsar el atajo.")
            capture = self.capture.capture_primary(bounds=window.bounds)
            question = locate_question(window.handle, capture, mode)
            provider = pending.result()
            if self.stop.is_set() or Window.foreground() != window:
                raise ValueError("La ventana cambió. Vuelve a pulsar el atajo.")
            try:
                result = analyze_question(provider, capture, mode, question)
            except Exception as exc:
                raise ValueError(f"{provider_error_message(provider.name, exc)} Tu saldo se conservó.") from exc

            if result.action == "none":
                return state, f"{result.explanation or 'Sin respuesta confirmada.'} Tu saldo se conservó.", True
            try:
                outcome = self.apply_answer(window, capture, mode, result, question)
            except Exception as exc:
                return state, f"{exc} Tu saldo se conservó.", True
            updated = replace(state, remaining=state.remaining - 1)
            self.vault.save(updated)
            return updated, outcome, False

        def finished(result: tuple[LocalLicense, str, bool]) -> None:
            self.license, outcome, notify = result
            self.tray.title = APP_NAME
            if self.dashboard is not None:
                self.dashboard.set_balance(self.license.remaining)
            if notify:
                self.report_hotkey_issue(outcome, "Status.TLabel")
            else:
                self.feedback(outcome)

        self.run(analyze_and_apply, finished)

    def apply_answer(
        self, window: Window, capture: ScreenCapture, mode: Mode, result: Analysis, question: Question | None = None,
    ) -> str:
        if result.action == "none":
            return result.explanation or "No se encontró una respuesta para el ejercicio."
        if result.action != mode or result.x is None or result.y is None:
            raise ValueError("No se encontró un destino válido en el ejercicio.")
        if self.stop.is_set() or Window.foreground() != window:
            raise ValueError("La ventana cambió. Vuelve a pulsar el atajo.")

        x, y = result.x, result.y
        latest = self.capture.capture_primary(bounds=window.bounds)
        if not target_unchanged(capture, latest, x, y, mode):
            raise ValueError("El destino cambió. Vuelve a pulsar el atajo.")
        if question and mode == "select":
            # Durante las revisiones puede cambiar el texto aunque el botón conserve su posición.
            if question.crop(capture).image_bytes != question.crop(latest).image_bytes:
                raise ValueError("La pregunta cambió. Vuelve a pulsar el atajo.")
        if self.stop.is_set() or Window.foreground() != window:
            raise ValueError("La ventana cambió. Vuelve a pulsar el atajo.")

        point = target_pixel(capture, x, y)
        if mode == "write":
            outcome = self.actions.write(WriteRequest(point, result.answer, ""))
            if not outcome.startswith("Respuesta escrita en"):
                raise ValueError(outcome)
            return outcome
        outcome = self.actions.click(ClickRequest(point, ""))
        if not outcome.startswith("Clic izquierdo ejecutado"):
            raise ValueError(outcome)
        if self.stop.wait(0.12) or Window.foreground() != window:
            raise ValueError("Cambió la ventana después del clic. Comprueba la selección.")
        marked = selection_state(window.handle, latest, result.answer, x, y)
        if marked is False:
            raise ValueError("Windows no confirmó que se marcara la opción esperada. Revisa la selección.")
        if marked is None:
            return "Clic realizado. Comprueba la selección en pantalla."
        return "Selección verificada."


def license_verifier() -> Ed25519PublicKey:
    config = Path(__file__).with_name("preguntitas-release.json")
    if config.is_file():
        encoded = json.loads(config.read_text(encoding="utf-8-sig"))["license_public_key"]
    else:
        encoded = os.environ.get("EVAD_PUBLIC_KEY", "")
    if not encoded:
        raise ValueError("Compila primero el instalador de EvaDestroyer.")
    return Ed25519PublicKey.from_public_bytes(b64decode(encoded, validate=True))


def main() -> int:
    parser = argparse.ArgumentParser(description=APP_NAME)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--background", action="store_true")
    mode.add_argument("--shutdown", action="store_true")
    args = parser.parse_args()
    instance_name = "Local\\EvaDestroyer-Escritorio"
    show_event = win32event.CreateEvent(None, False, False, instance_name + "-show")
    exit_event = win32event.CreateEvent(None, False, False, instance_name + "-exit")
    mutex = win32event.CreateMutex(None, True, instance_name)
    owns_mutex = win32api.GetLastError() != winerror.ERROR_ALREADY_EXISTS
    try:
        if args.shutdown:
            if not owns_mutex:
                win32event.SetEvent(exit_event)
                wait_result = win32event.WaitForSingleObject(mutex, 10_000)
                owns_mutex = wait_result in (win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED)
            return 0 if owns_mutex else 1
        if not owns_mutex:
            if not args.background:
                win32event.SetEvent(show_event)
            return 0

        root = tk.Tk()
        root.withdraw()
        try:
            app = EvaDestroyer(root, license_verifier(), show_event, exit_event, background=args.background)
            if not args.background or app.provider is None:
                app.show()
            root.mainloop()
        except (ValueError, OSError, KeyError) as exc:
            if not args.background:
                messagebox.showerror(APP_NAME, str(exc), parent=root)
            root.destroy()
            return 1
        return 0
    finally:
        if owns_mutex:
            win32event.ReleaseMutex(mutex)
        mutex.Close()
        show_event.Close()
        exit_event.Close()


if __name__ == "__main__":
    raise SystemExit(main())
