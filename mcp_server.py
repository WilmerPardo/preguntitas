"""Servidor MCP con herramientas de RAG local, búsqueda web y control del mouse."""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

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

mcp = FastMCP("AgenteVisualEscritorio")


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


@mcp.tool()
def buscar_en_internet(consulta: str) -> str:
    """Realiza una búsqueda web en DuckDuckGo limitada a los 4 mejores resultados.

    Args:
        consulta: Consulta de búsqueda para investigar en internet.

    Returns:
        Lista formateada con título, fragmento y URL de hasta 4 resultados.
    """
    query_text = consulta.strip()
    if not query_text:
        return "La consulta de búsqueda está vacía."

    try:
        results = DDGS().text(query_text, max_results=4)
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
    for idx, item in enumerate(results[:4], start=1):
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
        pyautogui.moveTo(x, y, duration=0.35)
        pyautogui.click(button="left")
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
