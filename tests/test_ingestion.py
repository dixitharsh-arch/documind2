import sys
from pathlib import Path
from app.ingestion.pipeline import ingest

sys.path.insert(0, str(Path(__file__).parents[1] / "app" / "ingestion"))

from pipeline import ingest


def test_txt_gets_metadata(tmp_path):
    file = tmp_path / "note.txt"
    file.write_text("DocuMind reads files.", encoding="utf-8")

    chunks = ingest(file)

    assert chunks[0]["source"] == "note.txt"
    assert chunks[0]["page"] is None


def test_same_content_gives_same_id(tmp_path):
    first = tmp_path / "a.txt"
    second = tmp_path / "b.txt"
    first.write_text("same words", encoding="utf-8")
    second.write_text("same words", encoding="utf-8")

    assert ingest(first)[0]["document_id"] == ingest(second)[0]["document_id"]