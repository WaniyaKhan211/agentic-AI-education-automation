"""Lecture document reader: PDF / text extraction, cleaning and overlapping chunking.

Reading strategy for PDFs:
1. Extract text page by page with pypdf and keep page markers, so the agents
   know where each section came from.
2. Repair common PDF artefacts (words split by hyphen + line break, lines
   broken in the middle of a sentence, repeated blank lines).
3. If a PDF has almost no extractable text (a scanned PDF or slides saved as
   images), fall back to Gemini, which reads the PDF pages directly (OCR).
"""

from dataclasses import dataclass
import io
from pathlib import Path
import re

from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB
MIN_CHARS_PER_PAGE = 40  # below this the PDF is treated as scanned


@dataclass(frozen=True)
class DocumentChunk:
    """A cleaned text chunk with source metadata."""

    source_name: str
    topic: str
    chunk_index: int
    content: str
    metadata: dict


@dataclass(frozen=True)
class ExtractedDocument:
    """Full text of an uploaded document."""

    text: str
    page_count: int
    method: str  # "text", "pdf_text" or "pdf_ocr"


def clean_text(raw_text: str) -> str:
    """Normalize whitespace and strip empty lines."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _repair_pdf_page(text: str) -> str:
    """Undo line-wrapping artefacts that pypdf leaves in extracted page text."""
    text = clean_text(text)
    # "algo-\nrithm" -> "algorithm"
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    # Join a line to the next when the sentence clearly continues (no
    # terminal punctuation, next line starts lowercase). Keeps bullet lists intact.
    text = re.sub(r"([^\n.:;!?])\n(?=[a-z(])", r"\1 ", text)
    return text


def _ocr_pdf_with_gemini(data: bytes) -> str:
    """Ask Gemini to transcribe a scanned PDF. Returns '' if unavailable."""
    from backend.config import config

    if not config.gemini_api_key:
        return ""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=config.gemini_api_key)
    response = client.models.generate_content(
        model=config.gemini_model,
        contents=[
            types.Part.from_bytes(data=data, mime_type="application/pdf"),
            "Transcribe all readable text of this lecture document in reading order. "
            "Start each page with a line '[Page N]'. Describe diagrams in one short line "
            "in square brackets. Output only the transcription.",
        ],
    )
    return clean_text(response.text or "")


def extract_document(data: bytes, filename: str) -> ExtractedDocument:
    """Extract the full text of an uploaded .pdf, .txt or .md file."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'. Supported types: {sorted(SUPPORTED_EXTENSIONS)}")
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("File is larger than 20 MB.")

    if ext != ".pdf":
        text = clean_text(data.decode("utf-8", errors="replace"))
        if not text:
            raise ValueError(f"No readable text found in {filename}.")
        return ExtractedDocument(text=text, page_count=1, method="text")

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise ValueError(f"Could not open PDF {filename}: {exc}") from exc
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ValueError(f"{filename} is password protected.") from exc

    pages: list[str] = []
    for number, page in enumerate(reader.pages, start=1):
        page_text = _repair_pdf_page(page.extract_text() or "")
        if page_text:
            pages.append(f"[Page {number}]\n{page_text}")
    page_count = len(reader.pages)
    text = "\n\n".join(pages)

    if len(text) < MIN_CHARS_PER_PAGE * max(page_count, 1):
        ocr_text = _ocr_pdf_with_gemini(data)
        if len(ocr_text) > len(text):
            return ExtractedDocument(text=ocr_text, page_count=page_count, method="pdf_ocr")

    if not text:
        raise ValueError(f"No readable text found in {filename}. Is it a scanned PDF?")
    return ExtractedDocument(text=text, page_count=page_count, method="pdf_text")


def extract_text_from_file(file_path: str | Path) -> str:
    """Extract the cleaned text of a .pdf, .txt or .md file on disk."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Document not found: {path}")
    return extract_document(path.read_bytes(), path.name).text


def chunk_text(
    text: str,
    source_name: str,
    topic: str = "general",
    chunk_size: int = 1200,
    chunk_overlap: int = 150,
) -> list[DocumentChunk]:
    """Split text into overlapping chunks, preferring paragraph / sentence boundaries."""
    if chunk_size <= chunk_overlap:
        raise ValueError("chunk_size must be greater than chunk_overlap.")

    cleaned = clean_text(text)
    if not cleaned:
        return []

    chunks: list[DocumentChunk] = []
    start = 0
    index = 0
    while start < len(cleaned):
        end = min(start + chunk_size, len(cleaned))
        if end < len(cleaned):
            # Prefer to cut at a paragraph, then a sentence end, in the last 30 % of the window.
            window_floor = start + int(chunk_size * 0.7)
            for sep in ("\n\n", ". ", "\n"):
                cut = cleaned.rfind(sep, window_floor, end)
                if cut != -1:
                    end = cut + len(sep)
                    break
        slice_text = cleaned[start:end].strip()
        if slice_text:
            page_match = re.findall(r"\[Page (\d+)\]", cleaned[: end])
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
                        "char_end": end,
                        "page": int(page_match[-1]) if page_match else None,
                    },
                )
            )
            index += 1
        if end >= len(cleaned):
            break
        start = max(end - chunk_overlap, start + 1)

    return chunks


def load_and_chunk_document(
    file_path: str | Path,
    topic: str = "general",
    chunk_size: int = 1200,
    chunk_overlap: int = 150,
) -> list[DocumentChunk]:
    """Load a PDF/text file, clean its text, and return overlapping DocumentChunks."""
    path = Path(file_path)
    return chunk_text(
        text=extract_text_from_file(path),
        source_name=path.name,
        topic=topic,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
