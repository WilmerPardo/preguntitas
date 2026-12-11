"""Contrato entre la aplicación Windows y su servicio."""

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, Field, model_validator


APP_NAME = "EvaDestroyer"
PRICE_USD_CENTS = 1000
DEFAULT_INCLUDED_USES = 220
MAX_ANSWER_LENGTH = 1500
MAX_IMAGE_BYTES = 2_000_000
Mode = Literal["select", "write"]


def normalize_activation_code(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).upper()
    text = "".join(
        "-" if unicodedata.category(char) == "Pd" or char == "−" else char
        for char in text if unicodedata.category(char) != "Cf"
    )
    gift = re.search(r"(?<![A-Z0-9])PQ(?:[\s-]*[A-F0-9]{6}){5}(?![A-Z0-9])", text)
    if gift:
        characters = re.sub(r"[\s-]", "", gift.group())[2:]
        return "PQ-" + "-".join(characters[index:index + 6] for index in range(0, 30, 6))
    receipt = re.search(r"(?<![A-Z0-9])[A-F0-9]{8}(?:[\s-]*[A-F0-9]{8}){3}(?![A-Z0-9])", text)
    if receipt:
        characters = re.sub(r"[\s-]", "", receipt.group())
        return "-".join(characters[index:index + 8] for index in range(0, 32, 8))
    text = text.strip()
    if re.fullmatch(r"[A-Z0-9-]{12,80}", text):
        return text
    raise ValueError("Pega el código completo que recibiste.")


class Analysis(BaseModel):
    action: Literal["none", "select", "write"]
    answer: str = Field(max_length=MAX_ANSWER_LENGTH)
    explanation: str = Field(max_length=500)
    x: int | None = Field(ge=0, le=1000)
    y: int | None = Field(ge=0, le=1000)

    @model_validator(mode="after")
    def check_target(self) -> "Analysis":
        if self.action != "none" and (self.x is None or self.y is None or not self.answer.strip()):
            raise ValueError("Una acción requiere respuesta y coordenadas.")
        return self


class WrittenQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=1500, pattern=r"\S")
    x: int = Field(ge=0, le=1000)
    y: int = Field(ge=0, le=1000)
