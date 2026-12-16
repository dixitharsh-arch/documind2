import hashlib
import tempfile
from pathlib import Path

from qdrant_client import QdrantClient
from rank_bm25 import BM25Okapi

from app.generation.answer import retrieve
from app.ingestion.pipeline import ingest
from app.retrieval.dense import build_index
from app.retrieval.hybrid import tokenize


class Library:
    """The documents a user has uploaded, and a search index over them."""

    def __init__(self):
        self.documents = {}  # document_id -> {"name": ..., "chunks": [...]}
        self.chunks, self.store, self.bm25 = [], None, None

    def add(self, name, data):
        """Index a file. Returns (document_id, is_new)."""
        document_id = hashlib.sha256(data).hexdigest()
        if document_id in self.documents:
            return document_id, False

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / name
            path.write_bytes(data)
            chunks = ingest(path)

        if not chunks:
            raise ValueError("No text could be read from this file.")

        self.documents[document_id] = {"name": name, "chunks": chunks}
        self._rebuild()
        return document_id, True

    def remove(self, document_id):
        if self.documents.pop(document_id, None) is None:
            return False
        self._rebuild()
        return True

    def search(self, question):
        if not self.chunks:
            return []
        return retrieve(question, self.chunks, self.store, self.bm25)

    def _rebuild(self):
        self.chunks = [c for doc in self.documents.values() for c in doc["chunks"]]
        if not self.chunks:
            self.store, self.bm25 = None, None
            return
        self.store = QdrantClient(":memory:")
        build_index(self.store, self.chunks)
        self.bm25 = BM25Okapi([tokenize(c["text"]) for c in self.chunks])