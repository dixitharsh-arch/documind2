import time

import streamlit as st

from frontend.api_client import ApiError, DocuMindClient, make_http

st.set_page_config(page_title="DocuMind", page_icon="📄", layout="centered")

if "http" not in st.session_state:
    st.session_state.http = make_http()


def api_client():
    return DocuMindClient(st.session_state.http, st.session_state.get("token"))


def log_out(notice=None):
    for key in ("token", "email", "messages", "questions", "handled"):
        st.session_state.pop(key, None)
    if notice:
        st.session_state.notice = notice
    st.rerun()


def call_api(method, *args):
    """Call the API. An expired login sends the user back to the login screen."""
    try:
        return getattr(api_client(), method)(*args)
    except ApiError as error:
        if error.status == 401:
            log_out("Your session ended. Please log in again.")
        raise


def login_screen():
    st.title("📄 DocuMind")
    st.caption("Ask your documents. Get cited answers.")
    if notice := st.session_state.pop("notice", None):
        st.warning(notice)

    log_in, sign_up = st.tabs(["Log in", "Create account"])
    for tab, action, label in ((log_in, "login", "Log in"), (sign_up, "register", "Create account")):
        with tab, st.form(action):
            email = st.text_input("Email", key=f"{action}_email")
            hint = "At least 8 characters" if action == "register" else None
            password = st.text_input("Password", type="password", key=f"{action}_password", help=hint)
            if st.form_submit_button(label):
                client = api_client()
                try:
                    getattr(client, action)(email, password)
                except ApiError as error:
                    st.error(error.message)
                else:
                    st.session_state.token = client.token
                    st.session_state.email = email.strip().lower()
                    st.rerun()


def describe(source, seconds, searched_for):
    """A readable tag for where the answer came from, and whether the cache served it."""
    if source == "new answer":
        return False, f"🧠 New answer · {seconds:.1f}s · searched: {searched_for}"
    if source == "exact":
        kind = "exact match"
    else:  # "semantic 0.96"
        kind = f"similar question, similarity {source.split()[-1]}"
    return True, f":green[⚡ **Cache hit** ({kind})] · {seconds:.2f}s · searched: {searched_for}"


def show_cache_stats(slot):
    """Count this chat's answers and how many the cache served."""
    answers = [m for m in st.session_state.messages if m["role"] == "assistant"]
    if answers:
        hits = sum(1 for m in answers if m.get("cached"))
        slot.metric("Cache hits", f"{hits} / {len(answers)}", help="Answers in this chat served from the cache")


def show_sources(sources):
    """Let the user read exactly what the answer was based on."""
    with st.expander(f"Sources ({len(sources)} passages searched)"):
        for source in sources:
            page = f" · page {source['page']}" if source["page"] else ""
            st.markdown(f"**{source['file']}{page}**")
            st.text(source["text"])


if not st.session_state.get("token"):
    login_screen()
    st.stop()

st.session_state.setdefault("messages", [])
st.session_state.setdefault("questions", [])
handled = st.session_state.setdefault("handled", set())

with st.sidebar:
    st.title("📄 DocuMind")
    st.caption(f"Signed in as {st.session_state.email}")
    if st.button("Log out", width="stretch"):
        log_out()

    uploads = st.file_uploader(
        "Upload documents",
        type=["pdf", "docx", "txt", "csv"],
        accept_multiple_files=True,
    )
    for uploaded in uploads or []:
        if uploaded.file_id in handled:  # each upload is sent only once
            continue
        handled.add(uploaded.file_id)
        with st.spinner(f"Reading {uploaded.name}..."):
            try:
                result = call_api("upload", uploaded.name, uploaded.getvalue())
            except ApiError as error:
                st.error(f"{uploaded.name}: {error.message}")
            else:
                if result["duplicate"]:
                    st.info(f"{uploaded.name} was already uploaded.")

try:
    documents = call_api("documents")
except ApiError as error:
    st.error(error.message)
    st.stop()

with st.sidebar:
    if documents:
        st.success("Ready")
        left, right = st.columns(2)
        left.metric("Files", len(documents))
        right.metric("Chunks", sum(d["chunks"] for d in documents))
        cache_slot = st.empty()
        show_cache_stats(cache_slot)
        for document in documents:
            name_col, remove_col = st.columns([5, 1])
            name_col.caption(f"{document['name']} · {document['chunks']} chunks")
            if remove_col.button("✕", key=f"remove_{document['id']}", help=f"Remove {document['name']}"):
                try:
                    call_api("delete", document["id"])
                except ApiError as error:
                    st.error(error.message)
                else:
                    st.session_state.messages = []
                    st.session_state.questions = []
                    st.rerun()
        if st.button("Clear chat", width="stretch"):
            st.session_state.messages = []
            st.session_state.questions = []
            st.rerun()

if not documents:
    st.title("Chat with your documents")
    st.write("Upload one or more files in the sidebar to begin.")
    one, two, three = st.columns(3)
    one.info("**Hybrid search**\n\nMeaning and keywords")
    two.info("**Reranking**\n\nBest passages first")
    three.info("**Citations**\n\nPage numbers to check")
    st.stop()

st.subheader(", ".join(d["name"] for d in documents))

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["text"])
        if message.get("sources"):
            show_sources(message["sources"])
        if message.get("info"):
            st.caption(message["info"])

if not st.session_state.messages:
    st.caption("Try: “Summarise the main topics” or ask about a specific term.")

if question := st.chat_input("Ask about your documents"):
    st.chat_message("user").markdown(question)

    with st.chat_message("assistant"):
        started = time.perf_counter()
        try:
            with st.spinner("Searching your documents..."):
                result = call_api("ask", question, st.session_state.questions[-3:])
        except ApiError as error:
            st.error(f"Something went wrong: {error.message}")
            st.stop()

        st.markdown(result["answer"])
        show_sources(result["sources"])
        cached, info = describe(result["source"], time.perf_counter() - started, result["searched_for"])
        st.caption(info)

    st.session_state.questions.append(result["searched_for"])
    st.session_state.messages += [
        {"role": "user", "text": question},
        {"role": "assistant", "text": result["answer"], "sources": result["sources"], "info": info, "cached": cached},
    ]
    show_cache_stats(cache_slot)