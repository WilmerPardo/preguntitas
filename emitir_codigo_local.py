"""Genera códigos desde la cuenta de Windows del vendedor."""

import argparse
import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pywintypes import error as WindowsError

from infrastructure.windows_activation import protect
from infrastructure.windows_clipboard import copy_private_code
from local_license import ACTIVATION_USES, RECHARGE_USES, issue_code, issue_initial_code


def seller_key(*, initialize: bool) -> Ed25519PrivateKey:
    key_path = Path(os.environ["LOCALAPPDATA"]) / "EvaDestroyer-Vendedor" / "firmante.dat"
    if initialize:
        key_path.parent.mkdir(parents=True, exist_ok=True)
        if not key_path.exists():
            key = Ed25519PrivateKey.generate()
            protected = protect(key.private_bytes_raw())
            try:
                with key_path.open("xb") as file:
                    file.write(protected)
            except FileExistsError:
                pass
    try:
        return Ed25519PrivateKey.from_private_bytes(protect(key_path.read_bytes(), decrypt=True))
    except FileNotFoundError as exc:
        raise ValueError("Abre el generador en la cuenta de Windows donde se compiló el instalador.") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="EvaDestroyer · Códigos del vendedor")
    parser.add_argument("id", nargs="?", help="ID que se copia desde el panel del cliente.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--public-key", action="store_true", help="Prepara la clave pública para la compilación.")
    mode.add_argument("--inicial", action="store_true", help="Copia el código inicial que se comparte con los compradores.")
    args = parser.parse_args()
    try:
        key = seller_key(initialize=args.public_key)
        if args.public_key:
            print(base64.b64encode(key.public_key().public_bytes_raw()).decode())
            return
        initial = args.inicial
        if not initial and not args.id:
            print(f"1. Copiar código inicial ({ACTIVATION_USES} consultas)")
            print(f"2. Generar código de recarga ({RECHARGE_USES} consultas)")
            choice = input("Selecciona 1 o 2: ").strip()
            if choice not in {"1", "2"}:
                raise ValueError("Abre el generador y elige 1 para activar o 2 para recargar.")
            initial = choice == "1"
        if initial:
            code, uses = issue_initial_code(key)
        else:
            request = args.id or input("Pega el ID de recarga del cliente: ")
            code, uses = issue_code(request, key)
    except (EOFError, OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")

    try:
        copy_private_code(code)
    except WindowsError:
        parser.exit(1, "No se pudo copiar el código. Cierra la aplicación que está usando el portapapeles y vuelve a intentarlo.\n")
    print(f"Código de {uses} consultas copiado. Pégalo en el panel de EvaDestroyer del cliente.")


if __name__ == "__main__":
    main()
