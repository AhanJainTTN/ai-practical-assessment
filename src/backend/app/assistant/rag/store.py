from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb
from chromadb.utils import embedding_functions

from app.core.config import settings

COLLECTION_NAME = "support_kb"


def get_chroma_client() -> Any:
    path = settings.chroma_path_resolved
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(path))


def get_embedding_function() -> embedding_functions.SentenceTransformerEmbeddingFunction:
    return embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=settings.embedding_model,
    )


def get_collection(client: Any | None = None):
    client = client or get_chroma_client()
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=get_embedding_function(),
    )


def knowledge_base_files() -> list[Path]:
    root = settings.knowledge_base_path_resolved
    skip = {"10_rag_evaluation_questions.md"}
    files = sorted(root.glob("*.md"))
    return [path for path in files if path.name not in skip]