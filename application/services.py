"""Casos de uso independientes de SDK y controles gráficos concretos."""

from domain.models import ClickRequest, ExecutionRecord, WriteRequest
from domain.ports import DesktopActionPort, ExecutionLogPort, KnowledgePort


class KnowledgeService:
    def __init__(self, knowledge: KnowledgePort) -> None:
        self._knowledge = knowledge

    def consultar_bibliografia(self, consulta: str) -> str:
        return self._knowledge.search_local(consulta)

    def buscar_en_internet(self, consulta: str) -> str:
        return self._knowledge.search_web(consulta)


class DesktopAutomationService:
    def __init__(self, desktop: DesktopActionPort, logs: ExecutionLogPort) -> None:
        self._desktop = desktop
        self._logs = logs

    def hacer_clic(self, request: ClickRequest) -> str:
        result = self._desktop.click(request)
        self._logs.append(ExecutionRecord("", "select", None, result))
        return result

    def escribir(self, request: WriteRequest) -> str:
        if len(request.text) > 100:
            request = WriteRequest(request.point, request.text[:100].rstrip(), request.reasoning)
        result = self._desktop.write(request)
        self._logs.append(ExecutionRecord("", "write", None, result))
        return result
