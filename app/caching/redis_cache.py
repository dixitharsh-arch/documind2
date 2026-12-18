import hashlib
import json
import os

import redis

from app.caching.semantic_cache import guard, normalise
from app.embeddings.embedder import cosine_similarity, embed

PREFIX = "documind"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class RedisCache:
    def __init__(self, client=None, threshold=0.95, ttl=3600):
        self.client = client or redis.Redis(host=os.getenv("REDIS_HOST", "localhost"), decode_responses=True)
        self.threshold = threshold
        self.ttl = ttl

    def get(self, question, scope):
        """Return (value, kind) for a safe match, otherwise None."""
        try:
            found = self._find(question, scope)
            self.client.incr(f"{PREFIX}:stats:lookups")
            if found:
                self.client.incr(f"{PREFIX}:stats:hits")
            return found
        except redis.RedisError:
            return None  # a broken cache must never break the app

    def put(self, question, scope, value):
        entry = {
            "guard": guard(question),
            "vector": embed([question])[0],
            "value": value,
        }
        try:
            # ex= tells Redis to delete the entry after ttl seconds
            self.client.set(self._key(question, scope), json.dumps(entry), ex=self.ttl)
        except redis.RedisError:
            pass

    @property
    def hits(self):
        return self._count("hits")

    @property
    def lookups(self):
        return self._count("lookups")

    def _key(self, question, scope):
        return f"{PREFIX}:cache:{digest(repr(scope))}:{digest(normalise(question))}"

    def _find(self, question, scope):
        exact = self.client.get(self._key(question, scope))
        if exact:
            return json.loads(exact)["value"], "exact"

        keys = list(self.client.scan_iter(f"{PREFIX}:cache:{digest(repr(scope))}:*"))
        if not keys:
            return None

        entries = [json.loads(raw) for raw in self.client.mget(keys) if raw]
        if not entries:
            return None

        vector = embed([question])[0]
        best = max(entries, key=lambda e: cosine_similarity(vector, e["vector"]))
        score = cosine_similarity(vector, best["vector"])
        numbers, negated = guard(question)
        if score >= self.threshold and [numbers, negated] == best["guard"]:
            return best["value"], f"semantic {score:.2f}"
        return None

    def _count(self, name):
        try:
            return int(self.client.get(f"{PREFIX}:stats:{name}") or 0)
        except redis.RedisError:
            return 0