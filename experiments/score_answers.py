"""Stage 2 of the answer-quality evaluation: score the saved answers with RAGAS.

    python -m experiments.score_answers 3     # first 3 questions only
    python -m experiments.score_answers       # all questions

This calls the OpenAI model several times per question, so it costs money.
Results are saved after every question, so a stop or a crash loses nothing.
"""
import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # before the app imports, because the provider is read at import time

from openai import AsyncOpenAI  # noqa: E402
from ragas.llms import llm_factory  # noqa: E402
from ragas.metrics.collections import ContextPrecision, ContextRecall, Faithfulness  # noqa: E402

from app.generation.llm import MODEL, PROVIDER  # noqa: E402

ANSWERS = Path("experiments/ragas_answers.json")
OUT = Path("experiments/ragas_scores.json")
NAMES = ["faithfulness", "context_precision", "context_recall"]


async def score(metric, retries=3, **inputs):
    """Wait and retry instead of crashing on a temporary error."""
    for attempt in range(retries):
        try:
            return (await metric.ascore(**inputs)).value
        except Exception as error:
            print(f"  retry {attempt + 1}: {str(error)[:120]}")
            await asyncio.sleep(5 * (attempt + 1))
    return None


def averages(rows):
    result = {}
    for name in NAMES:
        values = [row[name] for row in rows if row[name] is not None]
        result[name] = round(sum(values) / len(values), 3) if values else None
    return result


async def main(limit=None):
    if PROVIDER != "openai":
        sys.exit("This script is set up for OpenAI. Remove LLM_PROVIDER from .env or set it to openai.")

    rows = json.loads(ANSWERS.read_text(encoding="utf-8"))["results"]
    if limit:
        rows = rows[:limit]

    llm = llm_factory(MODEL, client=AsyncOpenAI(), max_tokens=4096)
    faithfulness = Faithfulness(llm=llm)
    precision = ContextPrecision(llm=llm)
    recall = ContextRecall(llm=llm)

    scored = []
    for number, row in enumerate(rows, 1):
        question, contexts = row["question"], row["contexts"]
        scores = {
            "faithfulness": await score(
                faithfulness, user_input=question, response=row["answer"], retrieved_contexts=contexts
            ),
            "context_precision": await score(
                precision, user_input=question, reference=row["reference"], retrieved_contexts=contexts
            ),
            "context_recall": await score(
                recall, user_input=question, reference=row["reference"], retrieved_contexts=contexts
            ),
        }
        scored.append({"question": question, "pages": row["pages"], **scores})
        shown = "  ".join(f"{name.split('_')[-1]} {scores[name] if scores[name] is None else round(scores[name], 2)}" for name in NAMES)
        print(f"{number}/{len(rows)}  {shown}  {question[:45]}")
        OUT.write_text(
            json.dumps({"model": MODEL, "averages": averages(scored), "results": scored}, indent=2), encoding="utf-8"
        )

    print("Averages:", averages(scored))
    print(f"Saved to {OUT}")


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else None))