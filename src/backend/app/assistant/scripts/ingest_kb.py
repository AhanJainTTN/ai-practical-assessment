"""Ingest Markdown knowledge base into Chroma. Run from src/backend: uv run python -m app.assistant.scripts.ingest_kb"""

from app.assistant.rag.chunking import chunk_markdown_file
from app.assistant.rag.store import COLLECTION_NAME, get_chroma_client, get_collection, knowledge_base_files


def main() -> None:
    client = get_chroma_client()
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    collection = get_collection(client)

    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict] = []
    idx = 0

    for path in knowledge_base_files():
        relative = path.name
        content = path.read_text(encoding="utf-8")
        for chunk in chunk_markdown_file(relative, content):
            ids.append(f"chunk-{idx}")
            documents.append(chunk.text)
            metadatas.append(
                {"source_file": chunk.source_file, "heading": chunk.heading},
            )
            idx += 1

    if documents:
        collection.add(ids=ids, documents=documents, metadatas=metadatas)

    print(f"Ingested {len(documents)} chunks from {len(knowledge_base_files())} files.")


if __name__ == "__main__":
    main()