from app.generation.answer import add_neighbours


def chunk(document_id, page, text=""):
    return {"document_id": document_id, "page": page, "text": text}


def test_neighbours_never_cross_files():
    chunks = [chunk("a", 1), chunk("b", 1)]

    assert add_neighbours(chunks, [0]) == [chunks[0]]


def test_neighbour_on_same_page_is_added():
    chunks = [chunk("a", 1), chunk("a", 1), chunk("a", 1)]

    assert add_neighbours(chunks, [1]) == [chunks[0], chunks[1], chunks[2]]


def test_a_list_continuing_on_the_next_page_is_followed():
    chunks = [chunk("a", 1), chunk("a", 1, "4. Descriptive"), chunk("a", 2, "5. Generic"), chunk("a", 2)]

    result = add_neighbours(chunks, [1])

    assert chunks[2] in result  # the start of the next page comes along
    assert chunks[3] not in result  # but only that one chunk


def test_the_next_page_is_not_added_when_the_winner_is_not_last_on_its_page():
    chunks = [chunk("a", 1), chunk("a", 1), chunk("a", 1), chunk("a", 2)]

    assert chunks[3] not in add_neighbours(chunks, [0])


def test_the_previous_page_is_never_added():
    chunks = [chunk("a", 1), chunk("a", 2), chunk("a", 2)]

    assert chunks[0] not in add_neighbours(chunks, [1])


def test_pages_that_are_not_consecutive_are_not_joined():
    chunks = [chunk("a", 1), chunk("a", 3)]

    assert add_neighbours(chunks, [0]) == [chunks[0]]


def test_files_without_page_numbers_still_work():
    chunks = [chunk("a", None), chunk("a", None), chunk("a", None)]

    assert add_neighbours(chunks, [1]) == [chunks[0], chunks[1], chunks[2]]