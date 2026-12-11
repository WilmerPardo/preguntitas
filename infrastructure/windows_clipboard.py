"""Controla el portapapeles de Windows al introducir credenciales."""

import win32clipboard
import win32con
import win32gui
from pywintypes import error as WindowsError


def copy_private_code(code: str) -> None:
    owner = win32gui.CreateWindow("STATIC", "", 0, 0, 0, 0, 0, 0, 0, 0, None)
    try:
        clipboard_format = win32clipboard.RegisterClipboardFormat("ExcludeClipboardContentFromMonitorProcessing")
        win32clipboard.OpenClipboard(owner)
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(clipboard_format, b"\x00")
            win32clipboard.SetClipboardText(code, win32con.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
    finally:
        win32gui.DestroyWindow(owner)


def clear_matching_credentials(owner: int, *secrets: str) -> None:
    try:
        win32clipboard.OpenClipboard(owner)
        try:
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                current = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT).strip()
                if current and current in secrets:
                    win32clipboard.EmptyClipboard()
        finally:
            win32clipboard.CloseClipboard()
    except WindowsError:
        # El portapapeles puede estar ocupado por otra aplicación.
        pass
