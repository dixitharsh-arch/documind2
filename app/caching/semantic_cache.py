import re
import time

from app.embeddings.embedder import cosine_similarity, embed


def normalise(question):
    return " ".join(question.lower().split()).rstrip("?. ")


def guard(question):
    """Details that change the answer even when the wording looks alike."""
    text = normalise(question)
    numbers = sorted(re.findall(r"\d+", text))
    negated = bool(re.search(r"\b(not|no|never|without)\b|n't", text))
    return numbers, negated


class SemanticCache:
    def __init__(self, threshold=0.95, ttl=3600):
        self.threshold = threshold  # higher = stricter
        self.ttl = ttl              # seconds before an entry expires
        self.entries = []
        self.hits = 0
        self.lookups = 0

    def get(self, question, scope):
        """Return (value, kind) for a safe match, otherwise None."""
        self.lookups += 1
        now = time.time()
        self.entries = [e for e in self.entries if now - e["time"] < self.ttl]
        same_scope = [e for e in self.entries if e["scope"] == scope]

        for entry in same_scope:
            if entry["question"] == normalise(question):
                self.hits += 1
                return entry["value"], "exact"

        if same_scope:
            vector = embed([question])[0]
            best = max(same_scope, key=lambda e: cosine_similarity(vector, e["vector"]))
            score = cosine_similarity(vector, best["vector"])
            if score >= self.threshold and guard(question) == best["guard"]:
                self.hits += 1
                return best["value"], f"semantic {score:.2f}"

        return None

    def put(self, question, scope, value):
        self.entries.append({
            "question": normalise(question),
            "guard": guard(question),
            "vector": embed([question])[0],
            "scope": scope,
            "value": value,
            "time": time.time(),
        })