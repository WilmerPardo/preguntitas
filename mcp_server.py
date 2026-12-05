"""Composition root del servidor MCP. Conecta puertos con adaptadores reales."""

from pathlib import Path

from mcp.server.fastmcp import FastMCP

from application.services import DesktopAutomationService, KnowledgeService
from infrastructure.desktop_actions import PyAutoGUIDesktopActions
from infrastructure.execution_log import ExecutionLog
from infrastructure.knowledge import KnowledgeAdapter
from infrastructure.screen_capture import MSSScreenCapture
from interfaces.mcp.prompts import register_prompts
from interfaces.mcp.resources import register_resources
from interfaces.mcp.tools import register_tools

import pyautogui
from ddgs import DDGS
from ddgs.exceptions import DDGSException

PROJECT_DIR = Path(__file__).resolve().parent
mcp = FastMCP("AgenteVisualEscritorio")

execution_log = ExecutionLog(PROJECT_DIR)
knowledge_service = KnowledgeService(KnowledgeAdapter())
desktop_service = DesktopAutomationService(PyAutoGUIDesktopActions(), execution_log)
screen_capture = MSSScreenCapture()

register_tools(
    mcp,
    automation=desktop_service,
    knowledge=knowledge_service,
    capture=screen_capture,
    on_capture=execution_log.save_capture,
)
register_resources(mcp, PROJECT_DIR, execution_log)
register_prompts(mcp)


# Funciones de compatibilidad para usos existentes en scripts y pruebas.
def consultar_bibliografia(consulta: str) -> str:
    return knowledge_service.consultar_bibliografia(consulta)


def buscar_en_internet(consulta: str) -> str:
    query = consulta.strip()
    if not query:
        return "La consulta de búsqueda está vacía."
    try:
        search = DDGS(timeout=3)
        try:
            results = search.text(query, max_results=8, backend="yahoo,bing")
        except DDGSException:
            results = []
        if not results:
            results = search.text(query, max_results=8, backend="auto")
    except DDGSException as exc:
        if "no results" in str(exc).lower():
            return "No se encontraron resultados en internet para esa consulta."
        return f"Error al buscar en internet: {exc}"
    except Exception as exc:
        return f"Error al buscar en internet: {exc}"
    if not results:
        return "No se encontraron resultados en internet para esa consulta."

    def priority(item: dict[str, str]) -> int:
        url = item.get("href") or item.get("url") or ""
        if "scikit-learn.org" in url or ".edu" in url or ".ac." in url:
            return 0
        return 1

    entries = []
    for index, item in enumerate(sorted(results, key=priority)[:4], start=1):
        title = item.get("title") or "(Sin título)"
        snippet = item.get("body") or "(Sin fragmento)"
        url = item.get("href") or item.get("url") or "(Sin URL)"
        entries.append(f"[Web {index}] {title}\nFragmento: {snippet}\nURL: {url}")
    return "\n\n".join(entries)


def hacer_clic_en_opcion(x: int, y: int, razonamiento: str) -> str:
    from domain.models import ClickRequest, Point

    return desktop_service.hacer_clic(ClickRequest(Point(x, y), razonamiento))


def escribir_respuesta(x: int, y: int, texto: str, razonamiento: str) -> str:
    from domain.models import Point, WriteRequest

    return desktop_service.escribir(WriteRequest(Point(x, y), texto, razonamiento))


def capturar_pantalla(max_width: int = 1600) -> dict:
    capture = screen_capture.capture_primary(max_width=max_width)
    return {
        "screen_width": capture.screen_width,
        "screen_height": capture.screen_height,
        "sent_width": capture.sent_width,
        "sent_height": capture.sent_height,
        "mime_type": capture.mime_type,
        "capture_path": execution_log.save_capture(capture.image_bytes),
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
