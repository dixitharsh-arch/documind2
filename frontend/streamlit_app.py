import hashlib
import tempfile
import time
from pathlib import Path

import streamlit as st

from qdrant_client import QdrantClient
from rank_bm25 import BM25Okapi

from app.caching.redis_cache import RedisCache
from app.generation.answer import SYSTEM_PROMPT, answer, retrieve, rewrite
from app.generation.llm import MODEL, get_llm
from app.ingestion.pipeline import ingest
from app.retrieval.dense import build_index
from app.retrieval.hybrid import tokenize


def file_hash(uploaded):
    return hashlib.sha256(uploaded.getvalue()).hexdigest()


def index_files(files):
    """Build one private search index over all the uploaded files."""
    chunks = []
    for uploaded in files:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / Path(uploaded.name).name
            path.write_bytes(uploaded.getvalue())
            chunks += ingest(path)

    if not chunks:
        return None

    store = QdrantClient(":memory:")
    build_index(store, chunks)
    bm25 = BM25Okapi([tokenize(c["text"]) for c in chunks])
    return chunks, store, bm25


def show_sources(passages):
    """Let the user read exactly what the answer was based on."""
    with st.expander(f"Sources ({len(passages)} passages searched)"):
        for p in passages:
            page = f" · page {p['page']}" if p["page"] else ""
            st.markdown(f"**{p['source']}{page}**")
            st.text(p["text"][:400])


st.set_page_config(page_title="DocuMind", page_icon="📄", layout="centered")

with st.sidebar:
    st.title("📄 DocuMind")
    st.caption("Ask your documents. Get cited answers.")
    uploads = st.file_uploader(
        "Upload documents",
        type=["pdf", "docx", "txt", "csv"],
        accept_multiple_files=True,
    )

if not uploads:
    st.title("Chat with your documents")
    st.write("Upload one or more files in the sidebar to begin.")
    one, two, three = st.columns(3)
    one.info("**Hybrid search**\n\nMeaning and keywords")
    two.info("**Reranking**\n\nBest passages first")
    three.info("**Citations**\n\nPage numbers to check")
    st.stop()

# Identical files share a hash, so duplicates are indexed only once.
files = {}
for f in uploads:
    files.setdefault(file_hash(f), f)  # keep the first copy
collection_id = "-".join(sorted(files))

# A changed set of files gets a new index, chat and cache.
if st.session_state.get("collection_id") != collection_id:
    with st.spinner("Reading your documents..."):
        st.session_state.index = index_files(files.values())
    st.session_state.collection_id = collection_id
    st.session_state.messages = []
    st.session_state.questions = []
    st.session_state.cache = RedisCache()

if st.session_state.index is None:
    st.error("No text found. A scanned PDF needs OCR, which we haven't built yet.")
    st.stop()

chunks, store, bm25 = st.session_state.index

with st.sidebar:
    st.success("Ready")
    if len(files) < len(uploads):
        st.warning("Skipped a duplicate file.")
    left, right = st.columns(2)
    left.metric("Files", len(files))
    right.metric("Chunks", len(chunks))
    st.caption(f"Model: {MODEL}")
    if st.button("Clear chat", width="stretch"):
        st.session_state.messages = []
        st.session_state.questions = []
        st.rerun()

st.subheader(", ".join(f.name for f in files.values()))

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["text"])
        if message.get("sources"):
            show_sources(message["sources"])

if not st.session_state.messages:
    st.caption("Try: “Summarise the main topics” or ask about a specific term.")

if question := st.chat_input("Ask about your documents"):
    st.chat_message("user").markdown(question)

    with st.chat_message("assistant"):
        started = time.perf_counter()
        cache = st.session_state.cache
        scope = (collection_id, sorted(f.name for f in files.values()), MODEL, SYSTEM_PROMPT)  # answers are reused only within this
        try:
            with st.spinner("Searching your documents..."):
                llm = get_llm()
                standalone = rewrite(llm, st.session_state.questions, question)
                found = cache.get(standalone, scope)
                if found:
                    (reply, passages), source = found
                else:
                    passages = retrieve(standalone, chunks, store, bm25)
                    reply = answer(llm, standalone, passages)
                    cache.put(standalone, scope, (reply, passages))
                    source = "new answer"
        except Exception as error:
            st.error(f"Something went wrong: {error}")
            st.stop()

        st.markdown(reply)
        show_sources(passages)
        seconds = time.perf_counter() - started
        st.caption(f"{source} · {seconds:.2f}s · cache hits {cache.hits}/{cache.lookups} · searched: {standalone}")

    st.session_state.questions.append(standalone)
    st.session_state.messages += [
        {"role": "user", "text": question},
        {"role": "assistant", "text": reply, "sources": passages},
    ]