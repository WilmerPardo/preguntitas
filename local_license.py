"""Códigos de activación y recarga firmados para una instalación."""

import base64
import binascii
import re
import struct
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ACTIVATION_USES = 55
RECHARGE_USES = 50
PAYLOAD = struct.Struct(">16sII")
SIGNATURE_SIZE = 64
COMMON_ACTIVATION = UUID(int=0).bytes


def pack_size(sequence: int) -> int:
    return ACTIVATION_USES if sequence == 1 else RECHARGE_USES


def issue_code(request: str, signer: Ed25519PrivateKey) -> tuple[str, int]:
    match = re.fullmatch(r"ED-([a-f0-9]{32})-([1-9]\d{0,8})", request.strip(), re.IGNORECASE | re.ASCII)
    if match is None:
        raise ValueError("Copia el ID completo que aparece en EvaDestroyer.")
    device, sequence = match.groups()
    return sign_code(UUID(hex=device).bytes, int(sequence), signer)


def issue_initial_code(signer: Ed25519PrivateKey) -> tuple[str, int]:
    return sign_code(COMMON_ACTIVATION, 1, signer)


def sign_code(device: bytes, sequence: int, signer: Ed25519PrivateKey) -> tuple[str, int]:
    uses = pack_size(sequence)
    payload = PAYLOAD.pack(device, sequence, uses)
    encoded = base64.urlsafe_b64encode(payload + signer.sign(payload)).decode().rstrip("=")
    return f"ED1-{encoded}", uses


def verify_code(code: str, verifier: Ed25519PublicKey, device: str, sequence: int) -> int:
    match = re.search(r"(?<![\w-])ED1-([A-Za-z0-9_-]{118})(?![\w-])", code)
    if match is None:
        raise ValueError("Pega el código completo que te dio el vendedor.")
    encoded = match.group(1)
    try:
        data = base64.b64decode(encoded + "==", altchars=b"-_", validate=True)
        if base64.urlsafe_b64encode(data).decode().rstrip("=") != encoded:
            raise ValueError("El código de activación no es válido.")
        payload, signature = data[:-SIGNATURE_SIZE], data[-SIGNATURE_SIZE:]
        verifier.verify(signature, payload)
        installation, pack, uses = PAYLOAD.unpack(payload)
    except (binascii.Error, InvalidSignature, struct.error) as exc:
        raise ValueError("El código de activación no es válido.") from exc
    common_initial = installation == COMMON_ACTIVATION and pack == 1
    if not common_initial and installation != UUID(hex=device).bytes:
        raise ValueError("El código corresponde a otra instalación.")
    if pack < sequence:
        raise ValueError("Este código ya se usó.")
    if pack != sequence or uses != pack_size(sequence):
        raise ValueError("Pide un código nuevo para el ID que muestra esta versión de EvaDestroyer.")
    return uses
