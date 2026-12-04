"""Indexador local de documentos (.pdf, .md, .txt) hacia ChromaDB."""

from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path
from typing import Iterable

import chromadb
import pymupdf

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_BIBLIOGRAFIA_DIR = BASE_DIR / "bibliografia"
DEFAULT_CHROMA_DIR = BASE_DIR / "chroma_db"
COLLECTION_NAME = "bibliografia"

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
SUPPORTED_EXTENSIONS = {".pdf", ".md", ".txt"}
UPSERT_BATCH_SIZE = 100


def get_chroma_collection(
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
):
    """Obtiene o crea la colección persistente de ChromaDB."""
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    return client.get_or_create_collection(name=collection_name)


def compute_file_hash(file_path: Path) -> str:
    """Calcula el hash SHA-256 del archivo para detectar cambios sin re-indexar."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def extract_text(file_path: Path) -> str:
    """Extrae texto plano de archivos PDF, Markdown o TXT."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        pages: list[str] = []
        with pymupdf.open(file_path) as doc:
            for page in doc:
                page_text = page.get_text("text").strip()
                if page_text:
                    pages.append(page_text)
        return "\n\n".join(pages)

    if suffix in {".md", ".txt"}:
        return file_path.read_text(encoding="utf-8", errors="replace")

    raise ValueError(f"Formato no soportado: {file_path.suffix}")


def normalize_text(text: str) -> str:
    """Normaliza saltos de línea y espacios excesivos conservando párrafos."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[str]:
    """Divide texto en fragmentos de ~chunk_size caracteres con solapamiento."""
    if chunk_size <= 0:
        raise ValueError("chunk_size debe ser mayor que 0")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap debe estar en [0, chunk_size)")

    cleaned = normalize_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    total_len = len(cleaned)

    while start < total_len:
        end = min(start + chunk_size, total_len)

        if end < total_len:
            search_from = start + max(chunk_size // 2, 1)
            split_at = max(
                cleaned.rfind("\n", search_from, end),
                cleaned.rfind(" ", search_from, end),
            )
            if split_at > start:
                end = split_at

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= total_len:
            break

        next_start = max(end - overlap, start + 1)
        while next_start < total_len and cleaned[next_start].isspace():
            next_start += 1
        start = next_start

    return chunks


def _iter_supported_files(bibliografia_dir: Path) -> Iterable[Path]:
    """Itera ordenadamente sobre archivos soportados dentro de bibliografia/."""
    if not bibliografia_dir.exists():
        return []
    return sorted(
        path
        for path in bibliografia_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def _get_existing_sources(collection) -> dict[str, set[str]]:
    """Mapa de source -> hashes ya presentes en ChromaDB."""
    existing: dict[str, set[str]] = {}
    records = collection.get(include=["metadatas"])
    for meta in records.get("metadatas") or []:
        if not meta:
            continue
        source = meta.get("source")
        file_hash = meta.get("file_hash", "")
        if source:
            existing.setdefault(str(source), set()).add(str(file_hash))
    return existing


def index_bibliography(
    bibliografia_dir: Path = DEFAULT_BIBLIOGRAFIA_DIR,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    force_reindex: bool = False,
) -> dict[str, int]:
    """Indexa documentos nuevos o modificados en ChromaDB de forma incremental."""
    bibliografia_dir.mkdir(parents=True, exist_ok=True)
    collection = get_chroma_collection(chroma_dir=chroma_dir)

    if force_reindex:
        existing_ids = collection.get(include=[]).get("ids") or []
        if existing_ids:
            collection.delete(ids=existing_ids)

    existing_sources = _get_existing_sources(collection)
    disk_files = list(_iter_supported_files(bibliografia_dir))
    disk_sources: set[str] = set()

    stats = {"indexed_files": 0, "skipped_files": 0, "deleted_sources": 0, "chunks_added": 0}

    for file_path in disk_files:
        rel_source = file_path.relative_to(bibliografia_dir).as_posix()
        disk_sources.add(rel_source)
        file_hash = compute_file_hash(file_path)

        known_hashes = existing_sources.get(rel_source)
        if not force_reindex and known_hashes == {file_hash}:
            stats["skipped_files"] += 1
            print(f"[RAG] Sin cambios, omitido: {rel_source}")
            continue

        if rel_source in existing_sources:
            collection.delete(where={"source": rel_source})

        raw_text = extract_text(file_path)
        chunks = chunk_text(raw_text)
        if not chunks:
            print(f"[RAG] Aviso: sin texto extraíble en {rel_source}")
            continue

        ids = [f"{rel_source}::chunk_{idx}" for idx in range(len(chunks))]
        metadatas = [
            {"source": rel_source, "chunk_index": idx, "file_hash": file_hash}
            for idx in range(len(chunks))
        ]

        for offset in range(0, len(chunks), UPSERT_BATCH_SIZE):
            end = offset + UPSERT_BATCH_SIZE
            collection.upsert(
                ids=ids[offset:end],
                documents=chunks[offset:end],
                metadatas=metadatas[offset:end],
            )

        stats["indexed_files"] += 1
        stats["chunks_added"] += len(chunks)
        print(f"[RAG] Indexado: {rel_source} ({len(chunks)} fragmentos)")

    for obsolete_source in set(existing_sources) - disk_sources:
        collection.delete(where={"source": obsolete_source})
        stats["deleted_sources"] += 1
        print(f"[RAG] Eliminado del índice (archivo ausente): {obsolete_source}")

    return stats


def main() -> None:
    """Punto de entrada CLI para indexar ./bibliografia/."""
    parser = argparse.ArgumentParser(
        description="Indexa archivos PDF, MD y TXT de ./bibliografia/ en ChromaDB."
    )
    parser.add_argument(
        "--reindex",
        action="store_true",
        help="Reconstruye por completo el índice vectorial desde cero.",
    )
    args = parser.parse_args()

    print(f"[RAG] Escaneando {DEFAULT_BIBLIOGRAFIA_DIR}...")
    stats = index_bibliography(force_reindex=args.reindex)
    print(
        "[RAG] Listo -> "
        f"indexados: {stats['indexed_files']}, "
        f"omitidos: {stats['skipped_files']}, "
        f"eliminados: {stats['deleted_sources']}, "
        f"fragmentos nuevos: {stats['chunks_added']}"
    )


if __name__ == "__main__":
    main()
