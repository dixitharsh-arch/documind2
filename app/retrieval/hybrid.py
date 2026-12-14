import re
import sys

from qdrant_client import QdrantClient
from rank_bm25 import BM25Okapi

from app.ingestion.pipeline import ingest
from app.retrieval.dense import build_index, search


def tokenize(text):
    """Lowercase words without common ones; keeps codes like 3(d) together."""
    stop = {"a", "an", "the", "is", "are", "of", "to", "in", "do", "does", "how", "what", "why", "i", "we", "for"}
    words = re.findall(r"\w+(?:\(\w+\))?", text.lower())
    return [w for w in words if w not in stop]


def keyword_search(bm25, question, k):
    """Return positions of the best keyword matches."""
    scores = bm25.get_scores(tokenize(question))
    ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    return [i for i in ranked[:k] if scores[i] > 0]


def fuse(rankings, k=60):
    """Reciprocal Rank Fusion: reward items ranked high in any list."""
    totals = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            totals[item] = totals.get(item, 0) + 1 / (k + rank)
    return sorted(totals, key=totals.get, reverse=True)


if __name__ == "__main__":
    chunks = ingest(sys.argv[1])
    store = QdrantClient(":memory:")
    build_index(store, chunks)
    bm25 = BM25Okapi([tokenize(chunk["text"]) for chunk in chunks])

    while question := input("\nQuestion (Enter to quit): ").strip():
        dense = [hit.id for hit in search(store, question, k=10)]
        keyword = keyword_search(bm25, question, k=10)
        results = {"dense": dense, "bm25": keyword, "hybrid": fuse([dense, keyword])}

        for name, ids in results.items():
            print(f"{name:7} pages:", [chunks[i]["page"] for i in ids[:3]])