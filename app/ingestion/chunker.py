from langchain_text_splitters import RecursiveCharacterTextSplitter


def fixed_chunks(text, size=1000, overlap=200):
    """Cut every `size` characters, even in the middle of a word."""
    step = size - overlap
    return [text[start:start + size] for start in range(0, len(text), step)]


def recursive_chunks(text, size=1000, overlap=200):
    """Prefer to cut at paragraphs, then lines, then spaces."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    return splitter.split_text(text)


STRATEGIES = {"fixed": fixed_chunks, "recursive": recursive_chunks}