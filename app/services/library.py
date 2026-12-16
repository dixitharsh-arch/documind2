import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path

from qdrant_client import QdrantClient
from rank_bm25 import BM25Okapi

from app.generation.answer import retrieve
from app.ingestion.pipeline import ingest
from app.retrieval.dense import build_index
from app.retrieval.hybrid import tokenize


class Library:
    """One user's documents, kept on disk, with a search index over them.

    Each document is saved as <document_id>.json (its name and its chunks).
    The file name is the content hash, so a user's file name never touches the disk path.
    """

    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else None
        self.documents = {}  # document_id -> {"name": ..., "chunks": [...]}
        self.chunks, self.store, self.bm25 = [], None, None
        self._stale = False  # True when the index no longer matches the documents
        self._lock = threading.RLock()
        self._load()

    def add(self, name, data):
        """Index and save a file. Returns (document_id, is_new)."""
        document_id = hashlib.sha256(data).hexdigest()
        with self._lock:
            if document_id in self.documents:
                return document_id, False

            with tempfile.TemporaryDirectory() as scratch:
                path = Path(scratch) / name
                path.write_bytes(data)
                chunks = ingest(path)

            if not chunks:
                raise ValueError("No text could be read from this file.")

            self.documents[document_id] = {"name": name, "chunks": chunks}
            self._save(document_id)
            self._stale = True
            return document_id, True

    def remove(self, document_id):
        with self._lock:
            if self.documents.pop(document_id, None) is None:
                return False
            if self.folder:
                (self.folder / f"{document_id}.json").unlink(missing_ok=True)
            self._stale = True
            return True

    def search(self, question):
        with self._lock:
            if not self.documents:
                return []
            if self._stale or self.store is None:
                self._rebuild()
            return retrieve(question, self.chunks, self.store, self.bm25)

    def _rebuild(self):
        self.chunks = [c for doc in self.documents.values() for c in doc["chunks"]]
        self.store = QdrantClient(":memory:")
        build_index(self.store, self.chunks)
        self.bm25 = BM25Okapi([tokenize(c["text"]) for c in self.chunks])
        self._stale = False

    def _save(self, document_id):
        if not self.folder:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        target = self.folder / f"{document_id}.json"
        temporary = target.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(self.documents[document_id]), encoding="utf-8")
        os.replace(temporary, target)  # a crash never leaves a half-written file

    def _load(self):
        """Read saved documents. The index is built later, on the first search."""
        if not self.folder or not self.folder.is_dir():
            return
        for path in sorted(self.folder.glob("*.json")):
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(saved["name"], str) and saved["chunks"]:
                    self.documents[path.stem] = {"name": saved["name"], "chunks": saved["chunks"]}
            except (OSError, ValueError, KeyError, TypeError):
                continue  # skip a damaged file instead of failing for everyone
        self._stale = bool(self.documents)