"""Stage 1 of the answer-quality evaluation.

Runs each question through the real pipeline (search, rerank, answer) and saves
the answer and the passages that were sent to the model. Nothing is scored here.

    python -m experiments.collect_answers 3     # first 3 questions only
    python -m experiments.collect_answers       # all questions
"""
import csv
import json
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # before the app imports, because the provider is read at import time

from app.generation.answer import answer  # noqa: E402
from app.generation.llm import MODEL, PROVIDER, get_llm  # noqa: E402
from app.services.library import Library  # noqa: E402

PDF = Path("data/sample.pdf")
QUESTIONS = Path("experiments/ragas_questions.csv")
OUT = Path("experiments/ragas_answers.json")


def main(limit=None):
    with QUESTIONS.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if limit:
        rows = rows[:limit]

    llm = get_llm()
    results = []
    with tempfile.TemporaryDirectory() as folder:  # a scratch library, your real data is not touched
        library = Library(Path(folder))
        library.add(PDF.name, PDF.read_bytes())

        for number, row in enumerate(rows, 1):
            started = time.time()
            passages = library.search(row["question"])
            reply = answer(llm, row["question"], passages)
            results.append(
                {
                    "question": row["question"],
                    "pages": row["pages"],
                    "reference": row["reference"],
                    "answer": reply,
                    "contexts": [p["text"] for p in passages],
                    "context_pages": [p["page"] for p in passages],
                }
            )
            print(f"{number}/{len(rows)}  {time.time() - started:.1f}s  {row['question'][:60]}")

    OUT.write_text(json.dumps({"model": MODEL, "provider": PROVIDER, "results": results}, indent=2), encoding="utf-8")
    print(f"Saved {len(results)} answers to {OUT}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else None)