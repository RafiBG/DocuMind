from pathlib import Path
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from ingestion.document_loader import SUPPORTED_EXTENSIONS
from ingestion.pipeline import ingest_document

router = APIRouter()


@router.post("/upload")
async def upload_document(
    request: Request,
    file: UploadFile = File(...)
):
    config = request.app.state.config
    vector_store = request.app.state.vector_store

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Missing filename."
        )

    filename = Path(file.filename).name

    if not filename.lower().endswith(SUPPORTED_EXTENSIONS):
        raise HTTPException(
            status_code=400,
            detail=f"Supported file types: {', '.join(SUPPORTED_EXTENSIONS)}."
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Empty file."
        )

    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail="File exceeds the 20 MB limit."
        )

    file_path = Path(config.DOCUMENTS_DIRECTORY) / filename
    file_path.parent.mkdir(parents=True, exist_ok=True)

    file_path.write_bytes(content)

    try:
        chunks = ingest_document(
            str(file_path),
            config.CHUNK_SIZE,
            config.CHUNK_OVERLAP
        )

        stored_chunks = vector_store.add_documents(chunks)

        return {
            "filename": filename,
            "pages": len({
                chunk.metadata["page"]
                for chunk in chunks
            }),
            "chunks": stored_chunks,
            "status": "success"
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Document processing failed: {str(e)}"
        )


@router.get("/")
async def list_documents(request: Request):
    directory = Path(request.app.state.config.DOCUMENTS_DIRECTORY)

    files = sorted(
        (f for f in directory.glob("*") if f.suffix.lower() in SUPPORTED_EXTENSIONS),
        key=lambda f: f.name.lower()
    )

    return {"documents": [f.name for f in files]}
