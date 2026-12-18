import os

from dotenv import load_dotenv

from app.tracing import traced

load_dotenv()

PROVIDER = os.getenv("LLM_PROVIDER", "openai").lower()  # "groq" or "openai"
DEFAULTS = {"groq": "openai/gpt-oss-20b", "openai": "gpt-6.1-terra"}
MODEL = os.getenv("LLM_MODEL", DEFAULTS.get(PROVIDER, DEFAULTS["openai"]))
MAX_OUTPUT_TOKENS = 1500  # a hard cap on what one answer can cost


def get_llm():
    """Build the client for the chosen provider."""
    if PROVIDER == "openai":
        from openai import OpenAI

        return OpenAI()  # reads OPENAI_API_KEY
    from groq import Groq

    return Groq()  # reads GROQ_API_KEY


@traced("llm", run_type="llm", keep=("messages",))
def complete(llm, messages):
    """Ask the model and return its text. Same call for every provider."""
    options = {"model": MODEL, "messages": messages}
    if PROVIDER == "openai":
        # Newer OpenAI models can reject a temperature setting, so leave it out.
        options["max_completion_tokens"] = MAX_OUTPUT_TOKENS
    else:
        options["temperature"] = 0
    response = llm.chat.completions.create(**options)
    return response.choices[0].message.content