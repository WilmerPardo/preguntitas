"""Guarda el saldo y el token en el perfil de Windows que activó la app."""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import uuid4

from infrastructure.windows_activation import protect


@dataclass(frozen=True)
class LocalLicense:
    device: str
    sequence: int = 0
    remaining: int = 0
    token: str = ""

    @property
    def request(self) -> str:
        return f"ED-{self.device.upper()}-{self.sequence + 1}"


class WindowsLocalLicense:
    def __init__(self) -> None:
        self.path = Path(os.environ["LOCALAPPDATA"]) / "EvaDestroyer" / "licencia.dat"

    def load(self) -> LocalLicense:
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            state = LocalLicense(uuid4().hex)
            self.save(state)
            return state
        try:
            return LocalLicense(**json.loads(protect(data, decrypt=True)))
        except (ValueError, OSError, TypeError) as exc:
            raise ValueError("Windows no pudo leer la licencia guardada. Contacta al vendedor.") from exc

    def save(self, state: LocalLicense) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_bytes(protect(json.dumps(asdict(state)).encode()))
        temporary.replace(self.path)
