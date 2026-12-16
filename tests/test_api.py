from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.generation.llm import get_llm
from app.main import app, library

client = TestClient(app)


def fake_llm():
    def create(**kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="A fake answer."))])

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def setup_function():
    library.documents.clear()
    library._rebuild()
    app.dependency_overrides[get_llm] = fake_llm


def upload(name="notes.txt", content=b"Copyright lasts for the life of the author plus 60 years."):
    return client.post("/documents", files={"file": (name, content)})


def test_upload_list_and_delete():
    response = upload()
    assert response.status_code == 201

    assert [d["name"] for d in client.get("/documents").json()] == ["notes.txt"]
    assert client.delete(f"/documents/{response.json()['id']}").status_code == 204
    assert client.get("/documents").json() == []


def test_duplicate_upload_is_not_indexed_twice():
    upload()
    assert upload().json()["duplicate"] is True
    assert len(client.get("/documents").json()) == 1


def test_rejects_unsupported_file_type():
    assert upload(name="virus.exe").status_code == 415


def test_folder_part_of_filename_is_dropped():
    assert upload(name="../../etc/notes.txt").json()["name"] == "notes.txt"


def test_ask_returns_answer_with_sources():
    upload()
    response = client.post("/ask", json={"question": "How long does copyright last?"})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "A fake answer."
    assert body["sources"][0]["file"] == "notes.txt"


def test_ask_without_documents_is_a_clear_error():
    assert client.post("/ask", json={"question": "Anything?"}).status_code == 409


def test_empty_question_is_rejected():
    upload()
    assert client.post("/ask", json={"question": ""}).status_code == 422