"""Entidades y objetos de valor del dominio."""

from dataclasses import dataclass
from enum import Enum


class OperationMode(str, Enum):
    SELECT = "select"
    WRITE = "write"


@dataclass(frozen=True)
class ScreenCapture:
    image_bytes: bytes
    mime_type: str
    screen_width: int
    screen_height: int
    origin_x: int
    origin_y: int
    sent_width: int
    sent_height: int


@dataclass(frozen=True)
class Point:
    x: int
    y: int


@dataclass(frozen=True)
class ClickRequest:
    point: Point
    reasoning: str


@dataclass(frozen=True)
class WriteRequest:
    point: Point
    text: str
    reasoning: str


@dataclass(frozen=True)
class ExecutionRecord:
    timestamp: str
    mode: str
    capture_path: str | None
    result: str
