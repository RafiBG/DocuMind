import shutil
import tempfile
from pathlib import Path
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from ingestion.document_loader import SUPPORTED_EXTENSIONS, supported_files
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

    documents_directory = Path(config.DOCUMENTS_DIRECTORY)
    documents_directory.mkdir(parents=True, exist_ok=True)

    # The file is kept only if it can be indexed, so a failed upload leaves
    # nothing in the list and does not replace an older good copy.
    with tempfile.TemporaryDirectory() as staging:
        staged_path = Path(staging) / filename
        staged_path.write_bytes(content)

        try:
            chunks = ingest_document(
                str(staged_path),
                config.CHUNK_SIZE,
                config.CHUNK_OVERLAP
            )

            stored_chunks = vector_store.add_documents(chunks)
            shutil.move(staged_path, documents_directory / filename)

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
def list_documents(request: Request):
    files = supported_files(request.app.state.config.DOCUMENTS_DIRECTORY)

    return {"documents": sorted((f.name for f in files), key=str.lower)}
