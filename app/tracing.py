"""Optional LangSmith tracing. Off unless LANGSMITH_TRACING=true is set.

When it is off, every function here behaves exactly like plain Python and
nothing leaves the machine. When it is on, only the inputs named in `keep`
are recorded, so the search index, the model client and the full list of
chunks are never uploaded.
"""
from contextlib import contextmanager

try:
    from langsmith import traceable, trace
except ImportError:  # the app still works without the package
    traceable = trace = None


def traced(name, run_type="chain", keep=()):
    """Decorator: record this call as one step of a trace, keeping only `keep` inputs."""
    def decorate(function):
        if traceable is None:
            return function

        def only_kept(inputs):
            return {key: value for key, value in inputs.items() if key in keep}

        return traceable(name=name, run_type=run_type, process_inputs=only_kept)(function)
    return decorate


@contextmanager
def span(name, **inputs):
    """Wrap a block of code in one parent step. Call result.add_outputs(...) inside it."""
    if trace is None:
        yield None
        return
    with trace(name, run_type="chain", inputs=inputs) as run:
        yield run