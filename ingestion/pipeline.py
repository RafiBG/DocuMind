from pathlib import Path
from langchain_core.documents import Document
from ingestion.document_loader import load_document
from ingestion.text_splitter import split_documents


def ingest_document(
    file_path: str,
    chunk_size: int,
    chunk_overlap: int
) -> list[Document]:

    # Extract text from the document
    documents = load_document(file_path)

    # Split extracted text into chunks
    chunks = split_documents(
        documents,
        chunk_size,
        chunk_overlap
    )

    print(f"Processed: {Path(file_path).name}")
    print(f"Extracted pages: {len(documents)}")
    print(f"Generated chunks: {len(chunks)}")

    return chunks
