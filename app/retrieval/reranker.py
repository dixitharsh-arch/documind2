import sys

from qdrant_client import QdrantClient
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder

from app.ingestion.pipeline import ingest
from app.retrieval.dense import build_index, search
from app.retrieval.hybrid import keyword_search, tokenize

model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")


def rerank(question, chunks, ids, top_n):
    """Score each (question, chunk) pair together and keep the best."""
    scores = model.predict([(question, chunks[i]["text"]) for i in ids])
    ranked = sorted(zip(ids, scores), key=lambda pair: pair[1], reverse=True)
    return [i for i, _ in ranked[:top_n]]


if __name__ == "__main__":
    chunks = ingest(sys.argv[1])
    store = QdrantClient(":memory:")
    build_index(store, chunks)
    bm25 = BM25Okapi([tokenize(chunk["text"]) for chunk in chunks])

    while question := input("\nQuestion (Enter to quit): ").strip():
        dense = [hit.id for hit in search(store, question, k=10)]
        keyword = keyword_search(bm25, question, k=10)
        candidates = list(dict.fromkeys(dense + keyword))  # merge, no repeats

        best = rerank(question, chunks, candidates, top_n=3)
        print("candidates:", len(candidates))
        print("reranked pages:", [chunks[i]["page"] for i in best])