from pathlib import Path
from langchain_core.documents import Document
from ingestion.pdf_loader import load_pdf
import docx # python-docx

def load_docx(file_path: str) -> list[Document]:

    document = docx.Document(file_path)
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    # tables are not part of document.paragraphs
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))

    return _single_document(parts, file_path)


def load_text(file_path: str) -> list[Document]:
    text = Path(file_path).read_text(encoding="utf-8", errors="replace")
    return _single_document([text], file_path)


def _single_document(parts: list[str], file_path: str) -> list[Document]:
    text = "\n".join(parts).strip()

    if not text:
        raise ValueError("No readable text found in the document.")

    # shortcut: no page concept outside PDF, so page is always 1; add real sections if citations need them
    return [Document(
        page_content=text,
        metadata={"source": Path(file_path).name, "page": 1}
    )]


LOADERS = {
    ".pdf": load_pdf,
    ".docx": load_docx,
    ".txt": load_text,
    ".md": load_text,
}

SUPPORTED_EXTENSIONS = tuple(LOADERS)


def supported_files(directory) -> list[Path]:
    return [f for f in Path(directory).glob("*") if f.suffix.lower() in LOADERS]


def load_document(file_path: str) -> list[Document]:
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    loader = LOADERS.get(path.suffix.lower())

    if loader is None:
        raise ValueError(f"Unsupported file type: {path.suffix}")

    return loader(file_path)
