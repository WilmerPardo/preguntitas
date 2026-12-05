"""Puertos hexagonales consumidos por la aplicación."""

from typing import Protocol

from .models import ClickRequest, ExecutionRecord, ScreenCapture, WriteRequest


class ScreenCapturePort(Protocol):
    def capture_primary(self, max_width: int = 1600) -> ScreenCapture: ...


class DesktopActionPort(Protocol):
    def click(self, request: ClickRequest) -> str: ...
    def write(self, request: WriteRequest) -> str: ...


class KnowledgePort(Protocol):
    def search_local(self, query: str) -> str: ...
    def search_web(self, query: str) -> str: ...


class ExecutionLogPort(Protocol):
    def append(self, record: ExecutionRecord) -> None: ...
    def read_latest(self, limit: int = 50) -> list[ExecutionRecord]: ...
