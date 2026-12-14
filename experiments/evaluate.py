import csv
import sys

from qdrant_client import QdrantClient
from rank_bm25 import BM25Okapi

from app.ingestion.pipeline import ingest
from app.retrieval.dense import build_index, search
from app.retrieval.hybrid import fuse, keyword_search, tokenize
from app.retrieval.reranker import rerank

K = 3


def first_correct_rank(ids, chunks, pages):
    """Position (1, 2, 3...) of the first chunk from a correct page, else None."""
    for rank, i in enumerate(ids[:K], start=1):
        if chunks[i]["page"] in pages:
            return rank
    return None


def main(path):
    chunks = ingest(path)
    store = QdrantClient(":memory:")
    build_index(store, chunks)
    bm25 = BM25Okapi([tokenize(c["text"]) for c in chunks])

    with open("experiments/questions.csv", newline="", encoding="utf-8") as file:
        questions = list(csv.DictReader(file))

    ranks = {"dense": [], "bm25": [], "hybrid": [], "reranked": []}
    for row in questions:
        question = row["question"]
        pages = {int(p) for p in row["pages"].split(";")}

        dense = [hit.id for hit in search(store, question, k=10)]
        keyword = keyword_search(bm25, question, k=10)
        candidates = list(dict.fromkeys(dense + keyword))
        results = {
            "dense": dense,
            "bm25": keyword,
            "hybrid": fuse([dense, keyword]),
            "reranked": rerank(question, chunks, candidates, K),
        }

        for name, ids in results.items():
            rank = first_correct_rank(ids, chunks, pages)
            ranks[name].append(rank)
            if rank is None:
                print(f"missed by {name}: {question}")

    total = len(questions)
    print(f"\n{total} questions\n{'method':10}{'hit@1':>8}{'hit@3':>8}{'MRR@3':>8}")
    for name, found in ranks.items():
        hit1 = sum(r == 1 for r in found) / total
        hit3 = sum(r is not None for r in found) / total
        mrr = sum(1 / r for r in found if r) / total
        print(f"{name:10}{hit1:8.2f}{hit3:8.2f}{mrr:8.2f}")


if __name__ == "__main__":
    main(sys.argv[1])