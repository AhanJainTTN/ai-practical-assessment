from dataclasses import dataclass


@dataclass
class DocumentChunk:
    text: str
    source_file: str
    heading: str


def chunk_markdown_file(relative_path: str, content: str, max_chars: int = 1000) -> list[DocumentChunk]:
    sections: list[tuple[str, str]] = []
    current_heading = "Introduction"
    buffer: list[str] = []

    for line in content.splitlines():
        if line.startswith("#"):
            if buffer:
                sections.append((current_heading, "\n".join(buffer).strip()))
                buffer = []
            current_heading = line.lstrip("#").strip() or current_heading
        else:
            buffer.append(line)
    if buffer:
        sections.append((current_heading, "\n".join(buffer).strip()))

    chunks: list[DocumentChunk] = []
    for heading, body in sections:
        text_block = f"# {heading}\n{body}".strip()
        if not text_block:
            continue
        start = 0
        while start < len(text_block):
            piece = text_block[start : start + max_chars]
            chunks.append(
                DocumentChunk(text=piece, source_file=relative_path, heading=heading),
            )
            if start + max_chars >= len(text_block):
                break
            start += max_chars - 120
    return chunks