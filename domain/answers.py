"""Comparación conservadora de respuestas y etiquetas de la pantalla."""

import re
import unicodedata
from collections.abc import Sequence


PREFIX = re.compile(r"^\s*([a-zA-Z]|\d+)[.)]\s+(.+)$", re.DOTALL)


def normalized(text: str) -> str:
    # Conservar mayúsculas, exponentes, signos y unidades. NFC no convierte ² en 2.
    return " ".join(unicodedata.normalize("NFC", text).replace("−", "-").split())


def same_option(left: str, right: str) -> bool:
    a, b = normalized(left), normalized(right)
    if not a or not b:
        return False
    first, second = PREFIX.match(a), PREFIX.match(b)
    if first and second and first[1].lower() != second[1].lower():
        return False
    return (first[2] if first else a) == (second[2] if second else b)


def matching_option(answer: str, labels: Sequence[str]) -> int | None:
    matches = [index for index, label in enumerate(labels) if same_option(answer, label)]
    return matches[0] if len(matches) == 1 else None
