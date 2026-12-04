"""Servidor MCP con herramientas de RAG local, búsqueda web y control del mouse."""

from __future__ import annotations

import ctypes
import math
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

# Compensación obligatoria de DPI en Windows antes de inicializar librerías GUI.
if os.name == "nt":
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception as exc:  # pragma: no cover - solo entornos sin user32
        print(f"[MCP-Server] Aviso al activar DPI awareness: {exc}", file=sys.stderr)

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import pyautogui  # noqa: E402
from ddgs import DDGS  # noqa: E402
from ddgs.exceptions import DDGSException  # noqa: E402
from mcp.server.fastmcp import FastMCP  # noqa: E402

from rag_indexer import get_chroma_collection  # noqa: E402

# Failsafe obligatorio: mover el mouse a la esquina superior izquierda aborta PyAutoGUI.
pyautogui.FAILSAFE = True
# Permite más pasos durante los desplazamientos cortos del cursor.
pyautogui.MINIMUM_SLEEP = 0.012

mcp = FastMCP("AgenteVisualEscritorio")

ACADEMIC_DOMAIN = re.compile(r"\.(?:edu(?:\.[a-z]{2})?|ac\.[a-z]{2})$")
TECHNICAL_DOMAINS = (
    "acm.org",
    "arxiv.org",
    "doi.org",
    "ieee.org",
    "jmlr.org",
    "numpy.org",
    "openreview.net",
    "pandas.pydata.org",
    "python.org",
    "rasbt.github.io",
    "scikit-learn.org",
    "scipy.org",
)


def _log_stderr(message: str) -> None:
    """Escribe logs en stderr para no corromper el canal JSON-RPC en stdout."""
    print(message, file=sys.stderr, flush=True)


@mcp.tool()
def consultar_bibliografia(consulta: str) -> str:
    """Busca los 4 fragmentos más relevantes en la base vectorial local ChromaDB.

    Args:
        consulta: Pregunta, tema o palabras clave a buscar en la bibliografía local.

    Returns:
        Fragmentos relevantes encontrados junto con el archivo fuente correspondiente.
    """
    query_text = consulta.strip()
    if not query_text:
        return "La consulta está vacía. Proporciona términos clave para buscar en la bibliografía."

    collection = get_chroma_collection()
    total_chunks = collection.count()
    if total_chunks == 0:
        return (
            "No hay documentos indexados en ./chroma_db/. "
            "Agrega archivos en ./bibliografia/ y ejecuta rag_indexer.py primero."
        )

    n_results = min(4, total_chunks)
    results = collection.query(
        query_texts=[query_text],
        n_results=n_results,
        include=["documents", "metadatas", "distances"],
    )

    documents = (results.get("documents") or [[]])[0]
    metadatas = (results.get("metadatas") or [[]])[0]
    distances = (results.get("distances") or [[]])[0]

    if not documents:
        return "No se encontraron fragmentos relevantes en la bibliografía local."

    formatted_entries: list[str] = []
    for idx, doc in enumerate(documents, start=1):
        meta = metadatas[idx - 1] if idx - 1 < len(metadatas) and metadatas[idx - 1] else {}
        source = meta.get("source", "desconocido")
        distance = distances[idx - 1] if idx - 1 < len(distances) else None
        dist_info = f" (distancia={distance:.4f})" if isinstance(distance, (int, float)) else ""
        formatted_entries.append(
            f"[Resultado {idx} | Fuente: {source}{dist_info}]\n{doc}"
        )

    return "\n\n---\n\n".join(formatted_entries)


def _web_source_priority(result: dict[str, str]) -> int:
    """Da preferencia a sitios académicos y documentación técnica reconocida."""
    url = result.get("href") or result.get("url") or ""
    try:
        host = (urlsplit(url).hostname or "").rstrip(".")
    except ValueError:
        return 1

    if ACADEMIC_DOMAIN.search(host) or any(
        host == domain or host.endswith(f".{domain}") for domain in TECHNICAL_DOMAINS
    ):
        return 0
    return 1


@mcp.tool()
def buscar_en_internet(consulta: str) -> str:
    """Busca en la web y prioriza publicaciones académicas y documentación técnica.

    Args:
        consulta: Consulta de búsqueda para investigar en internet.

    Returns:
        Lista formateada con título, fragmento y URL de hasta 4 resultados.
    """
    query_text = consulta.strip()
    if not query_text:
        return "La consulta de búsqueda está vacía."

    try:
        search = DDGS(timeout=3)
        try:
            results = search.text(query_text, max_results=8, backend="yahoo,bing")
        except DDGSException:
            results = []
        if not results:
            results = search.text(query_text, max_results=8, backend="auto")
    except DDGSException as exc:
        if "no results" in str(exc).lower():
            return "No se encontraron resultados en internet para esa consulta."
        _log_stderr(f"[MCP-Server] Error en búsqueda web: {exc}")
        return f"Error al buscar en internet: {exc}"
    except Exception as exc:
        _log_stderr(f"[MCP-Server] Error en búsqueda web: {exc}")
        return f"Error al buscar en internet: {exc}"

    if not results:
        return "No se encontraron resultados en internet para esa consulta."

    formatted: list[str] = []
    for idx, item in enumerate(sorted(results, key=_web_source_priority)[:4], start=1):
        title = item.get("title") or "(Sin título)"
        snippet = item.get("body") or "(Sin fragmento)"
        url = item.get("href") or item.get("url") or "(Sin URL)"
        formatted.append(
            f"[Web {idx}] {title}\nFragmento: {snippet}\nURL: {url}"
        )

    return "\n\n".join(formatted)


@mcp.tool()
def hacer_clic_en_opcion(x: int, y: int, razonamiento: str) -> str:
    """Mueve el cursor suavemente a las coordenadas absolutas (x, y) y hace clic izquierdo.

    Args:
        x: Coordenada horizontal absoluta en píxeles de pantalla.
        y: Coordenada vertical absoluta en píxeles de pantalla.
        razonamiento: Explicación breve de por qué se eligió esta opción.

    Returns:
        Confirmación de la acción ejecutada o descripción del error si ocurrió alguno.
    """
    _log_stderr(f"[MCP-Server] Razonamiento: {razonamiento}")
    _log_stderr(f"[MCP-Server] Moviendo cursor a ({x}, {y}) y ejecutando clic izquierdo...")

    screen_width, screen_height = pyautogui.size()
    if not (0 <= x < screen_width and 0 <= y < screen_height):
        msg = (
            f"Coordenadas ({x}, {y}) fuera de los límites de pantalla "
            f"({screen_width}x{screen_height})."
        )
        _log_stderr(f"[MCP-Server] {msg}")
        return msg

    try:
        start_x, start_y = pyautogui.position()
        distance = math.hypot(x - start_x, y - start_y)
        if distance > 10:
            duration = min(0.20, max(0.12, distance / 6500))
            pyautogui.moveTo(x, y, duration=duration, tween=pyautogui.easeInOutQuad, _pause=False)
        pyautogui.click(x=x, y=y, button="left", _pause=False)
    except pyautogui.FailSafeException:
        msg = "Acción abortada por el Failsafe de PyAutoGUI (cursor en esquina superior izquierda)."
        _log_stderr(f"[MCP-Server] {msg}")
        return msg
    except Exception as exc:
        msg = f"Error al ejecutar clic en ({x}, {y}): {exc}"
        _log_stderr(f"[MCP-Server] {msg}")
        return msg

    return f"Clic izquierdo ejecutado en ({x}, {y}). Razonamiento: {razonamiento}"


if __name__ == "__main__":
    mcp.run(transport="stdio")
