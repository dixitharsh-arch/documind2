from app.embeddings.embedder import cosine_similarity, embed

# (first question, second question, should they share an answer?)
pairs = [
    ("How long does copyright last?", "What is the duration of copyright?", True),
    ("What is plagiarism?", "Define plagiarism", True),
    ("What is a patent?", "Explain what a patent is", True),
    ("How long does copyright last?", "How long does a patent last?", False),
    ("What is a patent?", "What is a trademark?", False),
    ("Advantages of IP law", "Disadvantages of IP law", False),
]

for first, second, same in pairs:
    a, b = embed([first, second])
    print(f"{cosine_similarity(a, b):.3f} | share={same} | {first} | {second}")