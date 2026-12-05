"""Persistencia JSONL ligera de ejecuciones y capturas recientes."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from domain.models import ExecutionRecord


class ExecutionLog:
    def __init__(self, project_dir: Path) -> None:
        self.project_dir = project_dir
        self.log_dir = project_dir / ".agent-state"
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.log_dir / "executions.jsonl"
        self.capture_path = self.log_dir / "latest-capture.jpeg"

    def append(self, record: ExecutionRecord) -> None:
        payload = {
            "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
            "mode": record.mode,
            "capture_path": record.capture_path,
            "result": record.result,
        }
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def read_latest(self, limit: int = 50) -> list[ExecutionRecord]:
        if not self.log_path.exists():
            return []
        lines = self.log_path.read_text(encoding="utf-8").splitlines()
        records: list[ExecutionRecord] = []
        for line in reversed(lines[-max(1, limit):]):
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            records.append(
                ExecutionRecord(
                    timestamp=str(payload.get("timestamp", "")),
                    mode=str(payload.get("mode", "")),
                    capture_path=payload.get("capture_path"),
                    result=str(payload.get("result", "")),
                )
            )
        return records

    def save_capture(self, image_bytes: bytes) -> str:
        self.capture_path.write_bytes(image_bytes)
        return str(self.capture_path)
