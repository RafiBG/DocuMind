
from langchain_core.documents import Document

from ingestion.text_splitter import split_documents


def test_split_documents():
    text = "Technical documentation example. " * 100

    documents = [
        Document(
            page_content=text,
            metadata={
                "source": "test.pdf",
                "page": 1
            }
        )
    ]

    chunks = split_documents(
        documents,
        chunk_size=200,
        chunk_overlap=30
    )

    assert len(chunks) > 1
    assert chunks[0].metadata["source"] == "test.pdf"
    assert chunks[0].metadata["page"] == 1
    assert chunks[0].metadata["chunk_id"] == 0
    assert all(chunk.page_content for chunk in chunks)


def test_load_text_and_unsupported(tmp_path):
    import pytest
    from ingestion.document_loader import load_document

    note = tmp_path / "note.md"
    note.write_text("# Title\nSome text", encoding="utf-8")
    docs = load_document(str(note))
    assert docs[0].metadata == {"source": "note.md", "page": 1}

    exe = tmp_path / "x.exe"
    exe.write_bytes(b"x")
    with pytest.raises(ValueError):
        load_document(str(exe))
