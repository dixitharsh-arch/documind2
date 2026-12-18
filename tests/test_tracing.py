import time
from unittest.mock import MagicMock

import langsmith

from app.tracing import span, traced


class Heavy:
    """Stands in for the search index or the model client."""


@traced("find", run_type="retriever", keep=("question",))
def find(question, store):
    return ["passage"]


def test_traced_function_works_with_tracing_off():
    assert find("what?", Heavy()) == ["passage"]


def test_span_works_with_tracing_off():
    with span("ask", question="what?"):
        result = find("what?", Heavy())
    assert result == ["passage"]


def test_conftest_keeps_tracing_off():
    assert not langsmith.utils.tracing_is_enabled()


def test_only_kept_inputs_are_recorded():
    client = MagicMock()
    heavy = Heavy()
    with langsmith.tracing_context(enabled=True, client=client):
        with span("ask", question="what?") as run:
            find("what?", heavy)
            run.add_outputs({"answer": "x"})
    time.sleep(0.5)  # the SDK sends in a background thread
    recorded = [call.kwargs for call in client.create_run.call_args_list]
    names = {r["name"]: r["inputs"] for r in recorded}
    assert names["find"] == {"question": "what?"}
    assert "Heavy" not in repr(client.mock_calls)
