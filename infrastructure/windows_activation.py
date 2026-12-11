"""Persiste el acceso mediante DPAPI, con alcance al usuario de Windows."""

from __future__ import annotations

import base64
import ctypes
import hmac
import json
import os
import secrets
from ctypes import wintypes
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path


class DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def protect(data: bytes, *, decrypt: bool = False) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    function = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    function.argtypes = [
        ctypes.POINTER(DataBlob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DataBlob),
    ]
    function.restype = wintypes.BOOL

    source = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    incoming = DataBlob(len(data), source)
    outgoing = DataBlob()
    if not function(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(outgoing)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(outgoing.data, outgoing.size)
    finally:
        kernel32.LocalFree(outgoing.data)


@dataclass(frozen=True)
class ActivationState:
    device: str
    code: str = ""
    installation_key: str = ""
    original_code: str = ""

    def credentials_for(self, code: str) -> ActivationState:
        installation_key = self.installation_key or self.device
        # La primera versión vinculaba el código guardado al token de instalación directamente.
        original_code = self.original_code if self.installation_key else self.code
        if code == original_code:
            device = installation_key
        else:
            digest = hmac.digest(installation_key.encode(), code.encode(), "sha256")
            device = base64.urlsafe_b64encode(digest).decode().rstrip("=")
        return ActivationState(device, code, installation_key, original_code)


class WindowsActivation:
    def __init__(self, api_url: str) -> None:
        service_id = sha256(api_url.encode()).hexdigest()[:12]
        self.path = Path(os.environ["LOCALAPPDATA"]) / "Preguntitas" / f"activation-{service_id}.dat"

    def load(self) -> ActivationState:
        try:
            encrypted = self.path.read_bytes()
        except FileNotFoundError:
            state = ActivationState(secrets.token_urlsafe(32))
            self.save(state)
            return state
        try:
            return ActivationState(**json.loads(protect(encrypted, decrypt=True)))
        except (ValueError, OSError, TypeError):
            state = ActivationState(secrets.token_urlsafe(32))
            self.save(state)
            return state

    def save(self, state: ActivationState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_bytes(protect(json.dumps(asdict(state)).encode()))
        temporary.replace(self.path)
