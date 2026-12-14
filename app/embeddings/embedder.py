import math

from sentence_transformers import SentenceTransformer

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
model = SentenceTransformer(MODEL)  # downloads once, then runs locally


def embed(texts):
    """Turn a list of strings into a list of vectors."""
    return model.encode(texts).tolist()


def cosine_similarity(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    length_a = math.sqrt(sum(x * x for x in a))
    length_b = math.sqrt(sum(y * y for y in b))
    return dot / (length_a * length_b)


if __name__ == "__main__":
    question, related, unrelated = embed([
        "How do I pick a research topic?",
        "Sources of a research problem",
        "How to cook rice",
    ])
    print("Numbers per vector:", len(question))
    print("Related:  ", round(cosine_similarity(question, related), 3))
    print("Unrelated:", round(cosine_similarity(question, unrelated), 3))