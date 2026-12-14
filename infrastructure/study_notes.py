"""Búsqueda local y acotada en los apuntes de la aplicación de Windows."""

import math
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path


BUNDLED = Path(__file__).resolve().parents[1] / "bibliografia"
STOP_WORDS = set("""
    que cual cuales los las del con sin sobre para por como donde una uno unos unas
    son esta este estos estas entre mas cuando segun cada siguiente siguientes
    opcion opciones respuesta respuestas correcta correcto incorrecto incorrecta
    pregunta ejemplo todos todas ninguna ninguno puede debe hay corresponde
    what which the and are for from with that following answer correct
""".split())


def terms(text: str) -> set[str]:
    plain = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    return set(re.findall(r"[a-z][a-z0-9]{2,}", plain)) - STOP_WORDS


def passages(folder: Path):
    """Solo archivos de texto del directorio elegido, sin seguir enlaces."""
    try:
        files = sorted(folder.iterdir())
    except OSError:
        return
    budget = 4_000_000
    for path in files:
        if path.suffix.lower() not in {".md", ".txt"} or path.is_symlink():
            continue
        try:
            if not path.is_file() or path.stat().st_size > min(512_000, budget):
                continue
            data = path.read_bytes()
            budget -= len(data)
            text = data.decode("utf-8-sig")
        except (OSError, UnicodeError):
            continue
        heading = ""
        chunk = ""
        for line in text.splitlines() + ["#"]:
            if line.startswith("#") or len(chunk) + len(line) > 800:
                if chunk.strip():
                    yield (heading + "\n" + chunk).strip()
                chunk = ""
            if line.startswith("#"):
                heading = line[:120]
                continue
            while len(line) > 800:
                yield heading + "\n" + line[:800]
                line = line[700:]
            chunk += line + "\n"


def relevant_notes(question: str, folders: tuple[Path, ...] | None = None) -> str:
    query = terms(question)
    if not query:
        return ""
    if folders is None:
        folders = (BUNDLED,)
        if os.environ.get("LOCALAPPDATA"):
            folders = (Path(os.environ["LOCALAPPDATA"]) / "EvaDestroyer" / "apuntes", BUNDLED)
    matches = {}
    counts = Counter()
    total = 0
    for folder in folders:
        for chunk in passages(folder):
            total += 1
            common = query & terms(chunk)
            if common:
                counts.update(common)
                matches[chunk] = common

    # Favorecer conceptos distintivos frente a palabras frecuentes de una asignatura.
    scores = {}
    for chunk, common in matches.items():
        if len(common) == 1 and counts[next(iter(common))] > max(1, total // 5):
            continue
        scores[chunk] = sum(math.log((total + 1) / counts[word]) for word in common)
    return "\n\n".join(sorted(scores, key=scores.get, reverse=True)[:3])[:2400]
