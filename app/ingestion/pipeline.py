import hashlib
import sys
from pathlib import Path

from app.ingestion.chunker import STRATEGIES
from app.ingestion.loader import load_document


def file_hash(path):
    """A fingerprint of the file's contents."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ingest(path, strategy="recursive"):
    document_id = file_hash(path)
    split = STRATEGIES[strategy]
    chunks = []

    for unit in load_document(path):
        for text in split(unit["text"]):
            chunks.append({
                "text": text,
                "source": unit["source"],
                "page": unit["page"],
                "document_id": document_id,
                "chunk_index": len(chunks),
            })

    return chunks


if __name__ == "__main__":
    for name in STRATEGIES:
        chunks = ingest(sys.argv[1], name)
        print(f"\n{name}: {len(chunks)} chunks")
        if chunks:
            print(repr(chunks[0]["text"][-80:]))