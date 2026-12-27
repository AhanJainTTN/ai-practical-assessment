from dataclasses import dataclass

from app.assistant.rag.store import get_collection
from app.core.config import settings


@dataclass
class RetrievedChunk:
    text: str
    source_file: str
    heading: str
    distance: float


class KnowledgeRetriever:
    def __init__(self, collection=None) -> None:
        self._collection = collection

    @property
    def collection(self):
        if self._collection is None:
            self._collection = get_collection()
        return self._collection

    def retrieve(self, query: str, top_k: int | None = None) -> list[RetrievedChunk]:
        k = top_k or settings.rag_top_k
        try:
            result = self.collection.query(query_texts=[query], n_results=k)
        except Exception:
            return []

        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        chunks: list[RetrievedChunk] = []
        for doc, meta, dist in zip(documents, metadatas, distances, strict=False):
            if not doc:
                continue
            chunks.append(
                RetrievedChunk(
                    text=doc,
                    source_file=(meta or {}).get("source_file", "unknown"),
                    heading=(meta or {}).get("heading", ""),
                    distance=float(dist),
                ),
            )
        return chunks

    def has_relevant_context(self, chunks: list[RetrievedChunk]) -> bool:
        if not chunks:
            return False
        best = min(chunk.distance for chunk in chunks)
        return best <= settings.rag_score_threshold