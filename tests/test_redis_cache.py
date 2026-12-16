import fakeredis

from app.caching.redis_cache import RedisCache


def make_cache(server):
    client = fakeredis.FakeRedis(server=server, decode_responses=True)
    return RedisCache(client=client)


def test_answer_survives_a_restart():
    server = fakeredis.FakeServer()
    make_cache(server).put("What is a patent?", "file-a", "the answer")

    # a new cache object stands in for a restarted app
    assert make_cache(server).get("what is a patent", "file-a") == ("the answer", "exact")


def test_other_documents_never_share_answers():
    cache = make_cache(fakeredis.FakeServer())
    cache.put("What is a patent?", "file-a", "the answer")

    assert cache.get("What is a patent?", "file-b") is None


def test_app_keeps_working_when_redis_is_down():
    server = fakeredis.FakeServer()
    cache = make_cache(server)
    server.connected = False

    cache.put("What is a patent?", "file-a", "the answer")

    assert cache.get("What is a patent?", "file-a") is None