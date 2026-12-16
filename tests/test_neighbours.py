from app.generation.answer import add_neighbours


def test_neighbour_on_same_page_is_added():
    chunks = [{"document_id": "a", "page": 1}, {"document_id": "a", "page": 1}]

    assert add_neighbours(chunks, [0]) == chunks


def test_neighbours_never_cross_files():
    chunks = [{"document_id": "a", "page": 1}, {"document_id": "b", "page": 1}]

    assert add_neighbours(chunks, [0]) == [chunks[0]]