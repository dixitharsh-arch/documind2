from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.generation.answer import answer, rewrite
from app.generation.llm import get_llm
from app.ingestion.loader import LOADERS
from app.services.library import Library

MAX_UPLOAD_BYTES = 20 * 1024 * 1024

app = FastAPI(title="DocuMind API", version="2.0")
library = Library()


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    earlier_questions: list[str] = Field(default_factory=list, max_length=10)


class Source(BaseModel):
    file: str
    page: int | None
    text: str


class AskResponse(BaseModel):
    answer: str
    searched_for: str
    sources: list[Source]


@app.get("/health")
def health():
    return {"status": "ok", "documents": len(library.documents)}


@app.post("/documents", status_code=201)
async def upload_document(file: UploadFile = File(...)):
    name = Path(file.filename or "").name  # drops any folder part of the name
    if Path(name).suffix.lower() not in LOADERS:
        raise HTTPException(415, f"Unsupported type. Use: {', '.join(LOADERS)}")

    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File is larger than 20 MB.")

    try:
        document_id, is_new = library.add(name, data)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return {"id": document_id, "name": name, "duplicate": not is_new}


@app.get("/documents")
def list_documents():
    return [
        {"id": document_id, "name": doc["name"], "chunks": len(doc["chunks"])}
        for document_id, doc in library.documents.items()
    ]


@app.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: str):
    if not library.remove(document_id):
        raise HTTPException(404, "No such document.")


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest, llm=Depends(get_llm)):
    if not library.documents:
        raise HTTPException(409, "Upload a document first.")
    try:
        standalone = rewrite(llm, request.earlier_questions, request.question)
        passages = library.search(standalone)
        reply = answer(llm, standalone, passages)
    except Exception as error:
        raise HTTPException(502, f"The language model failed: {error}")

    return AskResponse(
        answer=reply,
        searched_for=standalone,
        sources=[Source(file=p["source"], page=p["page"], text=p["text"][:400]) for p in passages],
    )