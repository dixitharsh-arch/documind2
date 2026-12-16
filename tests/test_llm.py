from types import SimpleNamespace

from app.generation import llm as llm_module


def fake_client(seen):
    def create(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="hi"))])

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def test_openai_gets_a_token_cap_and_no_temperature(monkeypatch):
    monkeypatch.setattr(llm_module, "PROVIDER", "openai")
    seen = {}

    assert llm_module.complete(fake_client(seen), [{"role": "user", "content": "x"}]) == "hi"
    assert seen["max_completion_tokens"] == llm_module.MAX_OUTPUT_TOKENS
    assert "temperature" not in seen


def test_groq_gets_temperature_zero(monkeypatch):
    monkeypatch.setattr(llm_module, "PROVIDER", "groq")
    seen = {}

    llm_module.complete(fake_client(seen), [{"role": "user", "content": "x"}])
    assert seen["temperature"] == 0