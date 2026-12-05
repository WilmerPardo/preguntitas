"""Resources MCP: contexto de solo lectura para el modelo."""

import json
import os
from pathlib import Path

from domain.ports import ExecutionLogPort


def register_resources(mcp, project_dir: Path, execution_log: ExecutionLogPort) -> None:
    @mcp.resource("agent://logs/latest", name="Ultimo resultado", description="Última ejecución del agente", mime_type="text/plain")
    def ultimo_log() -> str:
        records = execution_log.read_latest(limit=1)
        if not records:
            return "Aún no existen ejecuciones registradas."
        record = records[0]
        return (
            f"timestamp={record.timestamp}\n"
            f"mode={record.mode}\n"
            f"capture_path={record.capture_path or ''}\n"
            f"result={record.result}"
        )

    @mcp.resource("agent://logs/executions", name="Historial de ejecuciones", description="Historial JSONL reciente", mime_type="application/json")
    def historial_ejecuciones() -> str:
        records = execution_log.read_latest(limit=50)
        return json.dumps(
            [
                {
                    "timestamp": record.timestamp,
                    "mode": record.mode,
                    "capture_path": record.capture_path,
                    "result": record.result,
                }
                for record in records
            ],
            ensure_ascii=False,
            indent=2,
        )

    @mcp.resource("agent://config/environment", name="Configuración segura", description="Configuración sin exponer claves", mime_type="text/plain")
    def configuracion_entorno() -> str:
        names = ("GEMINI_MODEL", "GEMINI_FALLBACK_MODEL", "ENABLE_LOCAL_RAG")
        lines = ["Configuración del agente (GEMINI_API_KEY ocultada):"]
        for name in names:
            value = os.getenv(name, "")
            lines.append(f"{name}={value or '(no configurado)'}")
        env_path = project_dir / ".env"
        if env_path.exists():
            for raw_line in env_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                name, value = line.split("=", 1)
                if name in names:
                    lines.append(f"{name}={value.strip()}")
        return "\n".join(dict.fromkeys(lines))

    @mcp.resource("agent://captures/latest", name="Captura reciente", description="Última captura guardada", mime_type="image/jpeg")
    def captura_reciente() -> bytes:
        capture_path = getattr(execution_log, "capture_path", None)
        if not capture_path:
            return b""
        path = Path(capture_path)
        return path.read_bytes() if path.exists() else b""
