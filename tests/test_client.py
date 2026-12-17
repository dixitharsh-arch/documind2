import httpx
import pytest

from frontend.api_client import ApiError, DocuMindClient

TEXT = b"Copyright lasts for the life of the author plus 60 years."


def test_register_upload_ask_and_delete(env):
    client = DocuMindClient(env.client)
    assert client.register("a@example.com", "correct-horse") == client.token

    client.upload("notes.txt", TEXT)
    assert [d["name"] for d in client.documents()] == ["notes.txt"]

    result = client.ask("How long does copyright last?", [])
    assert result["answer"] == "A fake answer."
    assert result["sources"][0]["file"] == "notes.txt"

    client.delete(client.documents()[0]["id"])
    assert client.documents() == []


def test_a_wrong_password_gives_a_readable_message(env):
    DocuMindClient(env.client).register("a@example.com", "correct-horse")

    with pytest.raises(ApiError) as problem:
        DocuMindClient(env.client).login("a@example.com", "wrong-password")

    assert problem.value.message == "Wrong email or password."
    assert problem.value.status == 401


def test_validation_problems_are_readable(env):
    with pytest.raises(ApiError) as problem:
        DocuMindClient(env.client).register("a@example.com", "short")

    assert "password" in problem.value.message
    assert "characters" in problem.value.message


def test_calls_without_a_login_fail_with_401(env):
    with pytest.raises(ApiError) as problem:
        DocuMindClient(env.client).documents()

    assert problem.value.status == 401


def test_an_unreachable_server_gives_a_clear_message():
    def refuse(request):
        raise httpx.ConnectError("refused")

    http = httpx.Client(transport=httpx.MockTransport(refuse), base_url="http://nowhere")

    with pytest.raises(ApiError) as problem:
        DocuMindClient(http).documents()

    assert "Is it running" in problem.value.message


def test_a_locked_account_gives_a_readable_message(env):
    DocuMindClient(env.client).register("a@example.com", "correct-horse")

    for _ in range(5):
        with pytest.raises(ApiError):
            DocuMindClient(env.client).login("a@example.com", "wrong-password")

    with pytest.raises(ApiError) as problem:
        DocuMindClient(env.client).login("a@example.com", "correct-horse")

    assert problem.value.status == 429
    assert "Too many attempts" in problem.value.message