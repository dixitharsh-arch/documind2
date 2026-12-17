from fastapi.testclient import TestClient

from app.main import app, libraries

client = TestClient(app)


def register(email="a@example.com", password="correct-horse"):
    response = client.post("/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def upload(headers, name="notes.txt", content=b"Copyright lasts for the life of the author plus 60 years."):
    return client.post("/documents", files={"file": (name, content)}, headers=headers)


def ask(headers, question="How long does copyright last?"):
    return client.post("/ask", json={"question": question}, headers=headers)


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
    response = ask(me)

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "A fake answer."
    assert body["source"] == "new answer"
    assert body["sources"][0]["file"] == "notes.txt"


def test_ask_without_documents_is_a_clear_error():
    assert ask(register()).status_code == 409


def test_empty_question_is_rejected():
    me = register()
    upload(me)
    assert ask(me, question="").status_code == 422


def test_endpoints_need_a_login():
    assert client.get("/documents").status_code == 401
    assert client.post("/ask", json={"question": "Hi"}).status_code == 401
    assert client.get("/documents", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_users_cannot_see_each_others_documents():
    alice, bob = register("alice@example.com"), register("bob@example.com")
    document_id = upload(alice).json()["id"]

    assert client.get("/documents", headers=bob).json() == []
    assert ask(bob).status_code == 409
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


def test_password_is_never_stored_in_plain_text(env):
    register(password="correct-horse")
    assert "correct-horse" not in env.store.find("a@example.com")[1]


def test_documents_survive_a_server_restart():
    alice, bob = register("alice@example.com"), register("bob@example.com")
    upload(alice)

    libraries.clear()  # what a restart does to memory

    assert [d["name"] for d in client.get("/documents", headers=alice).json()] == ["notes.txt"]
    assert client.get("/documents", headers=bob).json() == []
    answer = ask(alice)
    assert answer.status_code == 200
    assert answer.json()["sources"][0]["file"] == "notes.txt"


def test_deleted_documents_stay_deleted_after_a_restart():
    me = register()
    document_id = upload(me).json()["id"]
    client.delete(f"/documents/{document_id}", headers=me)

    libraries.clear()

    assert client.get("/documents", headers=me).json() == []


def test_a_repeated_question_is_answered_from_the_cache(env):
    me = register()
    upload(me)

    first, second = ask(me).json(), ask(me).json()

    assert first["source"] == "new answer"
    assert second["source"] == "exact"
    assert second["answer"] == first["answer"]
    assert len(env.model_calls) == 1  # the second answer cost nothing


def test_the_cache_is_not_shared_between_users(env):
    alice, bob = register("alice@example.com"), register("bob@example.com")
    upload(alice)
    upload(bob)

    ask(alice)

    assert ask(bob).json()["source"] == "new answer"
    assert len(env.model_calls) == 2


def test_the_cache_is_not_reused_after_the_documents_change():
    me = register()
    upload(me)
    ask(me)

    upload(me, name="more.txt", content=b"A trademark can be renewed every 10 years.")

    assert ask(me).json()["source"] == "new answer"


def test_asking_still_works_when_redis_is_down(env):
    me = register()
    upload(me)
    env.redis.connected = False

    response = ask(me)

    assert response.status_code == 200
    assert response.json()["source"] == "new answer"


def wrong_login(email="a@example.com"):
    return client.post("/auth/login", json={"email": email, "password": "wrong-password"})


def right_login(email="a@example.com"):
    return client.post("/auth/login", json={"email": email, "password": "correct-horse"})


def test_five_wrong_passwords_lock_the_account_for_a_while():
    register()
    assert [wrong_login().status_code for _ in range(5)] == [401] * 5

    locked = right_login()  # even the right password is refused while locked
    assert locked.status_code == 429
    assert "Too many attempts" in locked.json()["detail"]
    assert int(locked.headers["Retry-After"]) > 0


def test_other_accounts_are_not_affected_by_a_lock():
    register("a@example.com")
    register("b@example.com")
    for _ in range(5):
        wrong_login("a@example.com")

    assert right_login("b@example.com").status_code == 200


def test_a_good_login_resets_the_failure_count():
    register()
    for _ in range(4):
        wrong_login()
    assert right_login().status_code == 200

    assert [wrong_login().status_code for _ in range(4)] == [401] * 4
    assert right_login().status_code == 200


def test_guessing_unknown_emails_is_limited_too():
    assert [wrong_login("nobody@example.com").status_code for _ in range(5)] == [401] * 5
    assert wrong_login("nobody@example.com").status_code == 429


def test_one_address_cannot_create_unlimited_accounts():
    for number in range(10):
        response = client.post("/auth/register", json={"email": f"user{number}@example.com", "password": "correct-horse"})
        assert response.status_code == 201

    blocked = client.post("/auth/register", json={"email": "one-more@example.com", "password": "correct-horse"})
    assert blocked.status_code == 429