"""Adaptadores de conocimiento local y búsqueda web."""

import re
from urllib.parse import urlsplit

from ddgs import DDGS
from ddgs.exceptions import DDGSException

from rag_indexer import get_chroma_collection


ACADEMIC_DOMAIN = re.compile(r"\.(?:edu(?:\.[a-z]{2})?|ac\.[a-z]{2})$")
TECHNICAL_DOMAINS = (
    "acm.org", "arxiv.org", "doi.org", "ieee.org", "jmlr.org",
    "numpy.org", "openreview.net", "pandas.pydata.org", "python.org",
    "rasbt.github.io", "scikit-learn.org", "scipy.org",
)


class KnowledgeAdapter:
    def search_local(self, query: str) -> str:
        query = query.strip()
        if not query:
            return "La consulta está vacía. Proporciona términos clave."
        collection = get_chroma_collection()
        if collection.count() == 0:
            return "No hay documentos indexados. Ejecuta rag_indexer.py primero."

        results = collection.query(
            query_texts=[query],
            n_results=min(4, collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        documents = (results.get("documents") or [[]])[0]
        metadatas = (results.get("metadatas") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]
        if not documents:
            return "No se encontraron fragmentos relevantes."

        entries = []
        for index, document in enumerate(documents, start=1):
            metadata = metadatas[index - 1] if index - 1 < len(metadatas) else {}
            source = metadata.get("source", "desconocido") if metadata else "desconocido"
            distance = distances[index - 1] if index - 1 < len(distances) else None
            detail = f" (distancia={distance:.4f})" if isinstance(distance, (int, float)) else ""
            entries.append(f"[Resultado {index} | Fuente: {source}{detail}]\n{document}")
        return "\n\n---\n\n".join(entries)

    def search_web(self, query: str) -> str:
        query = query.strip()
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
                return "No se encontraron resultados en internet."
            return f"Error al buscar en internet: {exc}"
        except Exception as exc:
            return f"Error al buscar en internet: {exc}"

        if not results:
            return "No se encontraron resultados en internet."

        def priority(result: dict[str, str]) -> int:
            url = result.get("href") or result.get("url") or ""
            try:
                host = (urlsplit(url).hostname or "").rstrip(".")
            except ValueError:
                return 1
            academic = ACADEMIC_DOMAIN.search(host)
            technical = any(host == domain or host.endswith(f".{domain}") for domain in TECHNICAL_DOMAINS)
            return 0 if academic or technical else 1

        entries = []
        for index, item in enumerate(sorted(results, key=priority)[:4], start=1):
            title = item.get("title") or "(Sin título)"
            snippet = item.get("body") or "(Sin fragmento)"
            url = item.get("href") or item.get("url") or "(Sin URL)"
            entries.append(f"[Web {index}] {title}\nFragmento: {snippet}\nURL: {url}")
        return "\n\n".join(entries)
