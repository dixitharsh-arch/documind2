from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import main as main_module
from app.auth.users import UserStore
from app.generation.llm import get_llm
from app.main import app, get_users, libraries

client = TestClient(app)
store = None


def fake_llm():
    def create(**kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="A fake answer."))])

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


@pytest.fixture(autouse=True)
def fresh_state(tmp_path, monkeypatch):
    global store
    store = UserStore(":memory:")
    libraries.clear()
    monkeypatch.setattr(main_module, "DATA_DIR", tmp_path)  # tests never touch real data
    app.dependency_overrides[get_llm] = fake_llm
    app.dependency_overrides[get_users] = lambda: store
    yield
    libraries.clear()


def register(email="a@example.com", password="correct-horse"):
    response = client.post("/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def upload(headers, name="notes.txt", content=b"Copyright lasts for the life of the author plus 60 years."):
    return client.post("/documents", files={"file": (name, content)}, headers=headers)


def test_upload_list_and_delete():
    me = register()
    response = upload(me)
    assert response.status_code == 201

    assert [d["name"] for d in client.get("/documents", headers=me).json()] == ["notes.txt"]
    assert client.delete(f"/documents/{response.json()['id']}", headers=me).status_code == 204
    assert client.get("/documents", headers=me).json() == []


def test_duplicate_upload_is_not_indexed_twice():
    me = register()
    upload(me)
    assert upload(me).json()["duplicate"] is True
    assert len(client.get("/documents", headers=me).json()) == 1


def test_rejects_unsupported_file_type():
    assert upload(register(), name="virus.exe").status_code == 415


def test_folder_part_of_filename_is_dropped():
    assert upload(register(), name="../../etc/notes.txt").json()["name"] == "notes.txt"


def test_ask_returns_answer_with_sources():
    me = register()
    upload(me)
    response = client.post("/ask", json={"question": "How long does copyright last?"}, headers=me)

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "A fake answer."
    assert body["sources"][0]["file"] == "notes.txt"


def test_ask_without_documents_is_a_clear_error():
    assert client.post("/ask", json={"question": "Anything?"}, headers=register()).status_code == 409


def test_empty_question_is_rejected():
    me = register()
    upload(me)
    assert client.post("/ask", json={"question": ""}, headers=me).status_code == 422


def test_endpoints_need_a_login():
    assert client.get("/documents").status_code == 401
    assert client.post("/ask", json={"question": "Hi"}).status_code == 401
    assert client.get("/documents", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_users_cannot_see_each_others_documents():
    alice, bob = register("alice@example.com"), register("bob@example.com")
    document_id = upload(alice).json()["id"]

    assert client.get("/documents", headers=bob).json() == []
    assert client.post("/ask", json={"question": "Anything?"}, headers=bob).status_code == 409
    assert client.delete(f"/documents/{document_id}", headers=bob).status_code == 404
    assert len(client.get("/documents", headers=alice).json()) == 1


def test_duplicate_email_is_rejected():
    register()
    response = client.post("/auth/register", json={"email": "A@Example.com", "password": "another-password"})
    assert response.status_code == 409


def test_login_checks_the_password():
    register()
    wrong = client.post("/auth/login", json={"email": "a@example.com", "password": "wrong-password"})
    unknown = client.post("/auth/login", json={"email": "nobody@example.com", "password": "correct-horse"})
    right = client.post("/auth/login", json={"email": "a@example.com", "password": "correct-horse"})

    assert wrong.status_code == unknown.status_code == 401
    assert right.status_code == 200
    headers = {"Authorization": f"Bearer {right.json()['access_token']}"}
    assert client.get("/documents", headers=headers).status_code == 200


def test_short_password_is_rejected():
    response = client.post("/auth/register", json={"email": "a@example.com", "password": "short"})
    assert response.status_code == 422


def test_password_is_never_stored_in_plain_text():
    register(password="correct-horse")
    assert "correct-horse" not in store.find("a@example.com")[1]


def test_documents_survive_a_server_restart():
    alice, bob = register("alice@example.com"), register("bob@example.com")
    upload(alice)

    libraries.clear()  # what a restart does to memory

    assert [d["name"] for d in client.get("/documents", headers=alice).json()] == ["notes.txt"]
    assert client.get("/documents", headers=bob).json() == []
    answer = client.post("/ask", json={"question": "How long does copyright last?"}, headers=alice)
    assert answer.status_code == 200
    assert answer.json()["sources"][0]["file"] == "notes.txt"


def test_deleted_documents_stay_deleted_after_a_restart():
    me = register()
    document_id = upload(me).json()["id"]
    client.delete(f"/documents/{document_id}", headers=me)

    libraries.clear()

    assert client.get("/documents", headers=me).json() == []