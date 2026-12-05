"""Tools MCP: acciones o consultas atómicas."""

from application.services import DesktopAutomationService, KnowledgeService
from domain.models import ClickRequest, Point, WriteRequest
from domain.ports import ScreenCapturePort


def register_tools(
    mcp,
    automation: DesktopAutomationService,
    knowledge: KnowledgeService,
    capture: ScreenCapturePort,
    on_capture=None,
) -> None:
    @mcp.tool()
    def consultar_bibliografia(consulta: str) -> str:
        """Busca hasta 4 fragmentos relevantes en la bibliografía local indexada."""
        return knowledge.consultar_bibliografia(consulta)

    @mcp.tool()
    def buscar_en_internet(consulta: str) -> str:
        """Busca hasta 4 resultados académicos o técnicos prioritarios en internet."""
        return knowledge.buscar_en_internet(consulta)

    @mcp.tool()
    def hacer_clic_en_opcion(x: int, y: int, razonamiento: str) -> str:
        """Mueve el mouse y hace un clic izquierdo único en una posición absoluta."""
        return automation.hacer_clic(ClickRequest(Point(x, y), razonamiento))

    @mcp.tool()
    def escribir_respuesta(x: int, y: int, texto: str, razonamiento: str) -> str:
        """Hace clic en un campo y pega una respuesta de hasta 100 caracteres."""
        return automation.escribir(WriteRequest(Point(x, y), texto, razonamiento))
