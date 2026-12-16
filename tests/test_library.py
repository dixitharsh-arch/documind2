import json

from app.services.library import Library

TEXT = b"Copyright lasts for the life of the author plus 60 years."


def test_documents_are_still_there_after_a_restart(tmp_path):
    first = Library(tmp_path)
    document_id, is_new = first.add("notes.txt", TEXT)
    assert is_new

    second = Library(tmp_path)  # a fresh process reading the same folder
    assert second.documents[document_id]["name"] == "notes.txt"
    passages = second.search("How long does copyright last?")
    assert "60 years" in passages[0]["text"]


def test_removed_documents_are_deleted_from_disk(tmp_path):
    library = Library(tmp_path)
    document_id, _ = library.add("notes.txt", TEXT)
    assert library.remove(document_id)

    assert list(tmp_path.glob("*.json")) == []
    assert Library(tmp_path).documents == {}


def test_files_on_disk_are_named_by_hash_not_by_user_input(tmp_path):
    library = Library(tmp_path)
    document_id, _ = library.add("../../evil name.txt", TEXT)

    assert [p.name for p in tmp_path.iterdir()] == [f"{document_id}.json"]


def test_a_damaged_file_is_skipped(tmp_path):
    library = Library(tmp_path)
    good_id, _ = library.add("notes.txt", TEXT)
    (tmp_path / "broken.json").write_text("{ not json")
    (tmp_path / "empty.json").write_text(json.dumps({"name": "x", "chunks": []}))

    assert list(Library(tmp_path).documents) == [good_id]


def test_a_library_without_a_folder_still_works_in_memory():
    library = Library()
    library.add("notes.txt", TEXT)
    assert library.search("copyright")