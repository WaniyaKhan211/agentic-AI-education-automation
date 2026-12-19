"""PDF and text document loader with cleaning and overlapping chunking."""

from dataclasses import dataclass
from pathlib import Path
import re
from pypdf import PdfReader


SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}


@dataclass(frozen=True)
class DocumentChunk:
    """A cleaned text chunk with source metadata."""

    source_name: str
    topic: str
    chunk_index: int
    content: str
    metadata: dict


def clean_text(raw_text: str) -> str:
    """Normalize whitespace and strip empty lines."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text_from_file(file_path: str | Path) -> str:
    """Extract raw text from a .pdf, .txt, or .md file."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Document not found: {path}")

    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext}'. Supported types: {sorted(SUPPORTED_EXTENSIONS)}"
        )

    if ext == ".pdf":
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n\n".join(pages)
    else:
        text = path.read_text(encoding="utf-8", errors="replace")

    cleaned = clean_text(text)
    if not cleaned:
        raise ValueError(f"No readable text found in document: {path.name}")
    return cleaned


def chunk_text(
    text: str,
    source_name: str,
    topic: str = "general",
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> list[DocumentChunk]:
    """Split text into overlapping character chunks while preserving metadata."""
    if chunk_size <= chunk_overlap:
        raise ValueError("chunk_size must be greater than chunk_overlap.")

    cleaned = clean_text(text)
    if not cleaned:
        return []

    chunks: list[DocumentChunk] = []
    start = 0
    index = 0
    step = chunk_size - chunk_overlap

    while start < len(cleaned):
        end = start + chunk_size
        slice_text = cleaned[start:end].strip()
        if slice_text:
            chunks.append(
                DocumentChunk(
                    source_name=source_name,
                    topic=topic,
                    chunk_index=index,
                    content=slice_text,
                    metadata={
                        "source_name": source_name,
                        "topic": topic,
                        "chunk_index": index,
                        "char_start": start,
                        "char_end": min(end, len(cleaned)),
                    },
                )
            )
            index += 1
        start += step

    return chunks


def load_and_chunk_document(
    file_path: str | Path,
    topic: str = "general",
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> list[DocumentChunk]:
    """Load a PDF/text file, clean its text, and return overlapping DocumentChunks."""
    path = Path(file_path)
    text = extract_text_from_file(path)
    return chunk_text(
        text=text,
        source_name=path.name,
        topic=topic,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
