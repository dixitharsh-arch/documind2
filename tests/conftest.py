import os

# Never send traces from tests, even if .env turns tracing on.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from types import SimpleNamespace

import fakeredis
import pytest
from fastapi.testclient import TestClient

from app import main as main_module
from app.auth.users import UserStore
from app.caching.redis_cache import RedisCache
from app.generation.llm import get_llm
from app.main import app, get_cache, get_users, libraries


class Env:
    """A fake model, in-memory users and cache, and a temporary data folder.

    Nothing real is touched, so the tests are free and safe to run anywhere.
    """

    def __init__(self):
        self.model_calls = []
        self.store = UserStore(":memory:")
        self.redis = fakeredis.FakeServer()
        self.cache = RedisCache(client=fakeredis.FakeRedis(server=self.redis, decode_responses=True))
        self.client = TestClient(app)

    def fake_llm(self):
        def create(**kwargs):
            self.model_calls.append(kwargs)
            is_rewrite = kwargs["messages"][0]["content"].startswith("Decide whether")
            text = "SAME" if is_rewrite else "A fake answer."  # a real rewriter keeps complete questions
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    environment = Env()
    libraries.clear()
    main_module.login_limiter.clear()
    main_module.register_limiter.clear()
    monkeypatch.setattr(main_module, "DATA_DIR", tmp_path)
    app.dependency_overrides[get_llm] = environment.fake_llm
    app.dependency_overrides[get_users] = lambda: environment.store
    app.dependency_overrides[get_cache] = lambda: environment.cache
    yield environment
    libraries.clear()
    app.dependency_overrides.clear()