import redis

from app.caching.redis_cache import RedisCache


def test_the_redis_host_comes_from_the_environment(monkeypatch):
    seen = {}
    monkeypatch.setenv("REDIS_HOST", "cache-server")
    monkeypatch.setattr(redis, "Redis", lambda **kwargs: seen.update(kwargs))

    RedisCache()

    assert seen["host"] == "cache-server"


def test_the_redis_host_defaults_to_localhost(monkeypatch):
    seen = {}
    monkeypatch.delenv("REDIS_HOST", raising=False)
    monkeypatch.setattr(redis, "Redis", lambda **kwargs: seen.update(kwargs))

    RedisCache()

    assert seen["host"] == "localhost"