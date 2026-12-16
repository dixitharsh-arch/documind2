from pathlib import Path

from streamlit.testing.v1 import AppTest

from frontend import api_client
from frontend.api_client import DocuMindClient

APP = str(Path(__file__).parent.parent / "frontend" / "streamlit_app.py")
TEXT = b"Copyright lasts for the life of the author plus 60 years."


def open_app(env, monkeypatch, token=None, email="a@example.com"):
    """Run the real chat script, talking to the real API through the test client."""
    monkeypatch.setattr(api_client, "make_http", lambda: env.client)
    app = AppTest.from_file(APP, default_timeout=60)
    if token:
        app.session_state["token"] = token
        app.session_state["email"] = email
    return app.run()


def sign_up_with_a_document(env):
    client = DocuMindClient(env.client)
    client.register("a@example.com", "correct-horse")
    client.upload("notes.txt", TEXT)
    return client.token


def press(app, label):
    [button for button in app.button if button.label == label][0].click()
    return app.run()


def test_a_visitor_sees_the_login_form(env, monkeypatch):
    app = open_app(env, monkeypatch)

    assert not app.exception
    assert [tab.label for tab in app.tabs] == ["Log in", "Create account"]
    assert len(app.text_input) == 4


def test_creating_an_account_logs_the_user_in(env, monkeypatch):
    app = open_app(env, monkeypatch)
    app.text_input(key="register_email").set_value("New@Example.com")
    app.text_input(key="register_password").set_value("a-long-password")
    app = press(app, "Create account")

    assert not app.exception
    assert app.session_state["token"]
    assert app.session_state["email"] == "new@example.com"


def test_a_wrong_password_shows_a_message(env, monkeypatch):
    DocuMindClient(env.client).register("a@example.com", "correct-horse")
    app = open_app(env, monkeypatch)
    app.text_input(key="login_email").set_value("a@example.com")
    app.text_input(key="login_password").set_value("wrong-password")
    app = press(app, "Log in")

    assert [error.value for error in app.error] == ["Wrong email or password."]
    assert "token" not in app.session_state


def test_a_new_user_is_asked_to_upload_first(env, monkeypatch):
    token = DocuMindClient(env.client).register("a@example.com", "correct-horse")
    app = open_app(env, monkeypatch, token=token)

    assert not app.exception
    assert len(app.chat_input) == 0


def test_asking_a_question_shows_the_answer_and_sources(env, monkeypatch):
    app = open_app(env, monkeypatch, token=sign_up_with_a_document(env))
    assert not app.exception
    assert len(app.chat_input) == 1

    app.chat_input[0].set_value("How long does copyright last?").run()

    assert not app.exception
    assert app.chat_message[-1].markdown[0].value == "A fake answer."
    assert "New answer" in app.chat_message[-1].caption[0].value
    assert app.session_state["questions"] == ["How long does copyright last?"]


def test_an_expired_login_returns_to_the_login_screen(env, monkeypatch):
    app = open_app(env, monkeypatch, token="not-a-real-token")

    assert [warning.value for warning in app.warning] == ["Your session ended. Please log in again."]
    assert [tab.label for tab in app.tabs] == ["Log in", "Create account"]
    assert "token" not in app.session_state


def test_a_cache_hit_is_shown_on_the_answer_and_counted(env, monkeypatch):
    app = open_app(env, monkeypatch, token=sign_up_with_a_document(env))

    app.chat_input[0].set_value("How long does copyright last?").run()
    assert "New answer" in app.chat_message[-1].caption[0].value
    assert [m.value for m in app.sidebar.metric if m.label == "Cache hits"] == ["0 / 1"]

    app.chat_input[0].set_value("How long does copyright last?").run()
    assert not app.exception
    hit = app.chat_message[-1].caption[0].value
    assert "Cache hit" in hit and "exact match" in hit
    assert [m.value for m in app.sidebar.metric if m.label == "Cache hits"] == ["1 / 2"]

    # the tag is kept when the page redraws
    app.run()
    captions = [c.value for m in app.chat_message for c in m.caption]
    assert any("Cache hit" in text for text in captions)
    assert any("New answer" in text for text in captions)