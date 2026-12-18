import os
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.auth.limits import RateLimiter
from app.auth.security import create_token, hash_password, read_token, verify_password
from app.auth.users import UserStore
from app.caching.redis_cache import RedisCache
from app.generation.answer import SYSTEM_PROMPT, answer, rewrite
from app.generation.llm import MODEL, get_llm
from app.ingestion.loader import LOADERS
from app.services.library import Library
from app.tracing import span

MAX_UPLOAD_BYTES = 20 * 1024 * 1024

app = FastAPI(title="DocuMind API", version="2.0")
DATA_DIR = Path(os.getenv("DOCUMIND_DATA", "data"))
libraries = {}  # user id -> that user's own Library
libraries_lock = threading.Lock()
bearer = HTTPBearer(auto_error=False)
login_limiter = RateLimiter(limit=5, window=15 * 60)  # wrong passwords per account
register_limiter = RateLimiter(limit=10, window=60 * 60)  # new accounts per IP address
_users = None
_cache = None
NO_SUCH_USER = hash_password("not-a-real-password")  # keeps login timing similar


def get_users():
    global _users
    if _users is None:
        _users = UserStore(os.getenv("DATABASE_URL") or os.getenv("DOCUMIND_DB", "data/users.db"))
    return _users


def get_cache():
    global _cache
    if _cache is None:
        _cache = RedisCache()  # connects lazily, and a missing Redis only disables caching
    return _cache


def too_many_attempts(wait):
    minutes = -(-wait // 60)  # round up
    unit = "minute" if minutes == 1 else "minutes"
    return HTTPException(429, f"Too many attempts. Try again in {minutes} {unit}.", headers={"Retry-After": str(wait)})


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    user_id = read_token(credentials.credentials) if credentials else None
    if user_id is None:
        raise HTTPException(401, "Log in first.", headers={"WWW-Authenticate": "Bearer"})
    return user_id


def get_library(user_id: int = Depends(current_user)):
    with libraries_lock:
        if user_id not in libraries:
            libraries[user_id] = Library(DATA_DIR / "users" / str(user_id))
        return libraries[user_id]


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=8, max_length=128)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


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
    source: str  # "new answer", "exact" or "semantic 0.96"
    sources: list[Source]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/register", status_code=201, response_model=Token)
def register(request: Request, credentials: Credentials, users: UserStore = Depends(get_users)):
    address = request.client.host if request.client else "unknown"
    wait = register_limiter.retry_after(address)
    if wait:
        raise too_many_attempts(wait)
    register_limiter.record(address)

    user_id = users.create(credentials.email, hash_password(credentials.password))
    if user_id is None:
        raise HTTPException(409, "That email is already registered.")
    return Token(access_token=create_token(user_id))


@app.post("/auth/login", response_model=Token)
def login(credentials: Credentials, users: UserStore = Depends(get_users)):
    key = credentials.email.strip().lower()
    wait = login_limiter.retry_after(key)
    if wait:
        raise too_many_attempts(wait)

    found = users.find(credentials.email)
    stored = found[1] if found else NO_SUCH_USER
    correct = verify_password(credentials.password, stored)
    if not found or not correct:
        login_limiter.record(key)  # unknown emails count too, so nothing is revealed
        raise HTTPException(401, "Wrong email or password.")
    login_limiter.reset(key)
    return Token(access_token=create_token(found[0]))


@app.post("/documents", status_code=201)
async def upload_document(file: UploadFile = File(...), library: Library = Depends(get_library)):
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
def list_documents(library: Library = Depends(get_library)):
    return [
        {"id": document_id, "name": doc["name"], "chunks": len(doc["chunks"])}
        for document_id, doc in library.documents.items()
    ]


@app.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: str, library: Library = Depends(get_library)):
    if not library.remove(document_id):
        raise HTTPException(404, "No such document.")


@app.post("/ask", response_model=AskResponse)
def ask(
    request: AskRequest,
    llm=Depends(get_llm),
    library: Library = Depends(get_library),
    cache: RedisCache = Depends(get_cache),
    user_id: int = Depends(current_user),
):
    if not library.documents:
        raise HTTPException(409, "Upload a document first.")
    try:
        with span("ask", question=request.question) as run:
            standalone = rewrite(llm, request.earlier_questions, request.question)
            # Answers are reused only for the same user, documents, model and prompt.
            scope = (user_id, sorted(library.documents), MODEL, SYSTEM_PROMPT)
            found = cache.get(standalone, scope)
            if found:
                (reply, passages), source = found
            else:
                passages = library.search(standalone)
                reply = answer(llm, standalone, passages)
                cache.put(standalone, scope, (reply, passages))
                source = "new answer"
            if run:
                run.add_outputs({"source": source, "answer": reply})
    except Exception as error:
        raise HTTPException(502, f"The language model failed: {error}")

    return AskResponse(
        answer=reply,
        searched_for=standalone,
        source=source,
        sources=[Source(file=p["source"], page=p["page"], text=p["text"][:400]) for p in passages],
    )